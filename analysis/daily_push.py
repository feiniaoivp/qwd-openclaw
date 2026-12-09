#!/usr/bin/env python3
"""
每日收盘推送脚本 (Command 模式)
==================================
直接运行 close_scan_v2.py 并通过 send_telegram 推送结果。
用于 command cron 直连，避免 LLM 子进程 503 阻断。
"""

import sys
import json
import subprocess
import os
import shutil
from typing import Optional
from datetime import datetime, timedelta

WORKSPACE = "/Users/duguke/.openclaw/workspace"
if WORKSPACE not in sys.path:
    sys.path.insert(0, WORKSPACE)

from send_telegram import send_with_retry


def run_market_health_score():
    """运行 030 市场健康度评分并落盘 data/market_health_<date>.json。

    2026-12-04 接线：signal_audit/daily-supervision-review(19:03) 读当日
    market_health json，但生产者从未接入任何 cron（最后落盘 2026-10-18），
    审计常期显示"市场分 -"。挂在 close_scan 成功后跑（需要收盘行情上下文）；
    失败仅告警不阻断推送（主产物 close_scan 已完成）。
    """
    try:
        result = subprocess.run(
            [sys.executable, "analysis/market_health_score.py"],
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            # 实测全量耗时 3~4min（新浪全A spot 70页分页拉取），留足余量；
            # 失败/超时均不阻断主推送，仅打印告警（19:03 审计侧自带缺失容错）。
            timeout=540,
        )
        marker = "=====MARKET_HEALTH_SCORE====="
        if result.returncode == 0 and marker in result.stdout:
            import re as _re
            m = _re.search(rf"{marker}(.*?)=====MARKET_HEALTH_END=====", result.stdout, _re.DOTALL)
            if m:
                score = json.loads(m.group(1)).get("summary", {}).get("total_score")
                print(f"market_health_score 完成: total={score}")
                return True
        print(f"⚠️ market_health_score 未产出有效结果 rc={result.returncode}(不阻断)，stderr尾: {result.stderr[-300:]}")
        return False
    except subprocess.TimeoutExpired:
        print("⚠️ market_health_score 超时(>540s)，跳过(不阻断收盘推送)")
        return False
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ market_health_score 异常(不阻断): {type(e).__name__}: {e}")
        return False


# ── 2026-10-11 新增：产物落盘 + 数据滞后可见化 ─────────────────────────────
# 背景：收盘扫描此前只推 Telegram 不落盘，T 日收盘信号无档案可查
# （10-11 晨引用 10-09_dual.md 时发现其指标实际只到 10-08，被迫手动重跑全池）。


def _expected_latest_trading_date() -> str:
    """最近一个交易日（含今天）。交易日判定走 analysis.service 单一来源。"""
    from analysis.service import is_trading_day

    d = datetime.now()
    for _ in range(10):
        ds = d.strftime("%Y-%m-%d")
        if is_trading_day(ds):
            return ds
        d -= timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def check_staleness(data: dict) -> str:
    """数据滞后校验：滞后时返回警告前缀文本，正常返回空串。"""
    warnings = []
    expected = _expected_latest_trading_date()
    data_date = data.get("data_date") or ""
    if data_date and data_date != expected:
        warnings.append(
            f"⚠️ 行情日期滞后: 预期 {expected}，实际 {data_date}（指标口径以 {data_date} 为准）"
        )
    # K线滞后检测：spot 收盘 与 hist 最后一根收盘 不一致的占比
    # （baostock 当日K线未更新时，指标会静默退回 T-1 口径，必须显式告警）
    rows = data.get("watchlist_scan") or []
    total = mism = 0
    for r in rows:
        ind = r.get("indicators") or {}
        hp = (ind.get("ema_trend") or {}).get("price")
        sp = r.get("price")
        if hp and sp:
            total += 1
            if abs(sp - hp) / hp > 0.001:
                mism += 1
    if total and mism / total > 0.3:
        warnings.append(
            f"⚠️ K线滞后: {mism}/{total} 只 K线收盘不等于spot收盘（指标可能仍基于 T-1，信号降权看待）"
        )
    # 2026-10-13: 单票价格 sanity——spot价 与 K线价 偏离>25% 直接告警。
    # 10-12 事故: 601061 坏K线 15.82 vs 真实 10.80(偏离46%), 整体不一致占比仅 1/36,
    # 未达上面 30% 旧阈值而漏网; 单票级坏数据必须逐票拦截。
    bad = []
    for r in rows:
        ind = r.get("indicators") or {}
        hp = (ind.get("ema_trend") or {}).get("price")
        sp = r.get("price")
        if hp and sp and abs(sp - hp) / hp > 0.25:
            bad.append(f"{r.get('symbol', '')} {r.get('name', '')}: 报告价 {sp} vs K线 {hp}")
    if bad:
        warnings.append(
            "🔴 单票价格异常(偏离>25%, 数据源疑似损坏, 信号不可信): " + "; ".join(bad[:5])
        )
    return ("\n".join(warnings) + "\n\n") if warnings else ""


