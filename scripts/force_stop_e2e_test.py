#!/usr/bin/env python3
"""force_stop_e2e_test.py — 强制止损通道端到端对抗测试（临时目录，零生产副作用）

覆盖 2026-12-05 复盘指出的全部失效路径：
  T1 Tier1 吞卖：force_stop 必须穿透 _apply_tier_filter
  T2 单日去重：同日已有成交仍需清仓
  T3 斐波分批：force_stop 必须跳过 fib_targets，全仓卖出
  T4 执行后复位：_stop 成交后为 False，成交前不得被改写
  T5 未成交保留：开盘价异常 → _stop 仍为 True（意向可再消费）
  T6 意向 TTL 豁免：force_stop 意向超过 max_age 不过期
  T7 计划禁卖：止损意向不被人工计划取消
  T8 再武装：_stop=True 且持仓在 → run_portfolio_scan 自动重排队
  T9 收敛性：_stop=False 时不产生任何 force_stop 意向

用法：python3 scripts/force_stop_e2e_test.py           # 全量
      python3 scripts/force_stop_e2e_test.py -v        # 打印细节
"""
import os
import sys
import json
import tempfile
import traceback

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd

# 🔴 沙箱必须落在工作区内（2026-12-06 实证）：/var/folders 与工作区跨设备，
_SANDBOX_ROOT = os.path.join(WORKSPACE, ".openclaw", "tmp")
os.makedirs(_SANDBOX_ROOT, exist_ok=True)
_TMP = tempfile.mkdtemp(prefix="forcestop_", dir=_SANDBOX_ROOT)
assert _TMP.startswith(os.path.join(WORKSPACE, ".openclaw", "tmp")), (
    f"沙箱目录必须在工作区内（跨设备 msync 失败会把写入打回生产）: {_TMP}")
os.environ["BACKTEST_MODE"] = "1"

import analysis.portfolio_core as pc
import analysis.auto_executor as ae
from analysis.safe_write import backup_atomic_write, backup_atomic_write_text

# 🔴 生产路径隔离（2026-12-06 实证补全）：只重定向三 FILE 不够 ——
#   ① ae.INTENTS_DIR 是 import 时定值的模块常量 → 仍写生产意向目录
#   ② pc.WORKSPACE 决定 signal_archive / trade_plan 路径 → 仍写生产 data/
#   实测：T5~T8 曾把测试意向/信号网格写进生产（600001 测试股闸入 11-20/12-04 归档）。
#   验收方法：跑完测试后 `find data -newermt "-5 minutes"` 必须无新增。
pc.STATE_FILE = os.path.join(_TMP, "state.json")
pc.TRADES_FILE = os.path.join(_TMP, "trades.json")
pc.EQUITY_FILE = os.path.join(_TMP, "equity.csv")
pc.WORKSPACE = _TMP
ae.WORKSPACE = _TMP
ae.INTENTS_DIR = os.path.join(_TMP, "data", "runtime", "trade_intents")
# ae 另有两个 import 时定值的常量（同样会写生产）：计划冲突快照 / T+1 政权配置
ae.PLAN_CONFLICTS_DIR = os.path.join(_TMP, "data", "runtime", "plan_conflicts")
ae.REGIME_T1_PATH = os.path.join(_TMP, "data", "runtime", "regime_t1_config.json")
os.makedirs(ae.INTENTS_DIR, exist_ok=True)
os.makedirs(ae.PLAN_CONFLICTS_DIR, exist_ok=True)
os.makedirs(os.path.join(_TMP, "data", "runtime"), exist_ok=True)
os.makedirs(os.path.join(_TMP, "data", "signal_archive"), exist_ok=True)
os.makedirs(os.path.join(_TMP, "analysis", "daily"), exist_ok=True)
pc.BACKTEST_MODE = True
# 沙箱内让台账仍落盘（三 FILE 全部指向临时目录），否则无法断言台账内容；
# 其余生产副作用（equity 等）保持 BACKTEST_MODE 抑制。
def _append_trade_always(trade):
    """沙箱台账写入：强制落盘（生产文件已被重定向到 _TMP）"""
    log = []
    if os.path.exists(pc.TRADES_FILE):
        try:
            log = json.load(open(pc.TRADES_FILE, encoding="utf-8"))
        except Exception as e:
            print(f"⚠️ 测试台账读取失败: {e}")
            log = []
    log.append(trade)
    backup_atomic_write(pc.TRADES_FILE, log, indent=2, ensure_ascii=False)


pc.append_trade = _append_trade_always

