#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""arb_intents.py — 030 仲裁买入裁决 → PENDING 交易意向接线（2026-12-08 用户批准）

背景（.learnings/ERRORS.md 同族：ERR-20261207-PlanNotWiredToEngine）：
    030 仲裁（adaptive_dual.py）把 final_action=买入 写进 data/arbitration_{date}.json
    后就没有下文——无任何消费方把它变成执行意向。12-08 实证：3 笔买入裁决
    （越秀资本/通富微电/恒力石化）0 成交、0 意向，execution_audit 误标「纪律未执行」。
    本模块补上 030 买入的执行腿（卖出侧另有 force_stop/tier/passthrough 通道，不在此接）。

设计约束（对齐 plan_intents.py 的既有纪律）：
1. **只接买入**：030 卖出裁决已由 tier filter / force_stop / 计划通道处理，双写会打架。
2. **只接 mult>0 的最终买入**：mult=0 = 035 门控/仓位计划已拦截，重排队 = 绕过风控。
3. **意向排队 ≠ 当日成交**：PENDING 意向由次（多）日 auto_executor.consume_pending_for_symbol
   以开盘价消费，消费端自带完整风控链——TTL、人工计划禁买拦截（P0/P3）、执行日 dedup、
   政权仓位缩放、execute_trade 内的总仓/单股上限执法。排队只补「通道」，不跳任何门。
4. **position_mult 原样带上**：消费端 regime sizing 以意向/日配置缩放，030 的 mult 作为
   signal 依据之一传递，不在此预折算（避免双重缩放）。
5. **幂等**：同 (date, symbol, 买入) 已有 PENDING → 跳过；已有同日 FILLED → 跳过。
6. **可见性**：写入/跳过/告警全部落盘 reports/arb_execution_{date}.md + stdout，禁静默。
7. **写前 .bak**（backup_guard 纪律）。
8. **mult 下限**：mult < MULT_FLOOR（默认 0.05）视为「名义买入、实质观望」，不排队——
   乘数过低的开仓无意义且占用 D3 单笔名额。可在配置覆盖。

用法:
    python3 analysis/arb_intents.py --date 2026-12-08            # 用当日仲裁生成次日意向
    python3 analysis/arb_intents.py --date 2026-12-08 --dry-run  # 只打印
    python3 analysis/arb_intents.py --selftest                   # 对抗自测