def persist_artifacts(data: dict, summary_text: str) -> list:
    """落盘收盘扫描产物（md 简报 + slim JSON），返回写入路径列表。"""
    data_date = data.get("data_date") or data.get("date") or datetime.now().strftime("%Y-%m-%d")
    daily_dir = os.path.join(WORKSPACE, "analysis", "daily")
    os.makedirs(daily_dir, exist_ok=True)
    slim = {
        "data_date": data.get("data_date"),
        "scan_run_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_source": data.get("data_source"),
        "summary": data.get("summary"),
        "market_overview": data.get("market_overview"),
        "moneyflow_degraded": bool((data.get("moneyflow") or {}).get("degraded")),
        "stocks": [
            {
                "symbol": r.get("symbol"),
                "name": r.get("name"),
                "price": r.get("price"),
                "change_pct": r.get("change_pct"),
                "signal": r.get("signal"),
                "scan_error": r.get("error"),
                "trend": (r.get("indicators") or {}).get("ema_trend", {}).get("trend"),
                "stop_long": (r.get("indicators") or {}).get("atr", {}).get("stop_long"),
                "support": (r.get("indicators") or {}).get("support_resistance", {}).get("support_recent"),
                "resistance": (r.get("indicators") or {}).get("support_resistance", {}).get("resistance_recent"),
                "vol_ratio": (r.get("indicators") or {}).get("volume", {}).get("vol_ratio"),
            }
            for r in (data.get("watchlist_scan") or [])
        ],
    }
    paths = []
    md_path = os.path.join(daily_dir, f"{data_date}_close_scan.md")
    header = (
        f"# 收盘全池扫描 {data_date}\n\n"
        f"- 数据日期: {data.get('data_date')} | 数据源: {data.get('data_source')}\n"
        f"- 生成: {datetime.now().strftime('%Y-%m-%d %H:%M')}（daily-a-share-telegram-push 18:30 cron 落盘）\n\n"
    )
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(header + summary_text + "\n")
    paths.append(md_path)

    json_path = os.path.join(daily_dir, f"{data_date}_close_scan.json")
    _bak(json_path)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(slim, f, ensure_ascii=False, indent=1)
    paths.append(json_path)
    # 2026-10-11(#1): 全量 JSON 落盘到 pipeline_cache，供次日盘前 scan 阶段直接
    # 消费——06:00 开盘前 spot=昨收、K线=到昨收，与昨夜 18:30 扫描数据完全等价，
    # 复用可省一次全池重扫并消除盘前数据源抖动。保留最近 10 份。
    cache_dir = os.path.join(WORKSPACE, "data", "pipeline_cache")
    os.makedirs(cache_dir, exist_ok=True)
    full_path = os.path.join(cache_dir, f"close_scan_{data_date}.json")
    _bak(full_path)
    with open(full_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, default=str)
    paths.append(full_path)
    try:
        import glob as _glob
        old = sorted(_glob.glob(os.path.join(cache_dir, "close_scan_*.json")))
        for p in old[:-10]:
            os.remove(p)
    except Exception:  # noqa: BLE001
        pass
    return paths


def _bak(path):
    """写前 .bak 备份（backup_guard 铁律 2026-10-31 接入；失败仅告警不阻断）"""
    try:
        if os.path.exists(path):
            shutil.copy2(path, path + ".bak")
    except Exception as _e:
        print(f"⚠️ 写前备份失败(不阻断): {path}: {_e}", file=sys.stderr)


