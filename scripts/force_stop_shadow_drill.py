#!/usr/bin/env python3
"""force_stop_shadow_drill.py — 真实持仓 × 真实行情影子演练（不写生产账本）

目的：验证「state._stop=True → 下一交易日开盘全仓卖出」在真实数据链上成立，
包括 T+1 排队/消费、TTL、人工计划、tier 过滤、斐波分批等全部关卡。

做法：
  1. 复制生产 state 到沙箱，把指定标的三项 FILE 全部重定向到临时目录；
  2. 可选 --arm 600584,300124 给这些持仓打 _stop=True（影子态，不碰生产）；
  3. 拉真实日线（DataRouter），先用「信号日 = 倒数第 2 个交易日」跑一次扫描（排队），
     再用「执行日 = 最后 1 个交易日」跑一次扫描（消费），观察是否按开盘价全仓卖出；
  4. 打印每票的 force_stop_armed / 排队 / 成交结果与台账记录。

用法：
    python3 scripts/force_stop_shadow_drill.py --arm 600584 --days-back 2
    python3 scripts/force_stop_shadow_drill.py --list      # 只看当前持仓与止损位，不演练
"""
import os
import sys
import json
import shutil
import tempfile
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd

os.environ.setdefault("BACKTEST_MODE", "1")

import analysis.portfolio_core as pc
import analysis.auto_executor as ae
from analysis.net_guard import install_default_timeout
from analysis.safe_write import backup_atomic_write

_TMP = tempfile.mkdtemp(prefix="fsdrill_", dir=os.path.join(WORKSPACE, ".openclaw", "tmp"))
assert _TMP.startswith(os.path.join(WORKSPACE, ".openclaw", "tmp")), (
    f"沙箱目录必须在工作区内（跨设备 msync 失败会把写入打回生产）: {_TMP}")
PROD_STATE = os.path.join(WORKSPACE, "data", "portfolio_sim_state.json")


def setup_sandbox():
    """沙箱 state：复制生产持仓；三 FILE 全部重定向（铁律）。"""
    shutil.copy2(PROD_STATE, os.path.join(_TMP, "state.json"))
    pc.STATE_FILE = os.path.join(_TMP, "state.json")
    pc.TRADES_FILE = os.path.join(_TMP, "trades.json")
    pc.EQUITY_FILE = os.path.join(_TMP, "equity.csv")
    pc.BACKTEST_MODE = True
    pc.WORKSPACE = _TMP
    os.makedirs(os.path.join(_TMP, "data", "trade_intents"), exist_ok=True)
    os.makedirs(os.path.join(_TMP, "audit"), exist_ok=True)
    backup_atomic_write(os.path.join(_TMP, 'trades.json'), [], ensure_ascii=True)
    # 意向目录也重定向：ae.WORKSPACE 决定 intents 路径；state 路径由 pc.STATE_FILE 决定
    ae.WORKSPACE = _TMP
    # INTENTS_DIR 是模块级常量（import 时定值），必须显式重定向，否则读生产意向
    ae.INTENTS_DIR = os.path.join(_TMP, "data", "runtime", "trade_intents")
    ae.PLAN_CONFLICTS_DIR = os.path.join(_TMP, "data", "runtime", "plan_conflicts")
    ae.REGIME_T1_PATH = os.path.join(_TMP, "data", "runtime", "regime_t1_config.json")
    os.makedirs(ae.PLAN_CONFLICTS_DIR, exist_ok=True)
    os.makedirs(ae.INTENTS_DIR.replace("/trade_intents", ""), exist_ok=True)
    os.makedirs(ae.INTENTS_DIR, exist_ok=True)
    os.makedirs(os.path.join(_TMP, "analysis", "daily"), exist_ok=True)
    # 沙箱内允许台账落盘
    def _append(trade):
        fp = pc.TRADES_FILE
        log = json.load(open(fp)) if os.path.exists(fp) else []
        log.append(trade)
        backup_atomic_write(fp, log, indent=2, ensure_ascii=True)
    pc.append_trade = _append


def fetch(sym, start="20250101"):
    from analysis.data_layer import get_router
    df = get_router().get_daily(sym, "", start_date=start)
    return df


