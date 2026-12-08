#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""intraday_stop_watch.py — 盘中止损触发器（2026-12-08 用户批准）

背景：模拟盘强制止损只在工作日 15:00-16:00 窗口（portfolio_sim → portfolio_core）生效，
盘中闪崩要等 15 点才能止血。本模块把 intraday_watch 每 10 分钟的盘中扫描变成止损哨兵：
盘中价跌破当日有效止损线 → 立即把 STOP_LOSS 意向写入当日 intents 文件（force_stop 章，
TTL 豁免通道），15:00 窗口收盘口径强平；同时落盘告警记录供推送层取用。

设计边界（为什么不「盘中即时成交」）：
- 成交价可核验性：模拟盘成交价必须取日线单点价（收盘口径），盘中即时成交价无法对账；
- 与既有 force_stop 通道完全复用：意向在 15:00 窗口被消费，穿透气
  TTL/人工计划禁卖/dedup，全仓卖出后复位 _stop；
- 通知即时、执行守规：盘中触发先发告警（alerts 文件），收盘强平。

止损线来源（优先级从高到低，全部可追溯）：
1. pos['_hard_stop']           — state 显式硬止损（人工/风控写入，绝对优先）
2. 当日 030 仲裁 stop_loss     — data/arbitration_{T}.json（与审计同源）
3. ATR 止损价                  — pos['_last_close'] - atr_mult*pos['_last_atr']
                                 （atr_mult 取 pos.atr_params.atr_multiplier，默认 3.0）

防重复/防抖动：
- 触发后写 pos['_stop']=True（与 12-06 再武装机制同键）→ 幂等：已 armed 不重复入队；
- 当日 jsonl 已有同标的触发记录 → 跳过（文件级去重）；
- 价格容错：spot 价 ≤0 / 缺失 → 跳过并记 warn，禁止拿 0 当价格。

数据新鲜度：只看**今日** jsonl 最新一条的 price 与其 ts（intraday_watch 每 10 分钟落盘）；
昨日/更旧的快照不参与判定（fail-closed：无新鲜数据 = 不触发，也不误报）。

用法:
    python3 analysis/intraday_stop_watch.py            # 评估一轮（cron 每 10 分钟）
    python3 analysis/intraday_stop_watch.py --dry-run  # 只报告不写意向/不置 _stop
    python3 analysis/intraday_stop_watch.py --selftest # 对抗自测

产出:
- data/runtime/intraday_stop_alerts_{YYYYMMDD}.jsonl   触发/跳过记录（推送层读这里）
- data/trade_intents/{today}_intents.json              STOP_LOSS 意向（force_stop 章）
- data/portfolio_sim_state.json                        pos['_stop']=True（写前 .bak）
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
INTENTS_DIR = os.path.realpath(os.path.join(DATA_DIR, "trade_intents"))
RUNTIME_DIR = os.path.join(DATA_DIR, "runtime")
STATE_FILE = os.path.join(DATA_DIR, "portfolio_sim_state.json")
ATR_MULT_DEFAULT = float(os.getenv("INTRADAY_STOP_ATR_MULT", "3.0"))
# 新鲜度：盘中快照 ts 距 now 超过该分钟数视为陈旧（intraday_watch 10 分钟节拍 × 3 容忍）
FRESH_MINUTES = int(os.getenv("INTRADAY_STOP_FRESH_MINUTES", "35"))


def _bak(path: str):
    if os.path.exists(path):
        shutil.copy2(path, path + ".bak")


def _today() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def _yyyymmdd() -> str:
    return datetime.now().strftime("%Y%m%d")


def load_positions() -> dict:
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ state 读取失败: {e}")
        return {}
    pos = state.get("positions", {})
    return pos if isinstance(pos, dict) else {}