def _fallback_brief_from_universe(expected_date: str) -> str | None:
    """晚间降级简报（方案 B，2026-11-26 用户批准）：close_scan 超时/失败时，
    用当日 15:35 universe-daily-l1l3 班的落盘产物拼半口径简报。
    返回 None = 无可用降级产物（调用方保持原失败告警路径）。
    来源均为落盘文件，零网络调用（晚间数据源劣化窗口不添堵）。"""
    import glob as _glob
    uni_dir = os.path.join(WORKSPACE, "data", "universe")
    # ① 当日 universe summary（L1/L2/L3 全链统计）
    sum_path = os.path.join(uni_dir, f"daily_summary_{expected_date}.json")
    # ② 当日候选（candidates_daily.json 单文件覆盖写，靠 as_of 校验归属日）
    cand_path = os.path.join(uni_dir, "candidates_daily.json")
    if not os.path.exists(sum_path):
        return None
    try:
        s = json.load(open(sum_path, encoding="utf-8"))
        if s.get("date") != expected_date:
            return None
        l1 = (s.get("steps") or {}).get("l1") or {}
        l3 = (s.get("steps") or {}).get("l3") or {}
        lines = [
            f"⚠️ 降级口径（晚间 close_scan 超时，主报告缺失）",
            f"📅 {expected_date} 全池筛选（15:35 班产物）:",
            f"  L1 池 {l1.get('count', '?')} 只 | L3 打分 {l3.get('n_scored', '?')} 只 | 候选 {l3.get('candidates', '?')} 只",
        ]
        if os.path.exists(cand_path):
            try:
                c = json.load(open(cand_path, encoding="utf-8"))
                if c.get("as_of") == expected_date:
                    cands = c.get("candidates") or []
                    sd = c.get("score_distribution") or {}
                    rg = (c.get("regime") or {}).get("regime", "?")
                    lines.append(f"  政权 {rg} | top1 {sd.get('top1_score', '?')}")
                    for x in cands[:5]:
                        lines.append(f"    {x.get('symbol')} {x.get('name')} {x.get('total_score')}")
                    if len(cands) > 5:
                        lines.append(f"    …共 {len(cands)} 只")
            except Exception:
                pass
        lines.append("[来源: universe_daily_runner, data/universe/daily_summary_*.json | 半口径: 无 close_scan 全池信号]")
        return "\n".join(lines)
    except Exception:
        return None


def _pre_run_wrapper_probe() -> Optional[str]:
    """运行前自检：探针调用 FinancialDataFetcher.get_daily_hist(asof_floor=...)。

    背景（2026-12-09）：c2fee46 修复落地后 18:30 cron 仍复现 TypeError（栈帧行号与
    任何 commit 版本都不吻合，疑似当时磁盘源码/字节码中间态），且 error-scan 未覆盖
    该段日志 → 崩溃静默到 20:48 才被发现。此探针在同一解释器内直接断言包装签名，
    源码/缓存不一致时第一时间在日志里报白纸黑字。
    """
    try:
        import importlib
        import inspect
        m = importlib.import_module("close_scan_v2") if WORKSPACE in sys.path else None
        if m is None:
            sys.path.insert(0, os.path.join(WORKSPACE, "analysis"))
            m = importlib.import_module("close_scan_v2")
        sig = inspect.signature(m.FinancialDataFetcher.get_daily_hist)
        if "asof_floor" not in sig.parameters:
            return f"FinancialDataFetcher.get_daily_hist 缺 asof_floor 参数（签名={sig}）——源码/缓存与预期不符，勿跑全池扫描"
        return None
    except Exception as e:  # noqa: BLE001 —— 探针自身失败也要可见，但不阻断主流程
        return f"wrapper probe 异常（不阻断，仅告警）: {e}"


