#!/usr/bin/env python3
"""tier_policy_tracker.py — tier1 策略级卖出政策（data/tier1_sell_policy.json）效果追踪

背景（2026-12-07）：tier 卖出拦截逐案审计发现策略级分化 → kdj_cci=advise / 其余 block。
本脚本回答三个问题：
  1. advise 观察轨积累到几案了（预注册触发条件：≥8 案才评估）
  2. advise 放行的卖出是否真的被执行成 SELL（executed），实现收益 vs 被拦持有的反事实
  3. 是否有 advise 案在半途（AUTO_EXECUTOR=1 下 queued/未成交），用于识别「观察轨空转」

数据源（均为只读）：
  audit/trades_audit.jsonl                      决策链审计（guards.tier=ADVISE(...)、status）
  data/signal_archive/<date>_signals.json       原生信号强度（price/atr_stop）
  data/portfolio_sim_trades.json                成交台账（strategy/reason/pnl_pct）
  data/tier1_sell_policy.json                   当前政策表

用法：
  python3 scripts/tier_policy_tracker.py            # 打印人读报告
  python3 scripts/tier_policy_tracker.py --json     # 机器读（cron/审计链消费）

退出码：0 正常（含 0 案）；1 输入缺失/解析失败。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter, OrderedDict

WS = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
AUDIT = os.path.join(WS, "audit", "trades_audit.jsonl")
TRADES = os.path.join(WS, "data", "portfolio_sim_trades.json")
SIGNALS_DIR = os.path.join(WS, "data", "signal_archive")
POLICY = os.path.join(WS, "data", "tier1_sell_policy.json")

# [2026-12-07 预注册] 迭代触发器——先定门槛再收数据，防事后挪
ADVISE_MIN_CASES = 8          # advise 案 ≥8 才评估回滚/维持
ROLLBACK_IF_T3_MEDIAN_BELOW = 0.0  # advise 卖出 T+3 超额中位 <0 → 回滚 block


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except Exception as e:
        print(f"⚠️ 读取失败 {path}: {e}", file=sys.stderr)
        return default


def load_audit():
    entries = []
    if not os.path.exists(AUDIT):
        return entries
    with open(AUDIT, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def load_signals(date_str):
    return load_json(os.path.join(SIGNALS_DIR, f"{date_str}_signals.json"), {}) or {}


def load_trades():
    raw = load_json(TRADES, []) or []
    if isinstance(raw, list):
        return raw
    out = []
    for v in raw.values():
        out.extend(v if isinstance(v, list) else [v])
    return out


def signal_strength(sig):
    if not sig:
        return {}
    rs = sig.get("raw_signal", sig) or {}
    out = {"reason": rs.get("reason"), "price": rs.get("price"), "atr_stop": rs.get("atr_stop")}
    try:
        if out["price"] and out["atr_stop"]:
            out["stop_buffer_pct"] = round((float(out["price"]) / float(out["atr_stop"]) - 1) * 100, 2)
    except (TypeError, ValueError):
        pass
    return {k: v for k, v in out.items() if v is not None}


def advise_cases(entries):
    """guards.tier=ADVISE(...) 的卖出决策（放行路径），按日期聚合。"""
    cases = []
    for e in entries:
        tier = ((e.get("guards") or {}).get("tier") or "")
        if not (isinstance(tier, str) and tier.startswith("ADVISE")):
            continue
        if e.get("raw_action") != "卖出":
            continue
        cases.append({
            "date": (e.get("timestamp") or "")[:10],
            "symbol": e.get("symbol"),
            "name": e.get("name"),
            "strategy": e.get("strategy"),
            "status": e.get("status"),
            "final_action": e.get("final_action"),
            "tier_guard": tier,
            "position_tier": e.get("position_tier"),
        })
    return cases


def match_sell_trade(cases, trades):
    """advise 案 → 成交台账 SELL（同 symbol 且 trade.date >= 案发日），取最近一笔。"""
    sells_by_sym = {}
    for t in trades:
        if t.get("action") != "SELL":
            continue
        sells_by_sym.setdefault(t.get("symbol"), []).append(t)
    out = []
    for c in cases:
        row = dict(c)
        cand = [t for t in sells_by_sym.get(c["symbol"], []) if str(t.get("date", "")) >= c["date"]]
        cand.sort(key=lambda t: str(t.get("date")))
        t = cand[0] if cand else None
        row["executed"] = bool(t)
        if t:
            row["trade_date"] = t.get("date")
            row["trade_pnl_pct"] = t.get("pnl_pct")
            row["trade_reason"] = (t.get("reason") or "")[:80]
        out.append(row)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(AUDIT):
        print(f"❌ 审计日志缺失: {AUDIT}")
        return 1

    policy = load_json(POLICY, {}) or {}
    entries = load_audit()
    cases = advise_cases(entries)
    trades = load_trades()
    enriched = match_sell_trade(cases, trades)

    # 信号强度（按日期懒加载）
    sig_cache = {}
    for r in enriched:
        if r["date"] not in sig_cache:
            sig_cache[r["date"]] = load_signals(r["date"])
        r["signal"] = signal_strength(sig_cache[r["date"]].get(r["symbol"]))

    by_strategy = Counter(r["strategy"] for r in enriched)
    by_status = Counter(r["status"] for r in enriched)
    executed = [r for r in enriched if r["executed"]]
    pnl = [r["trade_pnl_pct"] for r in executed if isinstance(r["trade_pnl_pct"], (int, float))]

    n = len(enriched)
    trigger_met = n >= ADVISE_MIN_CASES
    verdict = "waiting"  # 样本不足
    if trigger_met:
        if pnl:
            s = sorted(pnl)
            med = s[len(s) // 2] if len(s) % 2 else (s[len(s) // 2 - 1] + s[len(s) // 2]) / 2
            verdict = "rollback_block" if med < ROLLBACK_IF_T3_MEDIAN_BELOW else "keep_advise"
        else:
            verdict = "stalled_no_execution"

    report = OrderedDict([
        ("generated_at", __import__("datetime").datetime.now().isoformat(timespec="seconds")),
        ("policy", {k: v for k, v in policy.items() if not k.startswith("_")}),
        ("advise_cases_n", n),
        ("by_strategy", dict(by_strategy)),
        ("by_status", dict(by_status)),
        ("executed_n", len(executed)),
        ("executed_pnl_pct_median", (sorted(pnl)[len(pnl) // 2] if pnl else None)),
        ("trigger", {"min_cases": ADVISE_MIN_CASES, "met": trigger_met, "verdict": verdict}),
        ("cases", enriched),
    ])

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return 0

    print("═" * 52)
    print("tier1 策略级卖出政策 · 效果追踪")
    print("═" * 52)
    print(f"政策表: {report['policy']}")
    print(f"advise 案: {n}（触发门槛 {ADVISE_MIN_CASES} → {'已到' if trigger_met else '未到'}）")
    print(f"  按策略: {dict(by_strategy) or '—'}")
    print(f"  按状态: {dict(by_status) or '—'}")
    print(f"  已执行成 SELL: {len(executed)} / {n}")
    if pnl:
        print(f"  实现 pnl%: {[round(p, 2) if isinstance(p, float) else p for p in pnl]}")
    print(f"结论: {verdict}")
    if enriched:
        print("-" * 52)
        for r in enriched:
            ex = f"→ {r['trade_date']} pnl={r['trade_pnl_pct']}" if r["executed"] else "→ 未成交"
            print(f"{r['date']} {r['symbol']} {r['name']} {r['strategy']} {r['status']} {ex}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