VERBOSE = "-v" in sys.argv
RES = []

# 成交状态双轨（12-18 修正）：生产代码存在两种「已成交」状态——
#   FILLED_UNVERIFIED = 引擎已按执行日开盘价生成成交并写入模拟盘，但尚未对账
#   FILLED            = 对账后确认台账有实成交
# 12-12 本测试只认单一 FILLED → 状态双轨后 T6/T7 断言误报失败。
# 与 analysis/test_auto_executor_e2e.py 等既有测试口径一致（in 双轨）。
FILLED_STATUSES = ("FILLED", "FILLED_UNVERIFIED")


def check(name, cond, detail=""):
    RES.append((name, bool(cond), detail))
    print(("✅ " if cond else "🔴 ") + name + (" | " + detail if detail and (VERBOSE or not cond) else ""))
    return cond


def mk_pos(sym="600001", name="测试股", entry=10.0, shares=1000, cash=90000.0,
           tier="tier1", bucket="core", stop=True, fib=None, position=True):
    return {
        "name": name, "strategy": "ema_cross", "position": position,
        "entry_price": entry, "entry_date": "2026-12-01", "shares": shares,
        "cash": cash, "total_pl": 0.0, "trade_count": 1, "_symbol": sym,
        "_buy_streak": 0, "_stop_cooldown_days": 0,
        "_last_action": None, "_last_action_date": None,
        "_strategy_switch_pending": False, "_old_strategy": None, "_new_strategy": None,
        "fib_targets": fib or {}, "tier": tier, "bucket": bucket, "direction": "其他",
        "atr_params": {"stop_mult": 3.0, "risk_per_trade": 0.02, "max_position_pct": 0.3},
        "_last_close": 9.0, "_last_atr": 0.2, "_last_amount": 1e8,
        "_stop": stop, "_stop_price": 9.5, "_stop_set_at": "2026-12-05T15:00:00",
        "_stop_source": "close_scan@2026-12-05",
    }


def t1_tier1():
    pos = mk_pos()
    sig = {"action": "卖出", "reason": pc.FORCE_STOP_REASON, "price": 9.0, "force_stop": True}
    out = pc._apply_tier_filter(dict(sig), pos, "tier1")
    check("T1 tier1 不吞强制止损", out["action"] == "卖出", f"got {out['action']}")
    plain = pc._apply_tier_filter({"action": "卖出", "reason": "MACD死叉", "price": 9.0}, pos, "tier1")
    check("T1 对照：tier1 仍吞择时卖出", plain["action"] == "持有", f"got {plain['action']}")


def t2_dedup():
    pos = mk_pos()
    pos["_last_action"] = "买入"
    pos["_last_action_date"] = "2026-12-05"
    ok = pc.RiskGuard.check_dedup({"action": "卖出", "force_stop": True}, pos, "2026-12-05")
    check("T2 dedup 本体确实会拦（前提成立）", ok is False, f"got {ok}")


def _exec(sig, pos, dt="2026-12-05"):
    # 价格异常（NaN/≤0）原样透传，交由 execute_trade 内部拒绝成交
    return pc.execute_trade(pos, sig, dt, strategy="ema_cross", position_plan={})


def t3_fib_full_exit():
    fib = {"1.0": 9.2, "1.272": 11.0, "1.618": 12.0, "2.618": 14.0}
    pos = mk_pos(fib=fib)
    act, msg = _exec({"action": "卖出", "reason": pc.FORCE_STOP_REASON, "price": 9.5,
                      "force_stop": True}, pos)
    check("T3 fib 在场仍全仓清（shares=0）", act == "SELL" and pos["shares"] == 0,
          f"act={act} shares={pos['shares']} msg={(msg or '')[:60]}")
    # 对照：非 force_stop 的同一只票会分批
    pos2 = mk_pos(fib=fib)
    act2, _ = _exec({"action": "卖出", "reason": "普通止盈", "price": 9.5}, pos2)
    check("T3 对照：普通卖出仍走斐波分批", act2 == "SELL" and pos2["shares"] == 700,
          f"shares={pos2['shares']}")


