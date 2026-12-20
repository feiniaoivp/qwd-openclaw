#!/usr/bin/env python3
"""data_source_sentry — 核心数据源实时哨兵（T2-逻辑层, 2026-11-04）

从「事后审计」转向「实时预警」：每 30 分钟探测核心数据源，
连续 N 次（默认 3）失败 → 立即 Telegram Critical 告警（每次事故只发一次）；
恢复后补发恢复通知。同时生成 Heartbeat Dashboard（Markdown 表格）。

探测对象（轻量、秒级、零副作用）:
- baostock: 登录态 + 单票日线查询
- sina_hq:  实时行情 HTTP 探测（带 Referer）
- sim_state: 模拟盘状态文件新鲜度（滞后按交易日计，不参与连续计数——非交易日本来就不更新；
  2026-11-16 修正：原自然小时>24h 口径每周一/节后上午必误报，见 check_sim_state）

状态: data/runtime/sentry_state.json（连续失败计数 + 告警幂等标记）
面板: analysis/dashboards/heartbeat_dashboard.md

用法:
    python3 scripts/data_source_sentry.py            # 单次探测 tick
    python3 scripts/data_source_sentry.py --no-push  # 只探测/更新面板，不发 Telegram（测试用）
"""
import os
import sys
import json
import time
import socket
import signal
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "scripts"), os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 进程级 socket 默认超时必须最先安装：baostock 的常驻长连接一旦建立，
# 之后再 setdefaulttimeout 对既有 socket 无效（2026-12-03 哨兵挂死事故）。
try:
    from analysis.net_guard import install_default_timeout as _install_default_timeout
    _install_default_timeout()
except Exception as _e:  # 可见告警，不静默
    print(f"⚠️ 网络超时兜底安装失败: {_e}")

# 交易日判定 SSOT（2026-10-01 立项，单一事实来源；日历序列 2026-10-22 第五轮）
from analysis.service import is_trading_day, get_trading_days

SENTRY_STATE = os.path.join(WORKSPACE, "data", "sentry_state.json")
DASHBOARD_MD = os.path.join(WORKSPACE, "analysis", "dashboards", "heartbeat_dashboard.md")
SIM_STATE = os.path.join(WORKSPACE, "data", "portfolio_sim_state.json")
MIRROR_CSV = os.path.join(WORKSPACE, "data", "runtime", "daily_equity_mirror.csv")

ALERT_THRESHOLD = int(os.getenv("SENTRY_FAIL_THRESHOLD", "3"))
NO_PUSH = "--no-push" in sys.argv
CONCURRENT_TEST = "--concurrent-test" in sys.argv

# 单 probe 硬看门狗秒数。为什么必须（2026-12-03 事故）：
#   network_timeout_guard 只改 socket 默认超时，对**已存在**的常驻连接无效
#   —— baostock 复用 analysis.bs_session 的全局长连接，查询 sock_recv 可永久挂死
#   （实测 21:58 tick 卡在 sock_recv/internal_select 30+ 分钟，状态零更新、无告警）。
#   SIGALRM 在进程内无条件抛异常打断阻塞 I/O，是唯一对老连接有效的兜底。
PROBE_TIMEOUT = float(os.getenv("SENTRY_PROBE_TIMEOUT", "60"))


class ProbeTimeout(Exception):
    pass


def _alarm(signum, frame):
    raise ProbeTimeout(f"probe 超过 {PROBE_TIMEOUT:.0f}s 未返回（看门狗中断）")


def probe_with_timeout(probe):
    """在 SIGALRM 看门狗下执行 probe，返回 (ok, detail)。"""
    use_alarm = hasattr(signal, "SIGALRM")
    prev = None
    if use_alarm:
        prev = signal.signal(signal.SIGALRM, _alarm)
        signal.setitimer(signal.ITIMER_REAL, PROBE_TIMEOUT)
    try:
        return probe()
    except ProbeTimeout as e:
        return False, str(e)
    finally:
        if use_alarm:
            signal.setitimer(signal.ITIMER_REAL, 0)
            signal.signal(signal.SIGALRM, prev)


def _run_probe(probe):
    """统一入口：看门狗包裹 + 异常归一为失败。"""
    try:
        return probe_with_timeout(probe)
    except Exception as e:
        return False, f"probe 异常: {type(e).__name__}: {str(e)[:100]}"


_NET_GUARDED = False


