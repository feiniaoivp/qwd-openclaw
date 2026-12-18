#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""guard_effectiveness_audit.py — 守卫有效性审计（Learning→Guard 闭环的另一半，2026-11-05）

背景（用户点题「Learning → Guard 进化链条」）：
  现有链条把失败转化为守卫（教训→门禁），但**守卫自身从不被审计**——链条只收紧、不校正。
  一个系统性拦掉 winner 的守卫本身就是 bug。本脚本用失败台账 + 后续行情回答：
  「被守卫拦掉的操作，事后看是对了还是亏了？」

════════ 2026-12-18 口径重写（v2）════════
旧版三处口径缺陷（经逐案审计 + 与 sim 成交账本交叉验证坐实）：
  ① **度量对象错**：旧版只测「事后 T+k 股价涨跌（相对池中位）」，
     但守卫真正要回答的是「**拦截是否改变了最终盈亏**」。
     证据：相对口径与权威成交账本（portfolio_sim_trades.json）一致率仅 40%（6/15）。
  ② **池基准成分错位**：旧版池基准用 build_price_map() 覆盖的 1854 只全市场票，
     而台账 21 只标的**全在关注池内**；关注池 37 只只占池成分 2.0%。
     → 基准改为关注池 WATCHLIST（SSOT: analysis/fib_extension_scan.py）。
  ③ **样本三重重污染**（AGENTS.md「长任务结论必须先做离群归因」铁律）：
     - 重复计数：165 案 → 唯一 (date,symbol,strategy) 仅 132（16 组重复，最高 4 次）
     - 标的集中：bull_trend 12 案**全是 300014 亿纬锂能一只票**；
       bollinger 全是 000987 越秀资本；kdj_cci 16 案 = 2 只票；ema_obv 121 案 → 92/6票
     - 旧版无置信区间 → 小样本（2票/16案）的 kdj_cci 与单票的 bull_trend 被同等对待
     → 本版：按 (date,symbol,strategy) 去重 + 逐票中位 + Wilson 95% CI + 标的数门槛。

v2 口径定义：
  **绝对口径（主口径，绝对盈亏）**
    - 卖出被拦（转持有）：拦对 ⟺ 拦截后持有收益 > 0（信号日就卖的基准 = 0%）
      持有期 = 信号日 → 该票之后首笔 SELL 成交日；无成交则持有到最新可得行情。
    - 买入被拦（未买入）：拦对 ⟺ 拦截后股价收益 < 0（错过的涨幅 = 成本）
  **相对口径（副口径，参考）**
    个股收益 − 关注池同窗口中位收益（保留旧口径，供跨期对照）
  两套数字**同时输出**，verdict 以绝对口径为准。