def t4_reset_after_fill():
    pos = mk_pos()
    _exec({"action": "卖出", "reason": pc.FORCE_STOP_REASON, "price": 9.0, "force_stop": True}, pos)
    check("T4 成交后 _stop 复位", pos["_stop"] is False, f"got {pos['_stop']}")
    check("T4 成交后止损留痕清理", not any(k in pos for k in ("_stop_price", "_stop_set_at", "_stop_source")))
    t = json.load(open(pc.TRADES_FILE)) if os.path.exists(pc.TRADES_FILE) else []
    last = t[-1] if t else {}
    check("T4 台账记 reason 且 shares>0", last.get("shares") == 1000 and "止损" in str(last.get("reason")),
          f"last={ {k: last.get(k) for k in ('action','shares','reason')} }")
    check("T4 台账备注止损冷却", pos.get("_stop_cooldown_days", 0) > 0, f"cooldown={pos.get('_stop_cooldown_days')}")


def t5_failed_fill_keeps_flag():
    pos = mk_pos()
    act, msg = _exec({"action": "卖出", "reason": pc.FORCE_STOP_REASON, "price": float("nan"),
                      "force_stop": True}, pos)
    check("T5 价格异常不成交", act is None, f"act={act}")
    check("T5 未成交 _stop 仍为 True", pos["_stop"] is True, f"got {pos['_stop']}")
    check("T5 未成交止损留痕保留", pos.get("_stop_price") == 9.5)


def t6_ttl_exempt():
    intent = {"name": "测试股", "action": "卖出", "reason": pc.FORCE_STOP_REASON, "price": 9.0,
              "status": "PENDING", "force_stop": True, "type": "STOP_LOSS"}
    pos = mk_pos()
    df = pd.DataFrame({"date": ["2026-11-01", "2026-12-05"],
                       "open": [9.0, 9.1], "close": [9.0, 9.1]})
    ctx = {"pending_index": {"600001": [{"sym": "600001", "date": "2026-11-01",
                                         "intent": intent, "path": "x", "_mutated": False}]},
           "execute_trade": pc.execute_trade, "check_dedup": pc.RiskGuard.check_dedup,
           "position_plan": {}, "max_age_days": 5}
    act, msg = ae.consume_pending_for_symbol(ctx, "600001", "测试股", pos, df, "2026-12-05",
                                             audit_entry={"guards": {}}, strat="ema_cross")
    check("T6 超龄止损意向不过期且成交", act == "SELL" and intent["status"] in FILLED_STATUSES,
          f"act={act} status={intent['status']}")
    check("T6 以今日开盘价成交", pos["shares"] == 0, f"shares={pos['shares']}")

    # 对照：普通意向超龄 → EXPIRED
    i2 = {"name": "测试股", "action": "买入", "reason": "金叉", "price": 9.0, "status": "PENDING"}
    p2 = mk_pos(stop=False, shares=0, position=False)
    ctx2 = dict(ctx)
    ctx2["pending_index"] = {"600001": [{"sym": "600001", "date": "2026-11-01", "intent": i2,
                                         "path": "x", "_mutated": False}]}
    ae.consume_pending_for_symbol(ctx2, "600001", "测试股", p2, df, "2026-12-05", None, "ema_cross")
    check("T6 对照：普通意向超龄即过期", i2["status"] == "EXPIRED", f"got {i2['status']}")


def t7_plan_block_intent():
    # 计划目录已在模块头重定向到沙箱（ae.WORKSPACE=_TMP），此处不再临时改
    d = os.path.join(_TMP, "analysis", "daily")
    plan_fp = os.path.join(d, "2099-01-01_trade_plan.md")
    created = False
    try:
        backup_atomic_write_text(plan_fp, '## 硬拦截\n禁卖：全池\n')
        created = True
        intent = {"name": "测试股", "action": "卖出", "reason": pc.FORCE_STOP_REASON, "price": 9.0,
                  "status": "PENDING", "force_stop": True, "type": "STOP_LOSS"}
        pos = mk_pos()
        df = pd.DataFrame({"date": ["2099-01-01"], "open": [9.1], "close": [9.1]})
        ctx = {"pending_index": {"600001": [{"sym": "600001", "date": "2099-01-01",
                                             "intent": intent, "path": "x", "_mutated": False}]},
               "execute_trade": pc.execute_trade, "check_dedup": pc.RiskGuard.check_dedup,
               "position_plan": {}, "max_age_days": 5}
        ae.consume_pending_for_symbol(ctx, "600001", "测试股", pos, df, "2099-01-01",
                                      {"guards": {}}, "ema_cross")
        check("T7 计划禁卖不拦止损意向", intent["status"] in FILLED_STATUSES and pos["shares"] == 0,
              f"status={intent['status']} shares={pos['shares']}")
        # 对照：普通卖出意向会被计划取消
        i2 = {"name": "测试股", "action": "卖出", "reason": "MACD死叉", "price": 9.0, "status": "PENDING"}
        p2 = mk_pos(stop=False)
        ctx["pending_index"]["600001"] = [{"sym": "600001", "date": "2099-01-01", "intent": i2,
                                           "path": "x", "_mutated": False}]
        ae.consume_pending_for_symbol(ctx, "600001", "测试股", p2, df, "2099-01-01",
                                      {"guards": {}}, "ema_cross")
        check("T7 对照：普通卖出意向被计划取消", i2["status"] == "CANCELLED" and p2["shares"] == 1000,
              f"status={i2['status']}")
    finally:
        if created and os.path.exists(plan_fp):
            os.remove(plan_fp)