def run_and_push():
    # 运行 close_scan_v2 并捕获 JSON 输出
    # 2026-11-23: TimeoutExpired 原先未被捕获 → 裸 traceback 退出（无 TG 告警、无降级）。
    # 实证：11-23 18:30 close_scan_v2 晚间数据源慢耗尽 720s → exit 1。现捕获后显式告警。
    _probe_fail = _pre_run_wrapper_probe()
    if _probe_fail:
        print(f"❌ [pre-run probe] {_probe_fail}")
    try:
        # 2026-12-09 取证（memory/2026-12-09.md）：close_scan 晚间 >1500s 超时真因 =
        # exec/cron 环境 http_proxy=7890 毒化 akshare 对东财的直连（每票 ~200s ProxyError
        # 才落新浪兜底）+ baostock 黑名单重试。close_scan 的数据源（东财/新浪/腾讯/baostock）
        # 全是国内站，子进程内清掉代理 env，直连即可；TG 推送在本进程不受影响。
        _scan_env = {k: v for k, v in os.environ.items()
                     if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}
        _scan_env["no_proxy"] = "*"
        result = subprocess.run(
            [sys.executable, "analysis/close_scan_v2.py"],
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            env=_scan_env,
            # 2026-10-06: 实测 close_scan_v2 全池扫描 363.7s（资金流占 2m18s），原写死 120s 必超时。
            # 2026-11-30: 晚间数据源系统性劣化，11-23/25/26/27 连续 4 次在 720s 内部超时 exit 1
            # （cron 层未 SIGTERM，实测上限为 payload timeoutSeconds=1800s），故内部超时提至 1500s，
            # 仍留 300s 余量低于 cron 层 1800s 上限。
            timeout=1500
        )
    except subprocess.TimeoutExpired:
        error_msg = f"❌ close_scan_v2 超时(>1500s)，晚间数据源慢（{datetime.now().strftime('%Y-%m-%d')}）。今日收盘扫描未完成，请人工补跑。"
        print(error_msg)
        try:
            send_with_retry(error_msg, parse_mode='')
        except Exception:
            pass
        # 2026-11-26 方案 B 降级：晚间数据源连续劣化（11-25/26 实证），改推 15:35
        # universe 班落盘产物的半口径简报，保证当晚有可用口径（标注降级，不冒充全池）。
        fb = _fallback_brief_from_universe(_expected_latest_trading_date())
        if fb:
            fb_result = send_with_retry(fb, parse_mode='')
            print(f"降级简报推送: {fb_result.get('ok')}")
            # 2026-11-29: 降级简报已送达用户 = 任务目标达成，return True 避免 cron 标 error（close_scan 超时是晚间数据源系统性劣化，已降级不应算失败）
            if fb_result.get('ok'):
                return True
        else:
            print("⚠️ 无可用 universe 降级产物，仅发失败告警")
        return False
    
    if result.returncode != 0:
        error_msg = f"❌ close_scan_v2 执行失败:\n{result.stderr}"
        print(error_msg)
        send_with_retry(error_msg, parse_mode='')
        fb = _fallback_brief_from_universe(_expected_latest_trading_date())
        if fb:
            fb_result = send_with_retry(fb, parse_mode='')
            print(f"降级简报推送: {fb_result.get('ok')}")
            # 2026-11-29:同上——降级简报送达即视为成功
            if fb_result.get('ok'):
                return True
        return False
    
    # 提取 JSON：close_scan_v2 在 =====CLOSE_SCAN_RESULT===== 与 =====CLOSE_SCAN_END===== 之间输出主体 JSON，
    # 后续还可能拼接其他结果块，不能用 find('{') 取到末尾（会 Extra data）。
    output = result.stdout
    marker_re = r"=====CLOSE_SCAN_RESULT=====(.*?)=====CLOSE_SCAN_END====="
    m = __import__("re").search(marker_re, output, __import__("re").DOTALL)
    try:
        if m:
            data = json.loads(m.group(1).strip())
        else:
            # 兼容旧格式：单 JSON 块直接截到末尾
            start = output.find('{')
            if start >= 0:
                data = json.loads(output[start:].strip())
            else:
                raise ValueError("输出中未找到 JSON 或 CLOSE_SCAN 标记")
    except json.JSONDecodeError as e:
        error_msg = f"❌ JSON 解析失败: {e}\n输出前500字符: {output[:500]}"
        print(error_msg)
        send_with_retry(error_msg, parse_mode='')
        return False
    
    # 生成简报文本
    summary = format_summary(data)

    # 2026-10-11: 先落盘再推送（推送失败也有档案），随后附加滞后告警。
    try:
        persisted = persist_artifacts(data, summary)
        print(f"已落盘: {persisted}")
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 落盘失败(不影响推送): {e}")

    # 2026-12-04: 接线 030 市场健康度评分（供 19:03 daily-supervision-review 读当日分），
    # 失败不阻断推送。
    run_market_health_score()

    staleness = check_staleness(data)
    if staleness:
        summary = staleness + summary

    # 发送到 Telegram (纯文本模式)
    send_result = send_with_retry(summary, parse_mode='')
    print(f"Telegram 发送结果: {send_result.get('ok')}")
    
    return send_result.get('ok', False)


