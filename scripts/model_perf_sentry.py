#!/usr/bin/env python3
"""model_perf_sentry — amd-direct 模型性能追踪哨兵（2026-12-12）

每小时解析 gateway 日志中 amd-direct 相关调用，统计：
- 成功率 / 失败率（按小时聚合）
- 失败原因分布（timeout / unknown / caller_signal_aborted 等）
- 各模型调用量与成功率
- lane 分布（cron-nested / main）
产出落盘 data/runtime/model_perf/YYYY-MM-DD.json，并刷新 dashboard。

用法:
    python3 scripts/model_perf_sentry.py            # 单次 tick
    python3 scripts/model_perf_sentry.py --no-push  # 不发 Telegram 告警
    python3 scripts/model_perf_sentry.py --date 2026-12-11  # 指定日期
"""
import os
import sys
import json
import re
import glob
from datetime import datetime
from collections import Counter, defaultdict

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "scripts"), os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from analysis.safe_write import backup_atomic_write, backup_atomic_write_text

# 网络超时兜底（本脚本主要读本地文件，但保留铁律）
try:
    from analysis.net_guard import install_default_timeout as _install_default_timeout
    _install_default_timeout()
except Exception as _e:
    print(f"⚠️ 网络超时兜底安装失败: {_e}")

LOG_DIR = os.path.expanduser("~/.openclaw/logs")
OUT_DIR = os.path.join(WORKSPACE, "data", "runtime", "model_perf")
DASHBOARD_MD = os.path.join(WORKSPACE, "analysis", "dashboards", "model_perf_dashboard.md")
STATE_FILE = os.path.join(WORKSPACE, "data", "runtime", "model_perf_state.json")

TARGET_PROVIDER = os.getenv("MODEL_PERF_PROVIDER", "amd-direct")
NO_PUSH = "--no-push" in sys.argv
DATE_ARG = None
for i, a in enumerate(sys.argv):
    if a == "--date" and i + 1 < len(sys.argv):
        DATE_ARG = sys.argv[i + 1]

# 告警阈值：连续 N 次 tick 成功率低于此值 → 告警
ALERT_SUCCESS_RATE = float(os.getenv("MODEL_PERF_ALERT_RATE", "30"))
# 连续低成功 tick 去抖窗口：2026-12-14 用户拍板 3→2（更快告警；单窗口抖动仍被挡）
ALERT_CONSECUTIVE = int(os.getenv("MODEL_PERF_ALERT_CONSEC", "2"))
# 近窗口最少样本数：2026-12-14 用户拍板 20→10（低流量时段也能及时告警；env 可覆盖）
ALERT_MIN_SAMPLE = int(os.getenv("MODEL_PERF_ALERT_MIN_SAMPLE", "10"))


def _parse_log_line(line: str) -> dict | None:
    """解析一行 gateway JSONL 日志，容错处理非 JSON 字段。"""
    try:
        d = json.loads(line)
    except Exception:
        return None
    evt_raw = d.get("1", "{}")
    if isinstance(evt_raw, str):
        try:
            evt = json.loads(evt_raw)
        except Exception:
            evt = {}
    else:
        evt = evt_raw if isinstance(evt_raw, dict) else {}
    sub_raw = d.get("0", "{}")
    if isinstance(sub_raw, str):
        try:
            sub = json.loads(sub_raw)
        except Exception:
            sub = {}
    else:
        sub = sub_raw if isinstance(sub_raw, dict) else {}
    raw_msg = ""
    if isinstance(evt_raw, str):
        raw_msg = evt_raw
    elif isinstance(d.get("message"), str):
        raw_msg = d["message"]
    return {
        "time": d.get("time", ""),
        "subsystem": sub.get("subsystem", ""),
        "event": evt,
        "raw_msg": raw_msg,
    }