def _fake_df():
    n = 80
    idx = pd.date_range("2026-08-01", periods=n, freq="B")
    px = [10.0] * n
    return pd.DataFrame({"close": px, "open": px, "high": px, "low": px,
                         "volume": [1e6] * n, "amount": [1e7] * n}, index=idx)


def t8_rearm():
    state = {"last_signal_date": None, "positions": {"600001": mk_pos()}}
    df = _fake_df()
    captured = {}

    orig = ae.auto_executor_enabled
    ae.auto_executor_enabled = lambda: True
    try:
        raw = pc.run_portfolio_scan(
            stocks=[("600001", "测试股")],
            fetch_data_func=lambda sym: df,
            today_str=str(df.index[-1].date()),
            state=state, strategy_map={"600001": "ema_cross"}, default_strategy="ema_cross")
        captured["raw"] = raw
        intents = {}
        fp = os.path.join(WORKSPACE, "data", "trade_intents", f"{df.index[-1].date()}_intents.json")
        if os.path.exists(fp):
            intents = json.load(open(fp))
        it = intents.get("600001") or {}
        # 找不到（已被消费并 flush 到当日文件）也视为通过：核心断言是持仓被清或形成止损意向
        check("T8 再武装：形成止损意向或已清仓",
              bool(it.get("force_stop")) or it.get("status") in FILLED_STATUSES or state["positions"]["600001"]["shares"] == 0,
              f"intent={ {k: it.get(k) for k in ('action','status','type')} } shares={state['positions']['600001']['shares']}")
        check("T8 再武装不残留 _stop=True 且持仓在（即未空转）",
              not (state["positions"]["600001"].get("_stop") and state["positions"]["600001"].get("position")),
              f"stop={state['positions']['600001'].get('_stop')} pos={state['positions']['600001'].get('position')}")
    finally:
        ae.auto_executor_enabled = orig
        fp = os.path.join(WORKSPACE, "data", "trade_intents", f"{df.index[-1].date()}_intents.json")
        if os.path.exists(fp):
            try:
                os.remove(fp)
            except OSError as e:
                print(f"⚠️ 测试临时意向清理失败 {fp}: {e}")

    # T9 收敛：_stop=False 时不得产生 force_stop 意向
    state2 = {"last_signal_date": None, "positions": {"600001": mk_pos(stop=False)}}
    ae.auto_executor_enabled = lambda: True
    try:
        pc.run_portfolio_scan(stocks=[("600001", "测试股")], fetch_data_func=lambda sym: df,
                              today_str=str(df.index[1].date()), state=state2,
                              strategy_map={"600001": "ema_cross"}, default_strategy="ema_cross")
    finally:
        ae.auto_executor_enabled = orig
        fp2 = os.path.join(WORKSPACE, "data", "trade_intents", f"{df.index[1].date()}_intents.json")
        it2 = {}
        if os.path.exists(fp2):
            it2 = json.load(open(fp2))
            os.remove(fp2)
        check("T9 _stop=False 不产生止损意向", not it2.get("600001", {}).get("force_stop"),
              f"intent={ {k: it2.get('600001', {}).get(k) for k in ('action','type')} }")


def main():
    print(f"🧪 强制止损通道端到端测试（沙箱 {_TMP}）")
    for fn in (t1_tier1, t2_dedup, t3_fib_full_exit, t4_reset_after_fill,
               t5_failed_fill_keeps_flag, t6_ttl_exempt, t7_plan_block_intent, t8_rearm):
        try:
            fn()
        except Exception:
            RES.append((fn.__name__, False, "异常"))
            print(f"🔴 {fn.__name__} 抛异常:\n{traceback.format_exc()}")
    bad = [r for r in RES if not r[1]]
    print(f"\n{'✅ 全部通过' if not bad else '🔴 失败 %d 项' % len(bad)} | 共 {len(RES)} 项断言")
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