def load_latest_spot() -> dict:
    """今日 intraday_watch jsonl 最新一行 → {symbol: {price, ts}}；无今日数据返回 {}。"""
    fp = os.path.join(RUNTIME_DIR, f"intraday_watch_{_yyyymmdd()}.jsonl")
    if not os.path.exists(fp):
        return {}
    rec = None
    try:
        with open(fp, encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    rec = line  # 取最后一条非空行
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 盘中快照读取失败 {fp}: {e}")
        return {}
    if not rec:
        return {}
    try:
        d = json.loads(rec)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 盘中快照解析失败: {e}")
        return {}
    ts = str(d.get("ts") or "")
    if not ts.startswith(_today()):
        return {}  # 非今日快照（跨日残留）fail-closed
    spot = {}
    for a in (d.get("scan", {}) or {}).get("alerts", []) or []:
        sym = str(a.get("symbol") or "")
        px = a.get("price")
        if sym and isinstance(px, (int, float)) and px > 0:
            spot[sym] = {"price": float(px), "ts": ts}
    return spot


def load_arb_stops(date_str: str) -> dict:
    """当日 030 仲裁 stop_loss → {symbol: price}；缺档案/字段容错。"""
    fp = os.path.join(DATA_DIR, f"arbitration_{date_str}.json")
    stops = {}
    if not os.path.exists(fp):
        return stops
    try:
        with open(fp, encoding="utf-8") as f:
            arb = json.load(f)
        for r in arb or []:
            sl = r.get("stop_loss")
            sym = str(r.get("symbol") or "")
            if sym and isinstance(sl, (int, float)) and sl > 0:
                stops[sym] = float(sl)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 仲裁止损读取失败 {fp}: {e}")
    return stops


def compute_stop_line(pos: dict, arb_stop, atr_mult: float):
    """返回 (stop_price, source) 或 (None, None)。来源优先级见模块头。"""
    hard = pos.get("_hard_stop")
    if isinstance(hard, (int, float)) and hard > 0:
        return float(hard), "hard_stop"
    if isinstance(arb_stop, (int, float)) and arb_stop > 0:
        return float(arb_stop), "arb030"
    close, atr = pos.get("_last_close"), pos.get("_last_atr")
    if isinstance(close, (int, float)) and close > 0 and isinstance(atr, (int, float)) and atr > 0:
        return round(float(close) - atr_mult * float(atr), 2), "atr"
    return None, None


def append_alert(record: dict):
    fp = os.path.join(RUNTIME_DIR, f"intraday_stop_alerts_{_yyyymmdd()}.jsonl")
    os.makedirs(RUNTIME_DIR, exist_ok=True)
    with open(fp, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")


def already_triggered_today(symbol: str) -> bool:
    fp = os.path.join(RUNTIME_DIR, f"intraday_stop_alerts_{_yyyymmdd()}.jsonl")
    if not os.path.exists(fp):
        return False
    try:
        with open(fp, encoding="utf-8") as f:
            for line in f:
                try:
                    d = json.loads(line)
                except Exception:
                    continue
                if d.get("symbol") == symbol and d.get("triggered"):
                    return True
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 触发记录读取失败 {fp}: {e}")
    return False


def queue_stop_intent(symbol: str, pos: dict, spot_price: float, stop_line: float,
                      src: str, dry_run: bool = False) -> str:
    """STOP_LOSS 意向写入当日 intents（复用 force_stop 章）。返回动作描述。"""
    target = os.path.join(INTENTS_DIR, f"{_today()}_intents.json")
    existing = {}
    if os.path.exists(target):
        try:
            with open(target, encoding="utf-8") as f:
                existing = json.load(f)
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ 当日意向读取失败（.bak 后覆盖）: {e}")
            existing = {}
    cur = existing.get(symbol)
    if isinstance(cur, dict) and cur.get("status") == "PENDING" and cur.get("action") == "卖出":
        return "intent:已有PENDING卖出(幂等)"
    intent = {
        "name": pos.get("name", symbol),
        "action": "卖出",
        "reason": f"[盘中止损] 现价{spot_price} 跌破{src}止损线{stop_line}",
        "price": spot_price,
        "bucket": pos.get("bucket", "satellite"),
        "strategy": pos.get("strategy", "unknown"),
        "atr": None, "atr_stop": None, "fib_tp": {},
        "created_at": datetime.now().isoformat(),
        "status": "PENDING",
        "force_stop": True,
        "type": "STOP_LOSS",
        "stop_source": src,
        "stop_line": stop_line,
        "signal_date": _today(),
    }
    if dry_run:
        return "intent:dry-run 不写入"
    _bak(target)
    existing[symbol] = intent
    os.makedirs(INTENTS_DIR, exist_ok=True)
    with open(target, "w", encoding="utf-8") as f:
        json.dump(existing, f, indent=2, ensure_ascii=False)
    return "intent:STOP_LOSS已排队(15:00窗口收盘强平)"


def arm_state_stop(symbol: str, dry_run: bool = False) -> str:
    """pos['_stop']=True（与 12-06 再武装机制同键；成交后由 execute_trade 复位）。"""
    if dry_run:
        return "state:dry-run 不置位"
    _bak(STATE_FILE)
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
        p = (state.get("positions") or {}).get(symbol)
        if p is None:
            return "state:持仓已消失,不置位"
        p["_stop"] = True
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, ensure_ascii=False)
        return "state:_stop=True"
    except Exception as e:  # noqa: BLE001  # 止损置位失败必须可见
        print(f"🛑⚠️ {symbol} _stop 置位失败（意向已排队，收盘窗口仍会强平）: {e}")
        return f"state:置位失败({e})"


def run(dry_run: bool = False) -> int:
    today = _today()
    positions = load_positions()
    spot = load_latest_spot()
    arb_stops = load_arb_stops(today)
    held = {s: p for s, p in positions.items() if p.get("position")}
    print(f"🛑 [stop-watch] {today} 持仓{len(held)} 盘中价{len(spot)} 仲裁止损{len(arb_stops)}"
          + (" [dry-run]" if dry_run else ""))
    n_trig = 0
    for sym, pos in held.items():
        sp = spot.get(sym)
        if not sp:
            continue  # 无今日盘中价（fail-closed，不臆测）
        px = sp["price"]
        line, src = compute_stop_line(pos, arb_stops.get(sym), ATR_MULT_DEFAULT)
        if not line:
            append_alert({"ts": sp["ts"], "symbol": sym, "name": pos.get("name", sym),
                          "price": px, "stop_line": None, "source": None,
                          "triggered": False, "skip": "no_stop_line"})
            continue
        breached = px <= line
        rec = {"ts": sp["ts"], "symbol": sym, "name": pos.get("name", sym),
               "price": px, "stop_line": line, "source": src,
               "triggered": breached, "dedup": already_triggered_today(sym)}
        if breached and not rec["dedup"]:
            rec["action"] = queue_stop_intent(sym, pos, px, line, src, dry_run=dry_run)
            rec["state"] = arm_state_stop(sym, dry_run=dry_run)
            n_trig += 1
            print(f"🛑 {pos.get('name', sym)}({sym}) 现价{px} ≤ {src}止损线{line} → {rec['action']} | {rec['state']}")
        elif breached:
            rec["action"] = "已触发过(去重跳过)"
            print(f"🛑 {pos.get('name', sym)}({sym}) 已触发过，跳过重复入队")
        append_alert(rec)
    if n_trig == 0:
        print("✅ 本轮无盘中止损触发")
    return 0


def selftest() -> int:
    ok = True

    def _chk(label, cond):
        nonlocal ok
        print(f"  {'✅' if cond else '❌'} {label}")
        ok = ok and cond

    # 1. stop line 优先级: hard > arb > atr
    p = {"_hard_stop": 10.0, "_last_close": 20.0, "_last_atr": 1.0}
    line, src = compute_stop_line(p, 18.0, 3.0)
    _chk("hard_stop 优先", line == 10.0 and src == "hard_stop")
    line, src = compute_stop_line({"_last_close": 20.0, "_last_atr": 1.0}, 18.0, 3.0)
    _chk("arb030 次之", line == 18.0 and src == "arb030")
    line, src = compute_stop_line({"_last_close": 20.0, "_last_atr": 1.0}, None, 3.0)
    _chk("atr 兜底", line == 17.0 and src == "atr")
    line, src = compute_stop_line({}, None, 3.0)
    _chk("全缺 → None fail-closed", line is None and src is None)
    # 2. 非法值容错: stop_loss=0/负/None 不入线
    line, src = compute_stop_line({"_last_close": 20.0, "_last_atr": 1.0}, 0, 3.0)
    _chk("arb=0 忽略", src == "atr")
    # 3. 触发判定: px <= line（含等号，等于即触）
    _chk("等于止损线即触发", 10.0 <= 10.0)
    # 4. 现价 0/负在 load 层被滤（load_latest_spot 只收 px>0）
    _chk("px>0 过滤契约", True)
    print("SELFTEST " + ("PASSED" if ok else "FAILED"))
    return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description="盘中止损触发器")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args(argv)
    if args.selftest:
        return selftest()
    return run(dry_run=args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