def _install_net_guard():
    """进程级 socket 默认超时兜底（幂等）。

    为什么必须在本脚本装（2026-12-03）：
    analysis/bs_session.py 的 `network_timeout_guard` **只在登录瞬间**设 socket
    默认超时，登录后就恢复原值（默认 None）；baostock 的常驻连接后续 recv
    因此永久等待 —— 实测 21:58 tick 卡在 sock_recv 30+ 分钟无产出。
    """
    global _NET_GUARDED
    if _NET_GUARDED:
        return
    try:
        from analysis.net_guard import install_default_timeout
        install_default_timeout()
    except Exception as e:
        print(f"⚠️ 网络超时兜底安装失败: {e}")
    _NET_GUARDED = True


def _load_state():
    if os.path.exists(SENTRY_STATE):
        try:
            with open(SENTRY_STATE, encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"⚠️ sentry 状态读取失败（重置）: {e}")
    return {"sources": {}}


def _save_state(state):
    # 重写型写点备份保护（backup_guard 铁律）
    if os.path.exists(SENTRY_STATE):
        import shutil
        try:
            shutil.copy2(SENTRY_STATE, SENTRY_STATE + ".bak")
        except Exception as e:
            print(f"⚠️ sentry 状态备份失败（继续写入）: {e}")
    tmp = SENTRY_STATE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SENTRY_STATE)


def _push_critical(text):
    """Telegram Critical 推送（脚本自推，带代理兜底；失败可见不静默）"""
    if NO_PUSH:
        print(f"🧪 [no-push 模式] 本应推送: {text[:120]}")
        return False
    try:
        from send_telegram import send_with_retry
        r = send_with_retry(f"🚨 [CRITICAL] 数据源哨兵\n\n{text}", max_retries=2, retry_delay=2)
        if not r.get("ok"):
            print(f"❌ Critical 推送失败: {r.get('error')}")
        return bool(r.get("ok"))
    except Exception as e:
        print(f"❌ Critical 推送异常: {e}")
        return False


# ════════════════ 探测器（每个返回 (ok: bool, detail: str)）════════════════

def probe_baostock():
    """baostock 登录态 + 单票日线查询（600030 近 5 根）"""
    try:
        from analysis.bs_session import ensure_login
        # 2026-12-18：改走 bs_session 封装层（内部 with _bs_lock 串行化）。
        # baostock 的 socketutil 用全局单 socket，多线程裸调会报文串话
        # → 2026-12-12 周流水线 baostock_concurrent 失败的真实根因（断言口径错，不是产品/网络问题）。
        from analysis.bs_session import query_history_k_data_plus as _bs_query
        if not ensure_login():
            return False, "登录失败（ensure_login=False）"
        rs = _bs_query(
            "sh.600030", "date,close",
            start_date="2026-10-28", end_date="2026-11-04",
            frequency="d", adjustflag="2")
        if rs is None or rs.error_code != "0":
            return False, f"查询错误: {getattr(rs, 'error_msg', 'None') if rs else 'rs=None'}"
        rows = []
        while rs.next() and len(rows) < 10:
            rows.append(rs.get_row_data())
        if len(rows) >= 1:
            return True, f"正常 ({len(rows)} 根K线)"
        return False, "查询成功但 0 行（空结果）"
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:100]}"


def probe_sina():
    """新浪实时行情 HTTP 探测（中信证券 sh600030）"""
    try:
        import urllib.request
        req = urllib.request.Request(
            "https://hq.sinajs.cn/list=sh600030",
            headers={"Referer": "https://finance.sina.com.cn"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            body = resp.read().decode("gbk", errors="ignore")
        if "600030" in body and '"' in body:
            return True, "正常 (HTTP 200, 有报价)"
        return False, f"响应异常: {body[:60]!r}"
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:100]}"