def main(argv):
    arm = []
    for i, a in enumerate(argv):
        if a == "--arm" and i + 1 < len(argv):
            arm = [s.strip().zfill(6) for s in argv[i + 1].split(",") if s.strip()]
    listing_only = "--list" in argv
    days_back = 2
    for i, a in enumerate(argv):
        if a == "--days-back" and i + 1 < len(argv):
            days_back = int(argv[i + 1])

    install_default_timeout(20)
    state = json.load(open(PROD_STATE))
    held = {s: p for s, p in state["positions"].items() if p.get("position")}
    print(f"📦 生产持仓 {len(held)} 只:")
    for s, p in held.items():
        print(f"   {s} {p['name']:<6} shares={p['shares']:>5} entry={p['entry_price']:.2f} "
              f"_stop={bool(p.get('_stop'))} close={p.get('_last_close')}")
    if listing_only:
        return 0
    if not arm:
        print("⚠️ 未指定 --arm，仅列出（演练需显式指定标的，防误伤）")
        return 0

    setup_sandbox()
    st = json.load(open(pc.STATE_FILE))
    for s in arm:
        if s in st["positions"] and st["positions"][s].get("position"):
            st["positions"][s]["_stop"] = True
            st["positions"][s]["_stop_price"] = st["positions"][s].get("_last_close") or 0
            st["positions"][s]["_stop_set_at"] = datetime.now().isoformat(timespec="seconds")
            st["positions"][s]["_stop_source"] = "shadow_drill"
            print(f"🛑 影子武装 {s} {st['positions'][s]['name']}")
        else:
            print(f"⚠️ 跳过 {s}（无持仓）")
    backup_atomic_write(pc.STATE_FILE, st, indent=2, ensure_ascii=True)

    # 取行情面板，确定可用的交易日序列
    panel = {}
    for s in st["positions"]:
        try:
            df = fetch(s)
        except Exception as e:
            print(f"⚠️ {s} 行情获取失败: {e}")
            df = None
        if df is None or len(df) < 80:
            continue
        idx = pd.to_datetime(df["date"] if "date" in df.columns else df.index)
        panel[s] = {d.strftime("%Y-%m-%d"): df.iloc[i] for i, d in enumerate(idx)}
    if not panel:
        print("🔴 无行情数据，演练终止")
        return 1
    days = sorted(set().union(*[set(v) for v in panel.values()]))
    if len(days) < 3:
        print("🔴 可用交易日不足 3 天，演练终止")
        return 1
    sig_day, exec_day = days[-days_back], days[-days_back + 1]
    print(f"📅 信号日={sig_day} → 执行日={exec_day}")

    dfs = {s: fetch(s) for s in st["positions"]}

    def run(day, label):
        raw = pc.run_portfolio_scan(stocks=list(st["positions"].items()) if False else
                                    [(s, st["positions"][s]["name"]) for s in st["positions"]],
                                    fetch_data_func=lambda sym: dfs.get(sym),
                                    today_str=day, state=st,
                                    strategy_map={s: st["positions"][s].get("strategy", "ema_cross") for s in st["positions"]},
                                    default_strategy="ema_cross")
        st.update(raw.get("state", {}))
        fs = [d for d in raw.get("details", []) if d.get("force_stop_armed") or d.get("force_stop_passthrough")]
        print(f"── {label} ({day}) 成交 {len(raw.get('messages', []))} 条消息")
        for m in raw.get("messages", []):
            print("   " + m.replace("\n", " | ")[:160])
        for d in fs:
            print(f"   🛑 {d['symbol']} {d['name']} armed={d.get('force_stop_armed')} "
                  f"passthrough={d.get('force_stop_passthrough')} action={d.get('signal')}")
        return raw

    raw_sig = run(sig_day, "信号日扫描（应排队止损意向）")
    _rearmed_sig = set(raw_sig.get("force_stop_rearmed") or [])
    if not (_rearmed_sig & set(arm)):
        print(f"🔴 信号日未再武装任何目标票（force_stop_rearmed={sorted(_rearmed_sig)}）—— 再武装链断")
        return 1
    print(f"✅ 信号日再武装: {sorted(_rearmed_sig & set(arm))}")

    # 执行日扫描：除非再武装（_stop=True 且持仓在）——若真被再武装则说明卖出没发生
    _before = {s: dict(p) for s, p in st["positions"].items() if s in arm}
    raw_exec = run(exec_day, "执行日扫描（_stop=True 时应再武装，反证未卖）")
    _ok = True
    for s in arm:
        p_after = st["positions"].get(s, {})
        sold = not p_after.get("position") and not p_after.get("shares")
        print(f"   🔎 {s} 执行日结果: position={p_after.get('position')} "
              f"shares={p_after.get('shares')} _stop={p_after.get('_stop')}")
        if not sold:
            _ok = False
            print(f"   🔴 {s} 执行日仍未清仓 —— force_stop 消费腿失效")
        elif p_after.get("_stop"):
            _ok = False
            print(f"   🔴 {s} 已清仓但 _stop 未复位（次日会再次排队卖空气）")
    _rearm = set(raw_exec.get("force_stop_rearmed") or [])
    if _rearm & set(arm):
        _ok = False
        print(f"   🔴 执行日又触发再武装 {sorted(_rearm & set(arm))} —— 持仓本应已清")
    _ledger = [t for t in json.load(open(pc.TRADES_FILE)) if t.get("symbol") in arm]
    if not _ledger:
        _ok = False
        print("   🔴 沙箱台账无该标的 SELL 记录")
    else:
        for t in _ledger:
            print(f"   📒 台账 {t['date']} {t['symbol']} {t['action']} px={t['price']} "
                  f"shares={t['shares']} reason={(t.get('reason') or '')[:40]}")
    print("\n" + ("✅ 影子演练通过：_stop → 排队 → 次日开盘全仓卖出 → 复位，全链闭合"
                  if _ok else "🔴 影子演练失败（见上方红字）"))

    print("\n📒 沙箱台账:")
    for t in json.load(open(pc.TRADES_FILE)):
        print("  ", {k: t.get(k) for k in ("date", "symbol", "name", "action", "price", "shares", "pnl", "reason")})
    print("\n📊 沙箱持仓终态:")
    for s, p in st["positions"].items():
        if s in arm:
            print(f"   {s} {p['name']} position={p.get('position')} shares={p.get('shares')} "
                  f"_stop={p.get('_stop')} cash={round(p.get('cash', 0), 2)}")
    print(f"\n🗂️ 沙箱目录: {_TMP}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