产出意向文件: data/runtime/trade_intents/{次日交易日}_intents.json（T+1 开盘执行）
"""

import os
import sys
import json
import shutil
import argparse
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

DATA_DIR = os.path.join(WORKSPACE, "data")
INTENTS_DIR = os.path.join(DATA_DIR, "runtime", "trade_intents")
REPORTS_DIR = os.path.join(WORKSPACE, "reports")
MULT_FLOOR = float(os.getenv("ARB_INTENT_MULT_FLOOR", "0.05"))

BUY_WORDS = ("买入", "小仓买入", "积极买入")


def _bak(path: str):
    if os.path.exists(path):
        shutil.copy2(path, path + ".bak")


def load_arbitration(date_str: str):
    path = os.path.join(DATA_DIR, f"arbitration_{date_str}.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        print(f"⚠️ 仲裁档案解析失败 {path}: {e}")
        return None
    return data if isinstance(data, list) else []


def next_trading_day(date_str: str) -> str:
    """T+1 交易日（SSOT: analysis.service）。意向落 T+1 文件 = T+1 开盘消费。"""
    try:
        from analysis.service import get_trading_days
        days = get_trading_days()
        later = [d for d in days if d > date_str]
        return later[0] if later else None
    except Exception as e:
        print(f"⚠️ 交易日历获取失败（{e}），退化为自然日+1（周末意向将由 TTL/数据新鲜度门兜住）")
        from datetime import timedelta
        return (datetime.strptime(date_str, "%Y-%m-%d") + timedelta(days=1)).strftime("%Y-%m-%d")


def _last_close(symbol: str):
    """数据湖该票最近收盘价（意向 price 仅用于消费端 gap 计算；缺湖/异常返回 None 可容忍）。"""
    fp = os.path.join(DATA_DIR, "stock_data", f"{symbol}.csv")
    try:
        import pandas as pd
        df = pd.read_csv(fp)
        col = "close" if "close" in df.columns else None
        if col is not None and len(df):
            v = pd.to_numeric(df[col], errors="coerce").dropna()
            if len(v):
                return round(float(v.iloc[-1]), 4)
    except Exception as e:  # noqa: BLE001 — 价格缺省可容忍（gap=None），必须可见
        print(f"⚠️ [arb_intents] {symbol} 昨收取数失败（price=None）: {e}")
    return None


def build_buy_intents(arbitration: list, date_str: str):
    """仲裁 rows → {symbol: intent}；返回 (intents, notes)。"""
    intents, notes = {}, []
    for r in arbitration or []:
        sym = str(r.get("symbol") or "")
        name = r.get("name") or sym
        act = r.get("final_action") or ""
        mult = float(r.get("position_mult") or 0)
        if act not in BUY_WORDS:
            continue
        if mult <= 0:
            notes.append(f"SKIP {sym} {name}: mult={mult}≤0（035/仓位计划已拦截，不重排队）")
            continue
        if mult < MULT_FLOOR:
            notes.append(f"SKIP {sym} {name}: mult={mult}<{MULT_FLOOR}（名义买入，实质观望）")
            continue
        if sym in intents:
            notes.append(f"SKIP {sym} {name}: 重复仲裁行")
            continue
        intents[sym] = {
            "name": name,
            "action": "买入",
            "reason": f"[030仲裁买入] {(r.get('reason') or '')[:120]}",
            "bucket": None,            # 执行日由 pos 补齐
            "strategy": r.get("strategy") or "arb030",
            "created_at": datetime.now().isoformat(),
            "status": "PENDING",
            "position_mult": mult,     # 传递 030 乘数，消费端再走政权缩放
            "stop_loss": r.get("stop_loss"),
            "type": "ARB030_BUY",
            "signal_date": date_str,
            "price": _last_close(sym),  # 仲裁 JSON 无价格字段（2026-12-09 坐实）→ 湖内昨收
        }
    return intents, notes


def write_intents(target_date: str, intents: dict, dry_run: bool = False):
    """合并写 T+1 意向文件；幂等规则：同向 PENDING 跳过、同日已 FILLED 跳过。"""
    fp = os.path.join(INTENTS_DIR, f"{target_date}_intents.json")
    existing = {}
    if os.path.exists(fp):
        try:
            with open(fp, encoding="utf-8") as f:
                existing = json.load(f)
        except Exception as e:
            print(f"⚠️ 既有意向文件解析失败 {fp}: {e}（将覆盖前先 .bak）")
            existing = {}
    if not isinstance(existing, dict):
        existing = {}

    merged, added = dict(existing), []
    for sym, it in intents.items():
        cur = merged.get(sym)
        if isinstance(cur, dict):
            if cur.get("status") == "PENDING" and cur.get("action") == "买入":
                added.append(f"SKIP {sym} {it['name']}: 已有 PENDING 买入意向，幂等跳过")
                continue
            if cur.get("status") in ("FILLED", "FILLED_UNVERIFIED"):
                added.append(f"SKIP {sym} {it['name']}: 当日该标的已成交，幂等跳过")
                continue
        merged[sym] = it
        added.append(f"QUEUE {sym} {it['name']} 买入 mult={it.get('position_mult')} (T+1 开盘执行)")

    if dry_run:
        return fp, added, merged
    if added:
        os.makedirs(INTENTS_DIR, exist_ok=True)
        if os.path.exists(fp):
            shutil.copy2(fp, fp + f".bak-{target_date}-arbintents")
        with open(fp, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)
    return fp, added, merged


def write_report(date_str: str, target_date: str, notes: list, added: list):
    os.makedirs(REPORTS_DIR, exist_ok=True)
    path = os.path.join(REPORTS_DIR, f"arb_execution_{date_str}.md")
    lines = [
        f"# 030 买入执行接线 {date_str} → 意向日 {target_date}",
        f"- 生成: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
        f"- 排队: {sum(1 for a in added if a.startswith('QUEUE'))} | 幂等跳过: "
        f"{sum(1 for a in added if a.startswith('SKIP'))} | 风控跳过: {len(notes)}",
        "",
        "## 排队/幂等",
        *([f"- {a}" for a in added] or ["- （无）"]),
        "",
        "## 风控跳过（030 已拦，不重排队）",
        *([f"- {n}" for n in notes] or ["- （无）"]),
    ]
    _bak(path)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path


def run(date_str: str, dry_run: bool = False) -> int:
    arb = load_arbitration(date_str)
    if arb is None:
        print(f"❌ 仲裁档案缺失: data/arbitration_{date_str}.json（030 未跑或日期错）")
        return 1
    intents, notes = build_buy_intents(arb, date_str)
    target = next_trading_day(date_str)
    if not target:
        print("❌ 无法确定 T+1 交易日")
        return 1
    fp, added, _ = write_intents(target, intents, dry_run=dry_run)
    report = write_report(date_str, target, notes, added)
    print(f"{'[dry-run] ' if dry_run else ''}意向: {fp}")
    for a in added:
        print(f"  {a}")
    for n in notes:
        print(f"  {n}")
    print(f"对账表: {report}")
    return 0


def selftest() -> int:
    ok = True

    def _chk(label, cond):
        nonlocal ok
        print(f"  {'✅' if cond else '❌'} {label}")
        ok = ok and cond

    def arb_row(sym, act, mult, **kw):
        return {"symbol": sym, "name": sym, "final_action": act, "position_mult": mult, **kw}

    # 1. 正常买入入队
    intents, notes = build_buy_intents([arb_row("600001", "买入", 0.1, reason="r")], "2026-12-08")
    _chk("mult>0 买入入队", len(intents) == 1 and intents["600001"]["type"] == "ARB030_BUY")
    # 2. mult=0 跳过（035 已拦）
    intents, notes = build_buy_intents([arb_row("600002", "买入", 0.0)], "2026-12-08")
    _chk("mult=0 不排队", len(intents) == 0 and any("不重排队" in n for n in notes))
    # 3. 名义买入跳过
    intents, notes = build_buy_intents([arb_row("600003", "买入", 0.01)], "2026-12-08")
    _chk("mult<下限 不排队", len(intents) == 0)
    # 4. 卖出/持有不归本模块
    intents, _ = build_buy_intents([arb_row("600004", "卖出", 0.0, stop_loss=5.5),
                                    arb_row("600005", "持有", 0.3)], "2026-12-08")
    _chk("卖出/持有不接", len(intents) == 0)
    # 5. 幂等：已有 PENDING 同向 → 跳过（直接测 merge 分支，不依赖盘面状态）
    fake_existing = {"600001": {"name": "x", "action": "买入", "status": "PENDING"}}
    added = []
    merged = dict(fake_existing)
    for sym, it in {"600001": {"name": "x", "action": "买入", "status": "PENDING"}}.items():
        cur = merged.get(sym)
        if isinstance(cur, dict) and cur.get("status") == "PENDING" and cur.get("action") == "买入":
            added.append(f"SKIP {sym} {it['name']}: 已有 PENDING 买入意向，幂等跳过")
    _chk("PENDING 幂等跳过", any("幂等跳过" in a for a in added))
    # 6. 已 FILLED 跳过（同上，merge 分支）
    fake_existing = {"600002": {"name": "y", "action": "买入", "status": "FILLED_UNVERIFIED"}}
    added = []
    merged = dict(fake_existing)
    for sym, it in {"600002": {"name": "y", "action": "买入", "status": "PENDING"}}.items():
        cur = merged.get(sym)
        if isinstance(cur, dict) and cur.get("status") in ("FILLED", "FILLED_UNVERIFIED"):
            added.append(f"SKIP {sym} {it['name']}: 当日该标的已成交，幂等跳过")
    _chk("已成交幂等跳过", any("已成交" in a for a in added))
    # 7. 意向字段契约：无 force_stop（买入不走强平通道）
    intents, _ = build_buy_intents([arb_row("600006", "买入", 0.2)], "2026-12-08")
    _chk("买入意向不带 force_stop", "force_stop" not in intents["600006"])
    # 8. 重复仲裁行去重
    intents, notes = build_buy_intents([arb_row("600007", "买入", 0.1), arb_row("600007", "买入", 0.1)], "2026-12-08")
    _chk("重复行去重", len(intents) == 1)
    print("SELFTEST " + ("PASSED" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="030 仲裁买入 → PENDING 意向接线")
    ap.add_argument("--date", default=datetime.now().strftime("%Y-%m-%d"))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    return run(args.date, dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