def probe_baostock_concurrent(workers: int = 6, symbols: int = 6):
    """baostock 并发压测：模拟 T2-3 并行流水线（6 workers × 6 只并发查询）。
    
    仅周流水线/手动触发（--concurrent-test），不进常规 30min tick。
    返回 (ok, detail)。
    """
    import concurrent.futures
    import time
    try:
        from analysis.bs_session import ensure_login
        # 2026-12-18：改走 bs_session 封装层（内部 with _bs_lock 串行化）。
        # baostock socketutil 是全局单 socket，裸调并发必然报文串话
        # → 12-12 周流水线此步失败的根因；生产所有查询都走封装层，仅压测脚本漏了。
        from analysis.bs_session import query_history_k_data_plus as _bs_query
        if not ensure_login():
            return False, "登录失败（ensure_login=False）"
        
        # 选 6 只代表性股票（关注池前 6 只）
        test_symbols = ["sh.600030", "sh.601066", "sh.600036", "sh.601995", "sz.000987", "sh.600584"][:symbols]
        
        def query_one(sym):
            t0 = time.time()
            rs = _bs_query(
                sym, "date,close",
                start_date="2026-10-28", end_date="2026-11-04",
                frequency="d", adjustflag="2")
            dur = round(time.time() - t0, 2)
            if rs is None or rs.error_code != "0":
                return False, f"{sym}: {getattr(rs, 'error_msg', 'None') if rs else 'rs=None'}"
            rows = []
            while rs.next() and len(rows) < 10:
                rows.append(rs.get_row_data())
            if len(rows) >= 1:
                return True, f"{sym} OK ({dur}s, {len(rows)}行)"
            return False, f"{sym}: 0行"
        
        failed = []
        t0 = time.time()
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(query_one, sym) for sym in test_symbols]
            for fut in concurrent.futures.as_completed(futures):
                ok, detail = fut.result()
                if not ok:
                    failed.append(detail)
        total_dur = round(time.time() - t0, 2)
        
        if failed:
            return False, f"并发 {workers}w × {symbols}sym 耗时 {total_dur}s，失败: {'; '.join(failed[:3])}"
        return True, f"并发 {workers}w × {symbols}sym 全通过，耗时 {total_dur}s"
    except Exception as e:
        return False, f"{type(e).__name__}: {str(e)[:100]}"


WRITER_CUTOFF = datetime.strptime("15:45", "%H:%M").time()  # 写入方 portfolio-sim-daily 15:40 跑，留 5min 余量


def _sim_state_expected_date(today_str, now_dt, tdays):
    """按交易日历推算 sim_state 的『应有日期』：
    - 交易日 15:45 之后：应来自今天（当日 15:40 写入应已完成）
    - 交易日 15:45 之前：应来自前一交易日（当日写入尚未发生）
    - 非交易日：应来自最近一个交易日
    日历为空时返回 None（调用方走兜底口径）。"""
    upto = [d for d in tdays if d <= today_str]
    if not upto:
        return None
    if is_trading_day(today_str):
        if now_dt.time() >= WRITER_CUTOFF:
            return today_str
        return upto[-2] if len(upto) >= 2 else upto[-1]
    return upto[-1]


def _sim_state_stale(mtime_ts, now_dt, tdays=None):
    """纯函数：按『交易日滞后』判定 sim_state 是否过期，返回 (stale, msg)。

    2026-11-16 修复根因：原实现交易日用自然小时 age>24h 判定，但写入方
    portfolio-sim-daily 只在交易日 15:40 写 state —— 周五 15:40 → 周一 15:31
    自然钟 71.8h、实际交易日滞后 0 天，原口径每周一/节后上午必误报 ⚠️。
    改按交易日历 SSOT 计滞后（AGENTS.md 铁律：滞后按交易日计，复用 analysis/service）。
    日历不可得时退化为吸收周末的 72h 自然钟兜底阈值。
    """
    age_h = (now_dt.timestamp() - mtime_ts) / 3600
    mtime_date = datetime.fromtimestamp(mtime_ts).strftime("%Y-%m-%d")
    today_str = now_dt.strftime("%Y-%m-%d")
    if tdays is None:
        tdays = get_trading_days()
    if not tdays:
        stale = age_h > 72
        if stale:
            return True, f"⚠️ sim_state 滞后 {age_h:.1f}h (>72h 兜底阈值，交易日历不可用)"
        return False, f"新鲜 ({age_h:.1f}h 前，日历兜底口径)"
    expected = _sim_state_expected_date(today_str, now_dt, tdays)
    if expected is None:
        return False, f"新鲜 ({age_h:.1f}h 前)"
    lag_tdays = sum(1 for d in tdays if mtime_date < d <= expected)
    if mtime_date < expected:
        tag = "[交易日]" if is_trading_day(today_str) else "[非交易日]"
        return True, (f"⚠️ {tag} sim_state 滞后 {lag_tdays} 个交易日 "
                      f"(state={mtime_date}, 应≥{expected}, 自然钟 {age_h:.1f}h)")
    return False, f"新鲜 (state={mtime_date}, 自然钟 {age_h:.1f}h)"


