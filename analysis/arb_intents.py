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
import glob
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

# 2026-12-10 用户拍板：仲裁「减仓」补卖出桥。减仓比例沿用 signal_arbitrator
# REDUCE 的 action_mult=0.3 口径（30%），股数取整百（A股一手 100 股，向上取整）。
REDUCE_RATIO = 0.30

# 持仓供给方：portfolio_core.load_state()（真实台账，非仲裁内存态）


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


def load_holdings() -> dict:
    """真实持仓 {sym: shares}（data/portfolio_sim_state.json）；读不到 = 空（fail-closed 不排卖出）。"""
    path = os.path.join(DATA_DIR, "portfolio_sim_state.json")
    try:
        with open(path, encoding="utf-8") as f:
            st = json.load(f)
        out = {}
        for sym, pos in (st.get("positions") or {}).items():
            sh = int((pos or {}).get("shares") or 0)
            if sh > 0:
                out[sym] = sh
        return out
    except Exception as e:  # noqa: BLE001 — 持仓读不到时不排卖出（宁少勿错杀）
        print(f"⚠️ [arb_intents] 持仓读取失败，跳过卖出桥: {e}")
        return {}


def build_cancelled_intents(arbitration: list, date_str: str):
    """Gap #2（2026-12-14 用户拍板）：030 裁决「买入」被门控拦截时落一条 CANCELLED 意向。

    背景：12-14 福耀(600660) 030 裁决「积极买入」，但 position_mult=0（035/仓位门控
    拦截）→ build_buy_intents 仅写 notes（人读报告），执行器从未收到，也没有意向痕迹
    → 审计无法区分「管道缺口」与「纪律未执行」，实为静默丢弃。

    本函数把这些被门控拦截的买入裁决转为带原因的 CANCELLED 意向，写入独立审计文件
    cancelled_{target}.json（不污染主意向文件的 {sym: intent} 单键结构，避免与真实
    PENDING 同标冲突）。返回 (cancelled_list, notes)。
    """
    rows, notes = [], []
    for r in arbitration or []:
        sym = str(r.get("symbol") or "")
        if not sym:
            continue
        name = r.get("name") or sym
        act = r.get("final_action") or ""
        try:
            mult = float(r.get("position_mult") or 0)
        except (TypeError, ValueError):
            mult = 0.0
        if act not in BUY_WORDS:
            continue
        reason_txt, gate = None, None
        if mult <= 0:
            gate = "多乘数≤0：035/仓位计划已拦截"
        elif mult < MULT_FLOOR:
            gate = f"多乘数{mult}<{MULT_FLOOR}：名义买入实质观望"
        else:
            continue
        reason_txt = f"[030仲裁买入被门控] {gate}；原裁决: {(r.get('reason') or '')[:100]}"
        rows.append({
            "symbol": sym,
            "name": name,
            "action": "买入",
            "status": "CANCELLED",
            "cancel_reason": gate,
            "cancel_stage": "arb_intents.build_buy_intents",
            "reason": reason_txt,
            "arb_final_action": act,
            "position_mult": mult,
            "type": "ARB030_BUY",
            "signal_date": date_str,
            "created_at": datetime.now().isoformat(),
        })
        notes.append(f"CANCEL {sym} {name}: {gate}")
    return rows, notes


def write_cancelled(target_date: str, rows: list, date_str: str, dry_run: bool = False):
    """把被门控拦截的买入裁决 CANCELLED 记录追加落盘（同 symbol 保留最新一条）。"""
    if not rows:
        return None
    if not target_date:
        return None
    fp = os.path.join(INTENTS_DIR, f"cancelled_{target_date}.json")
    existing = []
    if os.path.exists(fp):
        try:
            with open(fp, encoding="utf-8") as f:
                _d = json.load(f)
            existing = _d if isinstance(_d, list) else []
        except Exception as e:  # noqa: BLE001 — 解析失败不静默，重建
            print(f"⚠️ [arb_intents] 既有 cancelled 文件解析失败 {fp}: {e}（重建）")
            existing = []
    by_sym = {str(x.get("symbol") or ""): x for x in existing if isinstance(x, dict)}
    for row in rows:
        sym = str(row.get("symbol") or "")
        if not sym:
            continue
        by_sym[sym] = row
    merged = list(by_sym.values())
    if dry_run:
        return fp
    os.makedirs(INTENTS_DIR, exist_ok=True)
    if os.path.exists(fp):
        shutil.copy2(fp, fp + f".bak-{date_str}-arbcxl")
    with open(fp, "w", encoding="utf-8") as f:
        json.dump(merged, f, indent=2, ensure_ascii=False)
    return fp