价格源（合并多源，按日期取最新可用）：
  data/stock_data/{sym}.csv（历史湖，可能滞后）
  data/pipeline_cache/close_scan_{date}.json + analysis/daily/*_close_scan.json（近日收盘全池）

产出:
  analysis/audit/guard_effectiveness_{date}.md   人读报告
  data/failure_cases/guard_effectiveness_{date}.json  结构化结果

退出码: 恒 0（报告型，不阻断；供周流水线/人工阅读）
"""
import os
import sys
import json
import glob
import math
import statistics
from collections import defaultdict
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis.safe_write import backup_atomic_write, backup_atomic_write_text

LEDGER = os.path.join(WORKSPACE, "data", "failure_cases", "ledger.jsonl")
STOCK_DIR = os.path.join(WORKSPACE, "data", "stock_data")
CACHE_DIR = os.path.join(WORKSPACE, "data", "pipeline_cache")
AUDIT_MD_DIR = os.path.join(WORKSPACE, "analysis", "audit")
OUT_JSON_DIR = os.path.join(WORKSPACE, "data", "failure_cases")
SIM_TRADES = os.path.join(WORKSPACE, "data", "portfolio_sim_trades.json")
HORIZONS = (1, 3, 5)

# ── 判定门槛（2026-12-18 收紧：旧版只卡样本数，漏掉「样本集中于少数票」）──
MIN_SAMPLE_FOR_VERDICT = 20     # 案数门槛（沿用）
MIN_SYMBOLS_FOR_VERDICT = 3      # 标的数门槛（新增：单票/双票不得下策略级结论）
MIN_PER_SYMBOL_CASES = 3         # 逐票明细的每票最少案数（少于此票只进「零散」区）
CONF_Z = 1.96                     # Wilson 95%

# 关注池 SSOT（禁止硬编码股票列表）
try:
    from analysis.fib_extension_scan import WATCHLIST
    POOL_SYMBOLS = set(WATCHLIST.keys())
except Exception as e:  # SSOT 不可用 → 显式告警，不静默回落全市场
    print(f"⚠️ 关注池 SSOT 读取失败（{e}）→ 相对口径基准不可用，仅输出绝对口径")
    POOL_SYMBOLS = None


# ═══════════════════ 价格源合并 ═══════════════════

def build_price_map():
    """{sym: {date: close}}——历史湖 + 近日 close_scan 合并"""
    prices = {}
    # 1) 历史湖
    for fp in glob.glob(os.path.join(STOCK_DIR, "*.csv")):
        sym = os.path.basename(fp).replace(".csv", "")
        d = {}
        try:
            import csv
            with open(fp, encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    date = (row.get("date") or "").strip()[:10]
                    try:
                        d[date] = float(row["close"])
                    except (KeyError, TypeError, ValueError):
                        continue
        except OSError:
            continue
        if d:
            prices.setdefault(sym, {}).update(d)
    # 2) 近日收盘全池：slim（analysis/daily，键 stocks）与 full（pipeline_cache，键 watchlist_scan）双形态兼容
    scan_files = (sorted(glob.glob(os.path.join(CACHE_DIR, "close_scan_*.json")))
                  + sorted(glob.glob(os.path.join(WORKSPACE, "analysis", "daily", "*_close_scan.json"))))
    for fp in scan_files:
        try:
            with open(fp, encoding="utf-8") as f:
                data = json.load(f)
            dd = data.get("data_date")
            if not dd:
                continue
            for s in (data.get("stocks") or data.get("watchlist_scan") or []):
                sym = s.get("symbol")
                p = s.get("price")
                if sym and p:
                    prices.setdefault(sym, {})[dd] = float(p)
        except (json.JSONDecodeError, OSError):
            continue
    return prices


def trading_dates_sorted(prices_by_sym):
    """全池并集交易日（升序）——用于 T+k 定位"""
    dates = set()
    for d in prices_by_sym.values():
        dates.update(d.keys())
    return sorted(dates)


def forward_return(prices: dict, sig_date: str, k: int) -> tuple:
    """信号日 → T+k 收盘收益。返回 (ret or None, 信号日价, T+k 价)。"""
    p0 = prices.get(sig_date)
    if p0 is None or p0 <= 0:
        return None, p0, None
    later = sorted(d for d in prices if d > sig_date)
    if len(later) < k:
        return None, p0, None
    pk = prices[later[k - 1]]
    return pk / p0 - 1, p0, pk


# ═══════════════════ 成交台账（权威盈亏口径）═══════════════════

def load_sim_sells():
    """{sym: [SELL 成交日, ...]}（升序）——用于「持有到实际离场」的反事实基准。"""
    sells = defaultdict(list)
    if not os.path.exists(SIM_TRADES):
        print(f"⚠️ sim 成交台账缺失: {SIM_TRADES} → 持有期回落「持有到最新可得行情」")
        return sells
    try:
        with open(SIM_TRADES, encoding="utf-8") as f:
            raw = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        print(f"⚠️ sim 成交台账读取失败({e}) → 持有期回落「持有到最新可得行情」")
        return sells
    rows = raw if isinstance(raw, list) else []
    if not rows and isinstance(raw, dict):
        for v in raw.values():
            if isinstance(v, list):
                rows.extend(v)
    for t in rows:
        if not isinstance(t, dict):
            continue
        if t.get("action") != "SELL":
            continue
        d = str(t.get("date") or "")[:10]
        sym = t.get("symbol")
        if d and sym:
            sells[sym].append(d)
    for sym in sells:
        sells[sym] = sorted(set(sells[sym]))
    return sells


def hold_to_exit_return(prices: dict, sig_date: str, sell_dates: list):
    """拦截后持有收益（绝对口径核心量）。

    持有期 = 信号日 → 该票之后**首笔 SELL 成交日**（真离场）；
    无成交 → 持有到最新可得行情（该票仍被持有中）。
    返回 (ret or None, exit_date or None, exit_kind)
    """
    p0 = prices.get(sig_date)
    if p0 is None or p0 <= 0:
        return None, None, "no_price"
    ks = sorted(d for d in prices if d >= sig_date)
    if not ks:
        return None, None, "no_data"
    later = [d for d in ks if d > sig_date]
    if not later:
        return None, None, "no_later"
    exit_date = None
    kind = "hold_open"
    if sell_dates:
        cands = [d for d in later if d in sell_dates]
        if cands:
            exit_date = cands[0]
            kind = "exited"
    if exit_date is None:
        exit_date = later[-1]
    pk = prices.get(exit_date)
    if pk is None or pk <= 0:
        return None, None, "no_exit_price"
    return pk / p0 - 1, exit_date, kind


# ═══════════════════ 统计工具 ═══════════════════

def wilson_ci(k: int, n: int, z: float = CONF_Z):
    """Wilson 95% 置信区间（比例）。返回 (lo, hi)。"""
    if n <= 0:
        return None, None
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, center - half), min(1.0, center + half)


def median_or_none(xs):
    return statistics.median(xs) if xs else None


# ═══════════════════ 审计主逻辑 ═══════════════════

def load_cases():
    cases = []
    if not os.path.exists(LEDGER):
        return cases
    with open(LEDGER, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") not in ("blocked_signal", "advise_signal"):
                continue
            if e.get("type") == "advise_signal":
                # advise 观察轨：guards.tier=ADVISE，语义与「卖出被拦」相反——
                # 卖出已放行 → 拦截后持有才是反事实；此处按「放行卖出 vs 继续持有」评估。
                cases.append({
                    "date": e.get("date"), "symbol": e.get("symbol"), "name": e.get("name"),
                    "action": "卖出", "strategy": e.get("strategy"),
                    "guard": "tier_advise", "price": (e.get("signal") or {}).get("price"),
                    "position_tier": e.get("position_tier"),
                })
                continue
            guards = e.get("blocked_by") or {}
            primary = sorted(guards.keys())[0] if guards else "unknown"
            cases.append({
                "date": e.get("date"), "symbol": e.get("symbol"), "name": e.get("name"),
                "action": e.get("raw_action"), "strategy": e.get("strategy"),
                "guard": primary, "price": (e.get("signal") or {}).get("price"),
                # [2026-12-07] 决策时持仓分层（新案由 error_attribution 写入；旧案无此键 = None）
                "position_tier": e.get("position_tier"),
            })
    return cases


def dedupe_cases(cases):
    """按 (date, symbol, strategy, guard) 去重——同一信号在同一决策链上被记多次。

    12-18 实测：tier 卖出 165 案 → 唯一组合 132（16 组重复，最高 4 次）。
    重复案字段完全同构（同一 signal/price/reason），属台账重复落盘而非不同决策。
    """
    seen = set()
    out = []
    for c in cases:
        key = (c.get("date"), c.get("symbol"), c.get("strategy"), c.get("guard"))
        if key in seen:
            continue
        seen.add(key)
        out.append(c)
    return out


def pool_benchmark(prices_map, sym, sig_date, k):
    """关注池同窗口中位收益（剔除本票）。池成分 = WATCHLIST SSOT。"""
    if POOL_SYMBOLS is None:
        return None
    pool = []
    for sym2 in POOL_SYMBOLS:
        if sym2 == sym:
            continue
        d2 = prices_map.get(sym2)
        if not d2:
            continue
        r2, _, _ = forward_return(d2, sig_date, k)
        if r2 is not None:
            pool.append(r2)
    return statistics.median(pool) if pool else None


def audit():
    prices_map = build_price_map()
    cases = load_cases()
    n_raw = len(cases)
    cases = dedupe_cases(cases)
    n_dedup = len(cases)
    sell_dates = load_sim_sells()

    # 逐案评估（绝对口径 + 相对口径 + 固定 T+k 窗口）
    rows = []
    for c in cases:
        sym_prices = prices_map.get(c["symbol"], {})
        evals = {}
        for k in HORIZONS:
            ev = {"ret": None, "excess": None, "pool_bench": None,
                  "status": "pending", "verdict": "unknown",
                  "abs_hold_ret": None, "abs_exit_date": None, "abs_exit_kind": None}
            # ── 绝对口径：持有到离场 ──
            hold_ret, exit_date, kind = hold_to_exit_return(sym_prices, c["date"], sell_dates.get(c["symbol"], []))
            if hold_ret is not None:
                ev["abs_hold_ret"] = round(hold_ret, 6)
                ev["abs_exit_date"] = exit_date
                ev["abs_exit_kind"] = kind
                if c["action"] == "买入":
                    # 买入被拦：错过的涨幅 = 成本 → 股价跌 = 拦对
                    ev["verdict"] = "guard_right" if hold_ret < 0 else "guard_cost"
                else:
                    # 卖出被拦（转持有）：信号日就卖的基准 = 0% → 持有收益 >0 = 拦对
                    ev["verdict"] = "guard_right" if hold_ret > 0 else "guard_cost"
            # ── 固定 T+k 窗口（绝对 + 关注池相对）──
            ret, p0, pk = forward_return(sym_prices, c["date"], k)
            if ret is not None:
                ev["ret"] = round(ret, 6)
                bench = pool_benchmark(prices_map, c["symbol"], c["date"], k)
                if bench is not None:
                    ev["pool_bench"] = round(bench, 6)
                    ev["excess"] = round(ret - bench, 6)
                if ev["status"] == "pending":
                    ev["status"] = "evaluated"
                # 固定窗口的 verdict（相对口径，副口径）
                if ev["excess"] is not None:
                    if c["action"] == "买入":
                        ev["verdict_tk"] = "guard_cost" if ev["excess"] > 0 else "guard_right"
                    else:
                        ev["verdict_tk"] = "guard_right" if ev["excess"] > 0 else "guard_cost"
            else:
                ev["status"] = "pending"
            evals[k] = ev
        rows.append({**c, "evals": evals})

    # ── 按 guard 聚合（绝对口径为主）──
    summary = {}
    for g in sorted({r["guard"] for r in rows}):
        for k in HORIZONS:
            sub = [r for r in rows if r["guard"] == g]
            ev_abs = [r["evals"][k]["abs_hold_ret"] for r in sub
                      if r["evals"][k].get("abs_hold_ret") is not None]
            rights_abs = sum(1 for r in sub if r["evals"][k]["verdict"] == "guard_right")
            n_abs = len(ev_abs)
            exc = [r["evals"][k]["excess"] for r in sub if r["evals"][k].get("excess") is not None]
            n_exc = len(exc)
            lo, hi = wilson_ci(rights_abs, n_abs) if n_abs else (None, None)
            summary.setdefault(g, {})[k] = {
                "n": n_abs,
                "median_abs_hold": round(statistics.median(ev_abs), 4) if ev_abs else None,
                "sum_abs_hold": round(sum(ev_abs), 4) if ev_abs else None,
                "guard_right_rate": round(rights_abs / n_abs, 3) if n_abs else None,
                "guard_right_rate_ci": [round(lo, 3), round(hi, 3)] if lo is not None else None,
                "n_symbols": len({r["symbol"] for r in sub if r["evals"][k].get("abs_hold_ret") is not None}),
                "n_excess_eval": n_exc,
                "median_excess": round(statistics.median(exc), 4) if exc else None,
                "sum_excess": round(sum(exc), 4) if exc else None,
                "action_mix": {
                    "买入被拦": sum(1 for r in sub if r["action"] == "买入"),
                    "卖出被拦": sum(1 for r in sub if r["action"] != "买入"),
                },
            }

    # ── 策略级分层（绝对口径 + 去重 + 逐票中位 + CI + 标的数门槛）──
    strat_summary = {}
    for s in sorted({r["strategy"] for r in rows if r["strategy"]}):
        for k in HORIZONS:
            sub = [r for r in rows if r["strategy"] == s and r["guard"] == "tier"
                   and r["action"] != "买入"]
            ev_abs = [(r, r["evals"][k]["abs_hold_ret"]) for r in sub
                      if r["evals"][k].get("abs_hold_ret") is not None]
            if len(ev_abs) < 3:
                continue
            xs = [x for _, x in ev_abs]
            rights = sum(1 for x in xs if x > 0)
            n = len(xs)
            lo, hi = wilson_ci(rights, n)
            syms = sorted({r["symbol"] for r, _ in ev_abs})
            # 逐票中位（per-symbol 混淆防线）
            per_sym = defaultdict(list)
            for r, x in ev_abs:
                per_sym[r["symbol"]].append(x)
            per_sym_stats = []
            for sym, vs in per_sym.items():
                a = sum(1 for x in vs if x > 0)
                slo, shi = wilson_ci(a, len(vs))
                per_sym_stats.append({
                    "symbol": sym,
                    "name": next((r["name"] for r, _ in ev_abs if r["symbol"] == sym), sym),
                    "n": len(vs),
                    "right_rate": round(a / len(vs), 3),
                    "median": round(statistics.median(vs), 4),
                    "sum": round(sum(vs), 4),
                    "ci": [round(slo, 3), round(shi, 3)] if slo is not None else None,
                })
            per_sym_stats.sort(key=lambda d: -d["n"])
            sym_medians = [d["median"] for d in per_sym_stats]
            rate = rights / n
            # 判定：需同时满足案数 + 标的数 + CI 不跨 50% 门槛线
            if n < MIN_SAMPLE_FOR_VERDICT or len(syms) < MIN_SYMBOLS_FOR_VERDICT:
                verdict = "watch"          # 样本/标的不足 → 观察期，不下策略级结论
            elif lo is not None and lo > 0.5:
                verdict = "effective"      # CI 下界 > 50% → 拦截有效
            elif hi is not None and hi < 0.5:
                verdict = "harmful"        # CI 上界 < 50% → 拦截有害
            else:
                verdict = "neutral"        # CI 跨 50% → 中性
            strat_summary.setdefault(s, {})[k] = {
                "n": n,
                "n_symbols": len(syms),
                "symbols": syms,
                "right_rate": round(rate, 3),
                "right_rate_ci": [round(lo, 3), round(hi, 3)] if lo is not None else None,
                "median_abs_hold": round(statistics.median(xs), 4),
                "sum_abs_hold": round(sum(xs), 4),
                "per_symbol_median_of_medians": round(statistics.median(sym_medians), 4) if sym_medians else None,
                "per_symbol": per_sym_stats,
                "verdict": verdict,
            }
    return rows, summary, strat_summary, {"raw": n_raw, "dedup": n_dedup}


def write_report(rows, summary, strat_summary=None, dedup_info=None):
    now = datetime.now()
    date_str = now.strftime("%Y-%m-%d")
    di = dedup_info or {}
    lines = [f"# ⚖️ 守卫有效性审计 ({date_str})", "",
             "_Learning→Guard 闭环的另一半：被拦操作的事后对错。_",
             "",
             "**口径 v2（2026-12-18 重写）**：",
             "- **绝对口径（主）**：卖出被拦 → 拦对 ⟺ 拦截后持有收益 > 0（信号日就卖 = 0% 基准）；"
             "买入被拦 → 拦对 ⟺ 拦截后股价收益 < 0（错过的涨幅 = 成本）。持有期 = 信号日 → 该票之后首笔 SELL 成交日，无成交则持有到最新可得行情。",
             f"- **相对口径（副）**：个股收益 − 关注池（{len(POOL_SYMBOLS) if POOL_SYMBOLS else '?'} 只，SSOT: fib_extension_scan.WATCHLIST）同窗口中位。",
             f"- **去重**：台账 {di.get('raw', 0)} 案 → 唯一 (date,symbol,strategy,guard) {di.get('dedup', 0)} 案。",
             f"- **判定门槛**：案数 ≥{MIN_SAMPLE_FOR_VERDICT} **且** 标的数 ≥{MIN_SYMBOLS_FOR_VERDICT} "
             f"**且** Wilson 95% CI 不跨 50%（否则仅观察期）。",
             ""]

    # 逐 guard 摘要
    lines += ["## 按 Guard × Horizon 汇总（绝对口径为主）", "",
              "| guard | horizon | 评估案 | 标的数 | 绝对中位 | 拦对率 | 95%CI | 相对中位 | 买/卖 | 结论 |",
              "|:---|:---|---:|---:|---:|---:|:---|---:|:---|:---|"]
    for g, hs in sorted(summary.items()):
        for k in sorted(hs):
            s = hs[k]
            am = f"{s['action_mix']['买入被拦']}买/{s['action_mix']['卖出被拦']}卖"
            n = s["n"]
            ci = s.get("guard_right_rate_ci")
            if n < MIN_SAMPLE_FOR_VERDICT or (s.get("n_symbols") or 0) < MIN_SYMBOLS_FOR_VERDICT:
                concl = "👁 观察期（样本/标的不足）"
            else:
                lo = ci[0] if ci else None
                hi = ci[1] if ci else None
                if lo is not None and lo > 0.5:
                    concl = "✅ 有效"
                elif hi is not None and hi < 0.5:
                    concl = "❌ 有害（系统性拦 winner）"
                else:
                    concl = "➖ 中性（CI 跨 50%）"
            ma = f"{s['median_abs_hold']:+.2%}" if s["median_abs_hold"] is not None else "—"
            me = f"{s['median_excess']:+.2%}" if s["median_excess"] is not None else "—"
            gr = f"{s['guard_right_rate']:.0%}" if s["guard_right_rate"] is not None else "—"
            cis = f"[{ci[0]:.0%}, {ci[1]:.0%}]" if ci else "—"
            lines.append(f"| {g} | T+{k} | {n} | {s.get('n_symbols', 0)} | {ma} | {gr} | {cis} | {me} | {am} | {concl} |")
    lines.append("")

    # 策略级分层（去重 + 逐票）
    if strat_summary:
        lines += ["## 策略级分层（tier 卖出被拦 · 去重 + 逐票 + Wilson CI）", ""]
        for s, hs in sorted(strat_summary.items()):
            lines.append(f"### {s}")
            lines.append("")
            lines.append("| horizon | 案数 | 标的数 | 拦对率 | 95%CI | 绝对中位 | 绝对求和 | 逐票中位的中位 | 判定 |")
            lines.append("|:---|---:|---:|---:|:---|---:|---:|---:|:---|")
            for k in sorted(hs):
                d = hs[k]
                ci = d.get("right_rate_ci")
                cis = f"[{ci[0]:.0%}, {ci[1]:.0%}]" if ci else "—"
                vd = {"effective": "✅ 拦截有效", "harmful": "❌ 拦截有害", "neutral": "➖ 中性", "watch": "👁 观察期"}.get(d.get("verdict"), "?")
                lines.append(
                    f"| T+{k} | {d['n']} | {d['n_symbols']} | {d['right_rate']:.0%} | {cis} | "
                    f"{d['median_abs_hold']:+.2%} | {d['sum_abs_hold']:+.3f} | "
                    f"{d.get('per_symbol_median_of_medians'):+.2%} | {vd} |"
                    if d.get("per_symbol_median_of_medians") is not None else
                    f"| T+{k} | {d['n']} | {d['n_symbols']} | {d['right_rate']:.0%} | {cis} | "
                    f"{d['median_abs_hold']:+.2%} | {d['sum_abs_hold']:+.3f} | — | {vd} |"
                )
            # 逐票明细
            any_k = min(hs)
            ps = hs[any_k].get("per_symbol") or []
            if ps:
                lines.append("")
                lines.append(f"_逐票明细（T+{any_k}）_")
                lines.append("")
                lines.append("| 标的 | 名称 | 案数 | 拦对率 | 绝对中位 | 绝对求和 |")
                lines.append("|:---|:---|---:|---:|---:|---:|")
                for d in ps:
                    lines.append(f"| {d['symbol']} | {d['name']} | {d['n']} | {d['right_rate']:.0%} | "
                                 f"{d['median']:+.2%} | {d['sum']:+.3f} |")
            lines.append("")

    # 逐案明细（最新 20 条）
    lines += ["## 逐案明细（最新在前 · 绝对口径）", ""]
    for r in reversed(rows[-20:]):
        parts = [f"- {r['date']} {r['name']}({r['symbol']}) **{r['action']}被拦** [{r['strategy']}] 守卫={r['guard']}"]
        for k in HORIZONS:
            e = r["evals"][k]
            if e.get("abs_hold_ret") is None:
                parts.append(f"T+{k}=待数据")
            else:
                emoji = "✅" if e["verdict"] == "guard_right" else "💸"
                exc = f" 相对 {e['excess']:+.2%}" if e.get("excess") is not None else ""
                parts.append(f"T+{k}: 持有 {e['abs_hold_ret']:+.2%}{exc} {emoji}{e['verdict']}")
        lines.append(" | ".join(parts))

    pending = sum(1 for r in rows for k in HORIZONS if r["evals"][k].get("abs_hold_ret") is None)
    if pending:
        lines += ["", f"> ⏳ {pending} 个 (案×horizon) 组合待后续行情补充，逐日自动变可评估。"]

    md_path = os.path.join(AUDIT_MD_DIR, f"guard_effectiveness_{date_str}.md")
    os.makedirs(AUDIT_MD_DIR, exist_ok=True)
    backup_atomic_write_text(md_path, "\n".join(lines) + "\n")

    out_json = os.path.join(OUT_JSON_DIR, f"guard_effectiveness_{date_str}.json")
    os.makedirs(OUT_JSON_DIR, exist_ok=True)
    backup_atomic_write(
        out_json,
        {"date": date_str, "cases": len(rows), "cases_raw": di.get("raw"),
         "cases_dedup": di.get("dedup"), "summary": summary,
         "strat_summary": strat_summary or {}, "rows": rows},
        ensure_ascii=True, indent=1,
    )
    print(f"⚖️ 守卫审计完成(v2): {di.get('raw', 0)} 案 → 去重 {len(rows)} 案 | 报告: {md_path}")
    print(f"   结构化: {out_json}")
    return 0


def main():
    rows, summary, strat_summary, dedup_info = audit()
    return write_report(rows, summary, strat_summary, dedup_info)


if __name__ == "__main__":
    sys.exit(main())