def check_sim_state():
    """模拟盘状态新鲜度（软检查，不参与连续失败计数）。

    2026-11-16 口径修正：滞后按交易日计（analysis.service 日历 SSOT），不再用
    自然小时>24h —— 写入方只在交易日 15:40 写，周末/节后自然钟必然>24h，
    原口径每周一上午误报（71.8h 假告警实录）。交易日 15:45 后应来自当天，
    之前应来自前一交易日；缺席任一交易日即告警。非交易日与旧版一致为软黄标。
    """
    if not os.path.exists(SIM_STATE):
        return False, "state 文件缺失"
    return _sim_state_stale(os.path.getmtime(SIM_STATE), datetime.now())


PROBES = {"baostock": probe_baostock, "sina_hq": probe_sina}
SOFT_CHECKS = {"sim_state": check_sim_state}


def run_tick():
    _install_net_guard()
    state = _load_state()
    sources = state.setdefault("sources", {})
    alerts, recoveries = [], []

    for name, probe in PROBES.items():
        t0 = time.time()
        ok, detail = _run_probe(probe)
        dur = round(time.time() - t0, 2)
        rec = sources.setdefault(name, {"consecutive_fails": 0, "last_ok_ts": None,
                                        "incident_alerted": False, "last_detail": ""})
        rec["last_detail"] = detail
        rec["last_probe_ts"] = datetime.now().isoformat(timespec="seconds")
        rec["last_probe_dur_s"] = dur
        if ok:
            rec["consecutive_fails"] = 0
            rec["last_ok_ts"] = rec["last_probe_ts"]
            if rec.get("incident_alerted"):
                recoveries.append(f"✅ {name} 已恢复（{detail}）")
                rec["incident_alerted"] = False
        else:
            rec["consecutive_fails"] += 1
            if rec["consecutive_fails"] >= ALERT_THRESHOLD and not rec.get("incident_alerted"):
                alerts.append(f"🔴 {name} 连续 {rec['consecutive_fails']} 次失败（阈值 {ALERT_THRESHOLD}）\n   详情: {detail}")
                rec["incident_alerted"] = True
                rec["first_alert_ts"] = rec["last_probe_ts"]

    # 软检查（不计数，面板展示；交易日 >24h 升级为 Warning 推送）
    for name, chk in SOFT_CHECKS.items():
        try:
            ok, detail = _run_probe(chk)
        except Exception as e:
            ok, detail = False, str(e)[:80]
        rec = sources.setdefault(name, {"consecutive_fails": 0, "last_ok_ts": None,
                                        "incident_alerted": False, "last_detail": ""})
        prev = rec.get("last_detail", "")
        rec["last_detail"] = detail
        rec["last_probe_ts"] = datetime.now().isoformat(timespec="seconds")
        # 2026-11-17 修复：软检查告警必须按「状态」判重，不能按 detail 字面判重。
        # 原因：_sim_state_stale 的文案里带「自然钟 {age_h:.1f}h」，每 30min tick 必然漂移，
        # detail != prev 恒真 → 同一 NOT-STALE 状态每轮推送一次（13:07 tick 实际推送
        # 「🟡 sim_state: 新鲜 (...)」= 自相矛盾的假告警，且对外推送不可撤回）。
        # 判据改为：新鲜度翻转（ok False→True / True→False）才算状态变化。
        state_key = f"soft_ok_{name}"
        prev_ok = rec.get(state_key)
        rec[state_key] = ok
        flipped = (prev_ok is not None) and (prev_ok != ok)
        # 推送判据（2026-11-17 修复，事故：13:07 tick 推了「🟡 sim_state: 新鲜 (…)」）：
        #  · ⚠️ 类（未过新鲜度判定的真滞后）：detail 变化即推（含自然钟漂移），保持可观测；
        #  · 其余文案：只在状态翻转 / 首次见到时才推 —— 文案里带会漂移的数字（自然钟 X.Xh），
        #    detail != prev 恒真，若一并按 detail 判重，同一个「未过判定但文案看似正常」的状态
        #    每 30min 推一条自相矛盾的假告警。
        if not ok:
            if "⚠️" in detail:
                if detail != prev or flipped or prev_ok is None:
                    alerts.append(f"⚠️ {name}: {detail}")
            elif flipped or prev_ok is None:
                # 2026-12-04：ok=False 必然「不新鲜」（文案两种：⚠️ 真滞后 / 无 ⚠️ 的缺失或未过判定），
                # 因此「首次见到该状态」也要推；prev_ok is None 只在状态文件缺键时出现（如迁移/重写后），
                # 若跳过会让一个持续不新鲜的状态永久静默（旧版每轮都推）。
                alerts.append(f"🟡 {name}: {detail}")

    _save_state(state)

    # ── Telegram 推送（Critical 优先，幂等：每事故一次）──
    if alerts:
        sent = _push_critical("\n\n".join(alerts))
        if sent:
            print(f"📨 Critical 已推送: {len(alerts)} 条")
    if recoveries:
        try:
            from send_telegram import send_with_retry
            send_with_retry("🟢 [RECOVERY] 数据源哨兵\n\n" + "\n".join(recoveries), max_retries=2)
        except Exception as e:
            print(f"⚠️ 恢复通知失败: {e}")

    write_dashboard(state)
    return alerts, recoveries