def format_summary(data: dict) -> str:
    """格式化每日收盘简报 (纯文本)"""
    lines = []
    
    date = data.get('date', '')
    is_td = data.get('is_trading_day', True)
    data_date = data.get('data_date', '')
    source = data.get('data_source', '')
    
    # 2026-10-11: 非交易日但扫描仍有数据（如周末手动 force）时照常渲染，
    # 只有真正空扫描才跳过 —— 避免有档案数据却推“跳过”造成误导。
    if not is_td and not data.get('watchlist_scan'):
        return f"📅 {date} 非交易日，跳过扫描"
    
    lines.append(f"📊 A股收盘扫描 {date}")
    lines.append(f"数据日期: {data_date} | 数据源: {source}")
    lines.append("")
    
    # 市场概览
    mo = data.get('market_overview', {})
    if mo:
        lines.append(f"📈 市场概览: 上涨 {mo.get('up',0)} 只 | 下跌 {mo.get('down',0)} 只 | 成交额 {mo.get('total_amount_billion',0):.1f}亿")
        lines.append("")
    
    # 汇总
    summary = data.get('summary', {})
    lines.append("🎯 信号汇总:")
    lines.append(f"  🟢 强烈买入: {summary.get('strong_buy',0)}")
    lines.append(f"  🟢 关注: {summary.get('watch',0)}")
    lines.append(f"  🟡 中性: {summary.get('neutral',0)}")
    lines.append(f"  🟠 谨慎: {summary.get('caution',0)}")
    lines.append(f"  🔴 强烈卖出: {summary.get('strong_sell',0)}")
    lines.append(f"  ❌ 失败: {summary.get('fail_count',0)}")
    lines.append("")
    
    # 强烈买入/卖出详情
    scan = data.get('watchlist_scan', [])
    strong_buys = [s for s in scan if s.get('signal',{}).get('level','').startswith('🟢')]
    strong_sells = [s for s in scan if s.get('signal',{}).get('level','').startswith('🔴')]
    
    if strong_buys:
        lines.append("🟢 强烈买入:")
        for s in strong_buys[:5]:
            sig = s.get('signal', {})
            lines.append(f"  {s.get('name')}({s.get('symbol')}) ¥{s.get('price')} {sig.get('level')} | {sig.get('reasons','')[:60]}")
        lines.append("")
    
    if strong_sells:
        lines.append("🔴 强烈卖出:")
        for s in strong_sells[:5]:
            sig = s.get('signal', {})
            lines.append(f"  {s.get('name')}({s.get('symbol')}) ¥{s.get('price')} {sig.get('level')} | {sig.get('risks','')[:60]}")
        lines.append("")
    
    # 中联重科
    zl = data.get('zhonglian')
    if zl and 'error' not in zl:
        lines.append("🏭 中联重科双策略:")
        pf = zl.get('portfolio', {})
        s1 = pf.get('strategy1', {})
        s2 = pf.get('strategy2', {})
        lines.append(f"  策略1(MACD+RSI<50): {'持仓' if s1.get('position') else '空仓'} 入场{s1.get('entry_price')} 现价{zl.get('price')} 资金{s1.get('capital')}")
        lines.append(f"  策略2(综合最优): {'持仓' if s2.get('position') else '空仓'} 入场{s2.get('entry_price')} 现价{zl.get('price')} 资金{s2.get('capital')}")
        lines.append(f"  总净值: ¥{pf.get('total_value',0):,.0f} ({pf.get('total_return_pct',0):+.2f}%)")
        if data.get('zhonglian_messages'):
            lines.append("  今日动作: " + " | ".join(data['zhonglian_messages']))
        lines.append("")
    
    # 盘中预警
    triggered = data.get('strategy_alert_triggered', [])
    if triggered:
        lines.append("🔔 盘中预警触发:")
        for a in triggered[:5]:
            lines.append(f"  {a.get('name')}({a.get('symbol')}) {a.get('level_name')}: {a.get('msg')}")
        lines.append("")

    # 资金流（东财）
    mf = data.get('moneyflow')
    if mf and not mf.get('error'):
        try:
            _adir = os.path.join(WORKSPACE, 'analysis')
            if _adir not in sys.path:
                sys.path.insert(0, _adir)
            from moneyflow_report import render_moneyflow, moneyflow_highlights
            lines.append(render_moneyflow(mf).rstrip())
            hl = moneyflow_highlights(mf)
            if hl:
                lines.append("")
                lines.append("💡 资金面要点:")
                for h in hl[:8]:
                    lines.append(f"  {h}")
            lines.append("")
        except Exception as e:  # noqa: BLE001
            lines.append(f"💰 资金流渲染失败: {e}")
            lines.append("")

    lines.append("---")
    lines.append("完整 JSON 见控制台输出或日志")

    return "\n".join(lines)


if __name__ == "__main__":
    success = run_and_push()
    sys.exit(0 if success else 1)