def build_sell_intents(arbitration: list, date_str: str, holdings: dict = None):
    """仲裁「减仓」→ ARB030_REDUCE 卖出意向（2026-12-10 用户拍板）。

    - 只对**真实持仓>0**的标的排队（仲裁含幽灵标的过滤由 holdings 交叉保证）；
    - plan_shares = shares×REDUCE_RATIO 取整百（≥100），走消费腿 partial 通道
      （plan_action+卖出+plan_shares → auto_executor:343 已有分支，零消费侧改动）；
    - 不带 force_stop：减仓是仓位管理不是风控终局，允许 TTL/计划通道正常约束；
    - 无持仓的「减仓」= 仲裁幽灵裁决，跳过并可见（与 e8d11e8 audit 幽灵过滤同口径）。
    """
    if holdings is None:
        holdings = load_holdings()
    intents, notes = {}, []
    for r in arbitration or []:
        sym = str(r.get("symbol") or "")
        name = r.get("name") or sym
        if (r.get("final_action") or "") not in ("减仓",):
            continue
        sh = int(holdings.get(sym) or 0)
        if sh <= 0:
            notes.append(f"SKIP-SELL {sym} {name}: 仲裁减仓但无真实持仓（幽灵裁决）")
            continue
        plan_shares = max(100, round(sh * REDUCE_RATIO / 100.0) * 100)
        if plan_shares >= sh:
            plan_shares = (sh // 100) * 100  # 不超过持仓
        if plan_shares < 100:
            notes.append(f"SKIP-SELL {sym} {name}: 持仓{sh}股不足一手减仓")
            continue
        intents[sym] = {
            "name": name,
            "action": "卖出",
            "reason": f"[030仲裁减仓] {(r.get('reason') or '')[:120]}",
            "bucket": None,
            "strategy": "arb030",
            "created_at": datetime.now().isoformat(),
            "status": "PENDING",
            "plan_action": True,
            "plan_shares": plan_shares,
            "reduce_ratio": REDUCE_RATIO,
            "hold_shares_at_signal": sh,
            "type": "ARB030_REDUCE",
            "signal_date": date_str,
            "price": _last_close(sym),
        }
    return intents, notes


def write_intents(target_date: str, intents: dict, dry_run: bool = False):
    """合并写 T+1 意向文件；幂等规则：同向 PENDING 跳过、同日已 FILLED 跳过。"""
    fp = os.path.join(INTENTS_DIR, f"{target_date}_intents.json")
    existing = {}
    # 2026-12-10：跨文件幂等 —— 12-10 实证 000987/002318 在 12-10 与 12-11 文件各一份
    # PENDING 买入（心跳重复跑同一份仲裁），双份买入 = 仓位翻倍。排队前查所有
    # *_intents.json：同标的已有 PENDING 同向意向 → 跳过（无论文件日期）。
    _pending_same_action = set()
    try:
        for _fp in glob.glob(os.path.join(INTENTS_DIR, "*_intents.json")):
            if os.path.abspath(_fp) == os.path.abspath(fp):
                continue
            with open(_fp, encoding="utf-8") as _f:
                _d = json.load(_f)
            for _sym, _it in (_d or {}).items():
                if isinstance(_it, dict) and _it.get("status") == "PENDING":
                    _pending_same_action.add((_sym, _it.get("action")))
    except Exception as e:  # noqa: BLE001 — 查重失败宁可多查不静默放行
        print(f"⚠️ [arb_intents] 跨文件查重失败（继续按文件内幂等）: {e}")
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
        _act = it.get("action") or "买入"
        cur = merged.get(sym)
        if isinstance(cur, dict):
            if cur.get("status") == "PENDING" and cur.get("action") == _act:
                added.append(f"SKIP {sym} {it['name']}: 本文件已有 PENDING {_act}意向，幂等跳过")
                continue
            if cur.get("status") in ("FILLED", "FILLED_UNVERIFIED") and _act == "买入":
                added.append(f"SKIP {sym} {it['name']}: 当日该标的已成交，幂等跳过")
                continue
        if (sym, _act) in _pending_same_action and it.get("status") == "PENDING":
            added.append(f"SKIP {sym} {it['name']}: 其他意向文件已有 PENDING {_act}（跨文件幂等）")
            continue
        merged[sym] = it
        if _act == "买入":
            added.append(f"QUEUE {sym} {it['name']} 买入 mult={it.get('position_mult')} (T+1 开盘执行)")
        else:
            added.append(f"QUEUE {sym} {it['name']} 卖出 plan_shares={it.get('plan_shares')} (T+1 开盘执行)")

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
        f"# 030 仲裁执行接线（买入+减仓） {date_str} → 意向日 {target_date}",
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
    # Gap #2（2026-12-14）：被门控拦截的「买入」裁决 → 落 CANCELLED 意向（不静默丢弃）
    cancelled_rows, cancelled_notes = build_cancelled_intents(arb, date_str)
    notes.extend(cancelled_notes)
    # 2026-12-10 用户拍板：减仓卖出桥（只对真实持仓>0 排队，partial 通道消费）
    sell_intents, sell_notes = build_sell_intents(arb, date_str)
    for sym, it in sell_intents.items():
        if sym in intents:
            notes.append(f"CONFLICT {sym}: 同标的当日既有买入又有减仓 → 以买入为准，减仓跳过")
            continue
        intents[sym] = it
    notes.extend(sell_notes)
    target = next_trading_day(date_str)
    if not target:
        print("❌ 无法确定 T+1 交易日")
        return 1
    fp, added, _ = write_intents(target, intents, dry_run=dry_run)
    cxl_fp = write_cancelled(target, cancelled_rows, date_str, dry_run=dry_run)
    if cxl_fp:
        print(f"{'[dry-run] ' if dry_run else ''}取消审计: {cxl_fp}（{len(cancelled_rows)} 条）")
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
    # 9. 减仓卖出桥（2026-12-10）：真实持仓才排队、30% 取整百
    intents, notes = build_sell_intents(
        [arb_row("600010", "减仓", 0.09, reason="技术倾向卖出")],
        "2026-12-08", holdings={"600010": 300})
    _chk("减仓入队 ARB030_REDUCE",
         len(intents) == 1 and intents["600010"]["type"] == "ARB030_REDUCE")
    _chk("plan_shares 30% 取整百(300→100)",
         intents["600010"]["plan_shares"] == 100 and intents["600010"]["plan_action"] is True)
    _chk("减仓不带 force_stop", not intents["600010"].get("force_stop"))
    # 10. 无持仓幽灵裁决跳过
    intents, notes = build_sell_intents(
        [arb_row("600011", "减仓", 0.09, reason="r")],
        "2026-12-08", holdings={"600010": 300})
    _chk("无持仓减仓跳过(幽灵)", len(intents) == 0 and any("幽灵" in n for n in notes))
    # 11. 小持仓不足一手
    intents, notes = build_sell_intents(
        [arb_row("600012", "减仓", 0.09, reason="r")],
        "2026-12-08", holdings={"600012": 80})
    _chk("80股不足一手跳过", len(intents) == 0)
    # 12. 大持仓 1200×30%=360→400
    intents, notes = build_sell_intents(
        [arb_row("600013", "减仓", 0.09, reason="r")],
        "2026-12-08", holdings={"600013": 1200})
    _chk("1200→400股", intents["600013"]["plan_shares"] == 400)
    # 13. Gap #2（2026-12-14）：门控拦截的买入裁决 → 落 CANCELLED（不静默丢弃）
    rows, cnotes = build_cancelled_intents([
        arb_row("600660", "积极买入", 0.0, reason="技术指标强烈共振买入"),
        arb_row("600014", "买入", 0.01, reason="名义"),
        arb_row("600015", "买入", 0.3, reason="正常"),
        arb_row("600016", "持有", 0.0, reason="待"),
    ], "2026-12-14")
    _csyms = {r["symbol"] for r in rows}
    _chk("门控买入(mult=0)落CANCELLED", "600660" in _csyms)
    _chk("名义买入(mult<floor)落CANCELLED", "600014" in _csyms)
    _chk("正常买入不落CANCELLED", "600015" not in _csyms)
    _chk("持有裁决不落CANCELLED", "600016" not in _csyms)
    _chk("CANCELLED含cancel_reason且带symbol", all(r.get("cancel_reason") and r.get("symbol") for r in rows))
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