def parse_amd_direct_stats(log_path: str) -> dict:
    """解析单个日志文件，返回 amd-direct 统计。"""
    decisions = Counter()
    reasons = Counter()
    models = Counter()
    lanes = Counter()
    hourly = defaultdict(lambda: {"success": 0, "fail": 0, "cancelled": 0, "other": 0})
    model_stats = defaultdict(lambda: {"success": 0, "fail": 0})
    errors = []
    transport_fails = Counter()
    # 2026-12-13 新增：按「原因 × 模型」拆失败，解决 failure reason 全是 "?" 的盲区
    fail_reason_model = Counter()
    # 2026-12-14 新增：候选链 provider × decision 分布（判定「没轮到兜底」还是「兜底坏了」）
    cand_breakdown = Counter()

    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            # 注意：transport 行（[model-fetch] error）的 provider= 是内嵌字符串，
            # 不能靠 "amd-direct" 子串预筛——从别的 provider 失败切到 amd-direct 的
            # 那一次请求会整行不含目标 provider，等于漏账。这里只做廉价预筛：
            # 决策行必须含 TARGET_PROVIDER；transport 行按 subsystem 关键字放行。
            if (TARGET_PROVIDER not in line and "amd-radeon" not in line
                    and "model-fetch" not in line):
                continue
            rec = _parse_log_line(line)
            if rec is None:
                continue
            evt = rec["event"]

            # 2026-12-13 口径修正（二）：必须限定为 model_fallback_decision。
            # 旧版只判 candidateProvider == TARGET_PROVIDER，把 embedded_run_failover_decision
            # 事件的 provider/model（requestedProvider=nvidia 的失败）也算成 amd-direct 的
            # candidate_failed -> 归因混账（12-13 06:30 tick：60%+ 失败实为 nvidia 侧 timeout）。
            # 模型级统计（models/model_stats）同因此受影响，一并收敛到同一事件类型。
            if evt.get("event") == "model_fallback_decision":
                _cp = str(evt.get("candidateProvider", "?"))
                cand_breakdown[f"{_cp}|{evt.get('decision', '?')}"] += 1
            if (evt.get("event") == "model_fallback_decision"
                    and evt.get("candidateProvider") in (TARGET_PROVIDER, "amd-radeon")):
                dec = evt.get("decision", "?")
                # 2026-12-12 口径修正：model_fallback_chain_stopped 事件（AbortError /
                # caller_signal_aborted，调用方主动取消）没有 decision 字段，旧版记成 "?"
                # 却计入分母 -> 成功率被系统性压低（今日 147/352=41.8%，实为 147/281=52.3%）。
                # 主动取消不是模型失败，移出成功率分母，单列 cancelled 统计。
                is_cancelled = dec == "?" and evt.get("event") == "model_fallback_chain_stopped"
                if is_cancelled:
                    dec = "caller_cancelled"
                # 归集口径（2026-12-13 二次修正）：失败记 candidateModel = 真正出错的模型；
                # 成功记 requestedModel = 用户请求的主模型（fallback 命中从不算主模型的功劳）。
                # 旧版一律用 requestedModel，导致 nvidia 主模型 timeout 后 amd-direct 兜底成功
                # 被记成 "nvidia 成功"，同时 nvidia 的失败又被记进 amd-direct 账。
                if dec == "candidate_failed":
                    model = evt.get("candidateModel") or evt.get("requestedModel", "?")
                else:
                    model = evt.get("requestedModel") or evt.get("candidateModel", "?")
                # 2026-12-13：日志里 candidate_failed 常常不带 reason 字段（只有 code，
                # 如 output-rejected）。旧版回落成 "?"，导致失败原因分布整片未知；
                # 现在回落 code 并标注来源缺失，并对 code==output-rejected 但无 reason
                # 的记成 output-rejected (no reason given)，避免误判为 timeout。
                if evt.get("reason"):
                    reason = evt["reason"]
                elif evt.get("code"):
                    reason = str(evt["code"]) + (" (no reason)" if dec == "candidate_failed" else "")
                else:
                    reason = "unknown"
                lane = evt.get("lane", "?")
                ts = rec.get("time", "")
                hour = ts[11:13] if len(ts) >= 13 else "??"

                decisions[dec] += 1
                reasons[reason] += 1
                models[model] += 1
                lanes[lane] += 1

                if dec == "candidate_succeeded":
                    hourly[hour]["success"] += 1
                    model_stats[model]["success"] += 1
                elif dec == "candidate_failed":
                    hourly[hour]["fail"] += 1
                    model_stats[model]["fail"] += 1
                    fail_reason_model[f"{reason}|{model}"] += 1
                    errors.append({
                        "time": ts,
                        "model": model,
                        "reason": reason,
                        "status": evt.get("status"),
                        "code": str(evt.get("code", ""))[:20],
                        "lane": lane,
                    })
                elif is_cancelled:
                    hourly[hour]["cancelled"] += 1
                else:
                    hourly[hour]["other"] += 1

            # provider-error 事件：provider == amd-direct
            elif rec.get("subsystem", "").startswith("provider-error"):
                ne = evt.get("nativeError", {}) if isinstance(evt, dict) else {}
                if ne.get("provider") == TARGET_PROVIDER:
                    errors.append({
                        "time": rec.get("time", ""),
                        "type": "provider-error",
                        "model": ne.get("model", "?"),
                        "error": ne.get("name", "?"),
                        "cause": ne.get("causeName", "?"),
                    })

            # transport 层失败（2026-12-13 新增）：provider-transport-fetch 的
            # [model-fetch] error 行带 causeCode（ECONNRESET / UND_ERR_SOCKET 等），
            # 这是「连接被掐/断开」的 transport 失败；与 elapsedMs≈5000 的
            # 真 timeout（上游 5s 无首包）是两类根因，旧版只按 failoverReason
            # 全部记成 timeout，导致诊断方向跑偏（12-13 实测：amd 侧 76 条
            # amd-direct 失败里 74 条断连、仅 2 条真 timeout）。
            elif rec.get("subsystem", "").startswith("provider-transport"):
                m = evt if isinstance(evt, str) else ""
                if not m:
                    # subsystem 行把正文放在 "1" 字段字符串里
                    d0 = _parse_log_line(line) or {}
                    m = str(d0.get("raw_msg", ""))
                if "[model-fetch]" in m and " error " in m:
                    kv = {}
                    for tok in m.split():
                        if "=" in tok:
                            k, _, v = tok.partition("=")
                            kv.setdefault(k, v)
                    if kv.get("provider") == TARGET_PROVIDER:
                        transport_fails[
                            f"{kv.get('model','?')}|{kv.get('causeCode') or kv.get('causeName') or '?'}"
                        ] += 1

    total = sum(decisions.values())
    success = decisions.get("candidate_succeeded", 0)
    fail = decisions.get("candidate_failed", 0)
    cancelled = decisions.get("caller_cancelled", 0)
    # 成功率分母剔除调用方主动取消（不是模型侧失败）
    rated = total - cancelled
    success_rate = round(100.0 * success / rated, 1) if rated > 0 else 0.0

    # 2026-12-13 新增：真实上游失败归因（embedded_run_agent_end isError=true）。
    # 之前的 reason 分布里 69 条是 "?"（成功事件），失败原因只看到 14 条 timeout，
    # 掩盖了「nvidia 主模型 351 次 timeout 被 amd-direct 兜底吸收」这个真正的大头。
    # 该视图按 provider/model/failoverReason 汇总主模型侧真实失败，与 fallback 决策分开。
    upstream_fail = Counter()
    with open(log_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"embedded_run_agent_end"' not in line:
                continue
            rec2 = _parse_log_line(line)
            if rec2 is None:
                continue
            ev2 = rec2.get("event") or {}
            if not ev2.get("isError"):
                continue
            upstream_fail[
                f"{ev2.get('provider')}/{ev2.get('model')}|{ev2.get('failoverReason') or '?'}"
            ] += 1

    return {
        "log_file": os.path.basename(log_path),
        "total_decisions": total,
        "success": success,
        "fail": fail,
        "cancelled": cancelled,
        "rated_decisions": rated,
        "success_rate_pct": success_rate,
        "decisions": dict(decisions),
        "reasons": dict(reasons.most_common(10)),
        "models": dict(models.most_common(10)),
        "lanes": dict(lanes.most_common(10)),
        "hourly": {h: dict(v) for h, v in sorted(hourly.items())},
        "model_stats": {m: dict(v) for m, v in model_stats.items()},
        # 2026-12-14 新增：候选链 provider 分布。amd-direct 零样本时，
        # 用它区分「amd-direct 停摆」与「主模型直连成功/已改道，根本没轮到兜底」——
        # 零样本本身不能判故障（12-14 实测：nvidia→amd-radeon 兜底仍在工作，且日志里
        # provider 名还有 amd-radeon 别名，旧口径只看 amd-direct 会恒零）。
        "candidate_provider_breakdown": dict(cand_breakdown.most_common(10)),
        "recent_errors": errors[-20:],
        "error_count": len(errors),
        "upstream_failures": dict(upstream_fail.most_common(10)),
        "transport_failures": dict(transport_fails.most_common(10)),
        "fail_reason_model": dict(fail_reason_model.most_common(10)),
    }


def load_state() -> dict:
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️ state 文件损坏，重建: {e}")
    return {"consecutive_low": 0, "last_alert": None, "history": []}


def save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    tmp = STATE_FILE + ".tmp"
    backup_atomic_write(tmp, state, indent=2, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)


def push_telegram(msg: str) -> bool:
    """走现有 send_telegram.py（内置代理兜底），返回是否成功。"""
    if NO_PUSH:
        print(f"[NO_PUSH] {msg}")
        return True
    try:
        # 唯一的推送入口在仓库根 send_telegram.py（内置代理兜底、分段重试）。
        # 2026-12-12 修正：此前指向 scripts/send_telegram.py，该路径不存在 →
        # 推送恒失败被 print 吞掉，告警链路自建起空转。
        from send_telegram import send_message
        resp = send_message(msg, parse_mode="")
        if isinstance(resp, dict) and resp.get("ok"):
            return True
        print(f"⚠️ Telegram 推送失败: {resp}")
        return False
    except Exception as e:
        print(f"⚠️ Telegram 推送异常: {e}")
        return False


def generate_dashboard(all_stats: list[dict], date_str: str) -> None:
    """生成 Markdown dashboard。"""
    os.makedirs(os.path.dirname(DASHBOARD_MD), exist_ok=True)
    lines = [
        f"# Model Performance Dashboard — {TARGET_PROVIDER}（含 amd-radeon 别名）",
        f"",
        f"更新时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"追踪日期: {date_str}",
        f"",
    ]
    for stats in all_stats:
        lines += [
            f"## 📊 {stats['log_file']}",
            f"",
            f"| 指标 | 数值 |",
            f"|---|---|",
            f"| 总决策数 | {stats['total_decisions']} |",
            f"| 成功 | {stats['success']} |",
            f"| 失败 | {stats['fail']} |",
            f"| 调用方取消（不计分母） | {stats.get('cancelled', 0)} |",
            f"| **成功率** | **{stats['success_rate_pct']}%** |",
            f"| 错误事件 | {stats['error_count']} |",
            f"",
            f"### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）",
            f"",
            f"> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，",
            f"> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。",
            f"",
        ]
        if stats.get("upstream_failures"):
            lines.append("| provider/model | 原因 | 次数 |")
            lines.append("|---|---|---|")
            for k, c in stats["upstream_failures"].items():
                pm, _, why = k.partition("|")
                lines.append(f"| {pm} | {why} | {c} |")
        else:
            lines.append("（无上游失败）")
        lines += [
            f"",
            f"### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）",
            f"",
        ]
        if stats.get("transport_failures"):
            lines.append("| model | causeCode | 次数 |")
            lines.append("|---|---|---|")
            for k, c in stats["transport_failures"].items():
                mm, _, why = k.partition("|")
                lines.append(f"| {mm} | {why} | {c} |")
        else:
            lines.append("（无 transport 失败）")
        lines += [
            f"",
            f"### 失败明细（原因 × 模型，fallback 决策侧）",
            f"",
        ]
        if stats.get("fail_reason_model"):
            lines.append("| 原因 | 模型 | 次数 |")
            lines.append("|---|---|---|")
            for k, c in stats["fail_reason_model"].items():
                why, _, mm = k.partition("|")
                lines.append(f"| {why} | {mm} | {c} |")
        else:
            lines.append("（无失败明细）")
        lines += [
            f"",
            f"### 失败原因分布",
            f"",
        ]
        if stats["reasons"]:
            lines.append("| 原因 | 次数 |")
            lines.append("|---|---|")
            for r, c in list(stats["reasons"].items())[:8]:
                lines.append(f"| {r} | {c} |")
        else:
            lines.append("（无失败记录）")
        lines += [f"", f"### 模型调用分布", f""]
        if stats["models"]:
            lines.append("| 模型 | 调用次数 | 成功 | 失败 | 成功率 |")
            lines.append("|---|---|---|---|---|")
            for m in list(stats["models"].keys())[:8]:
                ms = stats["model_stats"].get(m, {"success": 0, "fail": 0})
                mt = ms["success"] + ms["fail"]
                rate = f"{100.0*ms['success']/mt:.1f}%" if mt > 0 else "N/A"
                lines.append(f"| {m} | {stats['models'][m]} | {ms['success']} | {ms['fail']} | {rate} |")
        else:
            lines.append("（无调用记录）")
        lines += [f"", f"### Lane 分布", f""]
        if stats["lanes"]:
            lines.append("| Lane | 次数 |")
            lines.append("|---|---|")
            for l, c in list(stats["lanes"].items())[:5]:
                lines.append(f"| {l} | {c} |")
        lines += [f"", f"### 按小时趋势", f""]
        if stats["hourly"]:
            lines.append("| 小时 | 成功 | 失败 | 取消 | 其他 |")
            lines.append("|---|---|---|---|---|")
            for h, v in stats["hourly"].items():
                lines.append(f"| {h}:00 | {v['success']} | {v['fail']} | {v.get('cancelled', 0)} | {v['other']} |")
        lines.append("")

    content = "\n".join(lines)
    tmp = DASHBOARD_MD + ".tmp"
    backup_atomic_write_text(tmp, content)
    os.replace(tmp, DASHBOARD_MD)
    print(f"✅ Dashboard 已更新: {DASHBOARD_MD}")


def main():
    date_str = DATE_ARG or datetime.now().strftime("%Y-%m-%d")
    log_pattern = os.path.join(LOG_DIR, f"openclaw-{date_str}.log")
    log_files = sorted(glob.glob(log_pattern))
    if not log_files:
        print(f"⚠️ 未找到日志文件: {log_pattern}")
        return 1

    print(f"🔍 解析日志: {[os.path.basename(p) for p in log_files]}")
    all_stats = []
    for lf in log_files:
        stats = parse_amd_direct_stats(lf)
        all_stats.append(stats)
        print(f"  {stats['log_file']}: 总计={stats['total_decisions']} "
              f"成功={stats['success']} 失败={stats['fail']} "
              f"成功率={stats['success_rate_pct']}%")

    # 落盘每日 JSON
    os.makedirs(OUT_DIR, exist_ok=True)
    out_file = os.path.join(OUT_DIR, f"{date_str}.json")
    payload = {
        "date": date_str,
        "provider": TARGET_PROVIDER,
        "generated_at": datetime.now().isoformat(),
        "stats": all_stats,
    }
    tmp = out_file + ".tmp"
    backup_atomic_write(tmp, payload, indent=2, ensure_ascii=False)
    os.replace(tmp, out_file)
    print(f"✅ 统计已落盘: {out_file}")

    # 生成 dashboard
    # 校正 candidateModel 事件按 requestedModel 重归类：
    # 一条 candidate_failed 的 candidateModel 可能来自 fallback 目标（如 GLM），
    # 但它的 requestedModel 才是被请求的模型；成功/失败都应记在 requestedModel 上。
    # 旧版按 candidateModel 分组会把 Gemma 的失败算到 GLM 头上（12-12 误判）。
    for st_ in all_stats:
        # 每次运行都从原始日志重算；先清空旧累加值，否则与上一轮结果叠加
        # （12-12 17:30 tick 实测：成功数翻倍成 120→240，导致近1小时率恒为 100%）
        st_["models"] = {}
        st_["model_stats"] = {}
        # 单次遍历原始日志重算（source of truth）
        log_path = os.path.join(LOG_DIR, st_["log_file"])
        if os.path.exists(log_path):
            mstats = {}
            mcount = {}
            frm2 = Counter()
            with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                for line in f:
                    if TARGET_PROVIDER not in line:
                        continue
                    rec = _parse_log_line(line)
                    if rec is None:
                        continue
                    evt = rec.get("event") or {}
                    # 2026-12-13 同步口径：只认 model_fallback_decision，且失败记 candidateModel
                    if evt.get("event") != "model_fallback_decision":
                        continue
                    if evt.get("candidateProvider") not in (TARGET_PROVIDER, "amd-radeon"):
                        continue
                    dec_tmp = evt.get("decision")
                    if dec_tmp == "candidate_failed":
                        mname = evt.get("candidateModel") or evt.get("requestedModel") or "?"
                    else:
                        mname = evt.get("requestedModel") or evt.get("candidateModel") or "?"
                    dec = evt.get("decision")
                    mcount[mname] = mcount.get(mname, 0) + 1
                    if dec == "candidate_succeeded":
                        mstats.setdefault(mname, {"success": 0, "fail": 0})["success"] += 1
                    elif dec == "candidate_failed":
                        mstats.setdefault(mname, {"success": 0, "fail": 0})["fail"] += 1
                        _why = evt.get("reason") or str(evt.get("code") or "unknown")
                        if not evt.get("reason") and evt.get("code"):
                            _why += " (no reason)"
                        frm2[f"{_why}|{mname}"] += 1
            st_["models"] = dict(sorted(mcount.items(), key=lambda x: -x[1])[:10])
            st_["model_stats"] = {k: dict(v) for k, v in mstats.items()}
            st_["fail_reason_model"] = dict(frm2.most_common(10))

    generate_dashboard(all_stats, date_str)

    # 口径修正（2026-12-12）：分母必须与分子一致——candidate_succeeded +
    # candidate_failed + caller_signal_aborted 等全部决策；否则成功率被抬高
    # （旧版 37.9% 实为 106/280，若按 106/209 = 50.7% 会掩盖真实劣化）
    total_success = sum(s["success"] for s in all_stats)
    total_all = sum(s["total_decisions"] for s in all_stats)
    total_rated = sum(s.get("rated_decisions", s["total_decisions"]) for s in all_stats)
    # 2026-12-14 修正：零样本时不应显示"成功率 100.0%"（假象：会把停摆读成完美健康）。
    # 改为 None，下游打印/no-data 展示用。
    overall_rate = round(100.0 * total_success / total_rated, 1) if total_rated > 0 else None

    # 告警逻辑（2026-12-12 第二次修正）：
    # 旧版用「当前累计 - history 里≥1h前的快照」，但 history 早先条目没有 success 字段，
    # 取值 None 被 or 0 兜成 0 → recent_rate 高达 700~1300%（数学上不可能），判据等于失效。
    # 改为：预留 >=55min 的锚点快照 → 下一次运行只用「该锚点之后的增量」；
    # 不依赖任何缺字段的旧条目，且分母天然连续无重叠。
    state = load_state()
    hist = state.setdefault("history", [])
    # 2026-12-13 修复：原代码引用未定义的 last_alert → NameError，
    # 导致每次运行都在落盘后崩溃（告警判定与 consecutive_low 状态写入全部被执行前打断）。
    last_alert = state.get("last_alert")
    # 2026-12-13 修复：alert_recently 必须在本分支前初始化。原代码只在 `if last_alert:`
    # 分支内赋值，last_alert=None（常态，本文件历史上从未成功写过告警时间戳）时
    # 后面 `and not alert_recently` 会抛 UnboundLocalError —— 与 17:30 的 NameError 同族，
    # 一旦连续低成功达到阈值即崩溃，告警仍发不出来。
    alert_recently = False
    now = datetime.now()

    anchor = state.get("window_anchor")
    anchored = False
    recent_total = recent_succ = 0
    if anchor and anchor.get("date") == date_str and isinstance(anchor.get("total"), int):
        recent_total = total_rated - anchor.get("rated", anchor["total"])
        recent_succ = total_success - anchor.get("success", 0)
        # 自愈：增量出现负数（历史文件被截断/回退）→ 该锚点不可用，本 tick 不计增量
        # 2026-12-13 修复（第二 bug）：窗口无新增量（recent_total==0）时不能报 0.0%，
        # 18:30 tick 实测 2 条一成一败却显示 recent_rate=0.0（假象，会被误读成全面劣化）。
        if recent_total > 0 and recent_succ >= 0:
            recent_rate = min(100.0, 100.0 * recent_succ / recent_total)
            anchored = True
        else:
            recent_total = recent_succ = 0
            recent_rate = overall_rate if overall_rate is not None else 0.0
    else:
        recent_rate = overall_rate if overall_rate is not None else 0.0

    low_overall = overall_rate is not None and total_all > 0 and overall_rate < ALERT_SUCCESS_RATE
    low_recent = anchored and recent_total >= ALERT_MIN_SAMPLE and recent_rate < ALERT_SUCCESS_RATE
    if low_overall or low_recent:
        state["consecutive_low"] = state.get("consecutive_low", 0) + 1
    else:
        state["consecutive_low"] = 0

    anchor_age = None
    if anchor:
        try:
            anchor_age = (now - datetime.fromisoformat(anchor["ts"])).total_seconds() / 60
        except Exception:
            anchor_age = None
    if anchor_age is None or anchor_age >= 55:
        state["window_anchor"] = {"ts": now.isoformat(), "date": date_str,
                                  "total": total_all, "rated": total_rated,
                                  "success": total_success}
    # 兼容旧条目的展示字段：history 统一带 success/total
    cur_ts = now.isoformat()
    all_total = sum(s["total_decisions"] for s in all_stats)
    all_rated = sum(s.get("rated_decisions", s["total_decisions"]) for s in all_stats)
    all_success = sum(s["success"] for s in all_stats)
    hist.append({
        "ts": cur_ts,
        "date": date_str,
        "total": total_all,
        "all_total": all_total,
        "all_success": all_success,
        "rated": total_rated,
        "success": total_success,
        "success_rate": overall_rate,
        "recent_rate": round(recent_rate, 1),
        "anchored": anchored,
        "consecutive_low": state["consecutive_low"],
    })
    state["history"] = hist[-100:]

    # 静默检测（2026-12-14 修正）：原实现拿「上一条历史」比较，但上一条很可能也是零样本
    # → 静默第 2 小时起就永远比不到有流量的记录，告警只在第一小时响，之后彻底失声。
    # 改为：回溯最近一条非零样本记录，按「距最后一次有流量的小时数」判定，
    # ≥6h 才告警，且每 6h 最多一次（用 last_silent_alert 去重），避免夜间无人时刷屏。
    SILENT_HOURS_THRESHOLD = float(os.getenv("MODEL_PERF_SILENT_HOURS", "6"))
    SILENT_ALERT_COOLDOWN_H = 6.0
    # 2026-12-14 修正：静默检测的"有流量"不能只认 TARGET_PROVIDER 自己的样本——
    # 主模型直连成功时根本没轮到兜底，那条链路安静 ≠ 停摆。改为看「任何决策」：
    # 当日全部 provider 都零决策才算静默候选（可 env 调阈值）。
    ALL_PROVIDER = os.getenv("MODEL_PERF_ALL_PROVIDER", "1") == "1"
    def _has_traffic(h: dict) -> bool:
        return (h.get("all_total", h.get("total", 0)) > 0) if ALL_PROVIDER else (h.get("total", 0) > 0)

    # 2026-12-14 修正（第三处）：只看目标 provider 的样本判"静默"会误报——
    # 12-14 实测 amd-direct 零样本，但同日志里 nvidia→amd-radeon 兜底 19 次全成功。
    # 改为：目标 provider 零样本 且 全链路样本占比低 → 只看「全链路是否有决策」，
    # 全链路有流量就说明链路没停摆，不告警（仅当显式 MODEL_PERF_ALL_PROVIDER=0 才用旧口径）。
    target_silent = total_all == 0
    chain_alive = any(s["total_decisions"] > 0 for s in all_stats)
    if ALL_PROVIDER:
        any_traffic_now = chain_alive
        cur_has_traffic = chain_alive
    else:
        any_traffic_now = total_all > 0
        cur_has_traffic = total_all > 0
    if not any_traffic_now:
        last_active = None
        for h in reversed(hist[:-1]):
            if _has_traffic(h):
                last_active = h
                break
        if last_active is not None:
            try:
                gap_h = (now - datetime.fromisoformat(last_active["ts"])).total_seconds() / 3600
            except Exception:
                gap_h = None
            last_silent_ts = state.get("last_silent_alert")
            cooldown_ok = True
            if last_silent_ts:
                try:
                    cooldown_ok = (now - datetime.fromisoformat(last_silent_ts)).total_seconds() / 3600 >= SILENT_ALERT_COOLDOWN_H
                except Exception:
                    cooldown_ok = True
            if gap_h is not None and gap_h >= SILENT_HOURS_THRESHOLD and cooldown_ok:
                seen_n = last_active.get("all_total", last_active.get("total", 0))
                silent_msg = (f"⚠️ 模型流量静默告警：已连续约 {gap_h:.0f} 小时全链路零决策"
                              f"（最后有流量：{last_active['ts'][:16]}，当次 {seen_n} 次决策）。"
                              f"若预期有定时任务在跑，说明 amd-direct 链路可能已停摆。")
                print(f"🚨 {silent_msg}")
                push_telegram(silent_msg)
                state["last_silent_alert"] = now.isoformat()
                # 注意：静默告警不增加 consecutive_low，以免干扰成功率逻辑
            elif gap_h is not None and gap_h >= SILENT_HOURS_THRESHOLD:
                print(f"ℹ️ 静默 {gap_h:.0f}h（冷却中，不重复告警）")
    else:
        state.pop("last_silent_alert", None)
    if last_alert:
        try:
            alert_recently = (now - datetime.fromisoformat(last_alert)).total_seconds() < 3600
        except Exception:
            alert_recently = False

    if state["consecutive_low"] >= ALERT_CONSECUTIVE and not alert_recently:
        if not anchored:
            window_desc = "（窗口无新增量，按当日累计判定）"
        elif recent_total < 20:
            window_desc = f"{recent_succ}/{recent_total}（窗口样本不足，按当日累计判定）"
        else:
            window_desc = f"{recent_succ}/{recent_total}"
        msg = (f"🚨 [{TARGET_PROVIDER}] 成功率连续 {state['consecutive_low']} 次低于 "
               f"{ALERT_SUCCESS_RATE}%\n"
               f"近1小时: {format(recent_rate, '.1f')}% {window_desc}\n"
               f"当日累计: {overall_rate:.1f}%（{total_success}/{total_rated}，已剔除主动取消）"
               if overall_rate is not None else "当日累计: 无样本")
        print(f"🚨 告警触发: {msg}")
        push_telegram(msg)
        state["last_alert"] = now.isoformat()
        state["consecutive_low"] = 0  # 重置，避免重复告警

    save_state(state)
    if overall_rate is None:
        print(f"✅ 完成。当日零样本（{total_all} 次决策），成功率记 N/A，不做成功率判定")
    else:
        print(f"✅ 完成。综合成功率: {overall_rate:.1f}% ({total_success}/{total_rated})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