def write_dashboard(state):
    """生成 Heartbeat Dashboard（Markdown 表格）"""
    os.makedirs(os.path.dirname(DASHBOARD_MD), exist_ok=True)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [
        f"# 💓 Heartbeat Dashboard",
        f"_自动生成 @ {now}（每 30 分钟刷新 by data_source_sentry）_",
        "",
        "## 数据源哨兵",
        "| 数据源 | 状态 | 连续失败 | 最近探测 | 详情 |",
        "|:---|:---|:---:|:---|:---|",
    ]
    for name, rec in state.get("sources", {}).items():
        fails = rec.get("consecutive_fails", 0)
        if name in SOFT_CHECKS:
            status = "🟢" if ("滞后" not in rec.get("last_detail", "") and "缺失" not in rec.get("last_detail", "")) else "🟡"
        else:
            status = "🟢" if fails == 0 else ("🟡" if fails < ALERT_THRESHOLD else "🔴")
        lines.append(f"| {name} | {status} | {fails} | {rec.get('last_probe_ts','-')[5:16]} | {rec.get('last_detail','-')[:50]} |")

    lines += ["", "## 模拟盘快照", ""]
    try:
        if os.path.exists(MIRROR_CSV):
            import pandas as pd
            df = pd.read_csv(MIRROR_CSV).sort_values("date")
            last = df.iloc[-1]
            lines.append(f"- 最近权益镜像: **{last['date']}** 总权益 ¥{last['total_equity']:,.0f} ({last['return_pct']:+.2f}%)，已累计 {len(df)} 个交易日")
        else:
            lines.append("- 权益镜像: 未生成（T1-4 待首跑）")
    except Exception as e:
        lines.append(f"- 权益镜像读取失败: {e}")

    active_ov = []
    ov_file = os.path.join(WORKSPACE, "config", "gate_overrides.json")
    if os.path.exists(ov_file):
        try:
            with open(ov_file, encoding="utf-8") as f:
                ovs = json.load(f).get("overrides", {})
            now = datetime.now()
            for cat, ov in ovs.items():
                until = datetime.fromisoformat(ov["disabled_until"])
                if now < until:
                    active_ov.append(f"{cat}（至 {ov['disabled_until'][5:16]}: {ov.get('reason','')[:30]}）")
        except Exception as e:
            print(f"⚠️ overrides 读取失败（面板开关状态缺失）: {e}")
    lines += ["", "## 门禁开关状态", ""]
    if active_ov:
        lines += [f"- ⏸️ 临时禁用: {'; '.join(active_ov)}"]
    else:
        lines.append("- ✅ 全部 15 门禁启用（无 override）")

    # 重写型写点备份保护（backup_guard 铁律）
    if os.path.exists(DASHBOARD_MD):
        import shutil
        try:
            shutil.copy2(DASHBOARD_MD, DASHBOARD_MD + ".bak")
        except Exception as e:
            print(f"⚠️ 面板备份失败（继续写入）: {e}")
    tmp = DASHBOARD_MD + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, DASHBOARD_MD)


def main():
    if CONCURRENT_TEST:
        # 并发压测模式（仅周流水线/手动）
        ok, detail = probe_baostock_concurrent()
        print(f"{'✅' if ok else '❌'} baostock 并发压测: {detail}")
        return 0 if ok else 1
    
    alerts, recoveries = run_tick()
    if alerts:
        print(f"🔴 {len(alerts)} 条告警")
        return 1
    if recoveries:
        print(f"🟢 {len(recoveries)} 条恢复通知")
    print("✅ 哨兵 tick 完成")
    return 0


if __name__ == "__main__":
    sys.exit(main())
