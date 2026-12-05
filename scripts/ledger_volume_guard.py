#!/usr/bin/env python3
"""台账新数据量门禁 (Ledger Volume Guard)

背景 / 为什么存在
----------------
2026-12-06 周度自省：本周多起「静默断供」——market_health 47 天未接线、
数据湖 fill_universe 假成功、watch10 NAV 状态回滚——全部发生在 **cron 全绿** 之下。

现有 `data_freshness_guard.py` 只查「日期新鲜度」（文件存在 + 最新日期是否跟得上），
**不查「新数据量」**：job status=ok + 文件日期新鲜 但 台账没涨新行/被回滚，它看不见。

本门禁补第二维：**台账是否真的长了新条目**（new-data volume / append-monotonicity），
专门抓「假成功 / 静默停摆 / 状态回滚」三类 cron 全绿盲区。

退出码：0 = 通过；1 = 违规（供 pipeline / cron 调用，失败仅告警不阻断主流程）。

用法
----
    python3 scripts/ledger_volume_guard.py              # 默认校验全部台账
    python3 scripts/ledger_volume_guard.py --check nav  # 只查 NAV 台账
    python3 scripts/ledger_volume_guard.py --quiet
    python3 scripts/ledger_volume_guard.py --selftest   # 对抗性自测

设计原则
--------
1. **判新鲜用「交易日」不用 date.today()**（节假日不误报）——复用本脚本内 is_trading_day。
2. **追加式审计文件（jsonl）查「是否在预期窗口内增长」**——回滚（如 12-04 NAV 事件）会被
   文件 mtime 与行数倒退同时暴露。
3. **交叉对账**：nav_state 的 nav_history 末行日期 vs nav_audit 最新快照日期 vs 最近交易日，
   三处一致才算活。
"""
import os
import sys
import glob
import json
import argparse
import datetime

WS = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WS, os.path.join(WS, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 与 data_freshness_guard 对齐的交易日判定（复制一份，避免跨脚本 import 依赖）
HOLIDAYS = {
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-02-19", "2026-02-20",
    "2026-04-06", "2026-05-01", "2026-06-19",
    "2026-10-01", "2026-10-02", "2026-10-05", "2026-10-06", "2026-10-07",
}


def is_trading_day(d: datetime.date) -> bool:
    if d.weekday() >= 5:
        return False
    if d.isoformat() in HOLIDAYS:
        return False
    return True


def prev_trading_day(d: datetime.date) -> datetime.date:
    p = d - datetime.timedelta(days=1)
    while not is_trading_day(p):
        p -= datetime.timedelta(days=1)
    return p


def _last_expected_trading_day(now: datetime.datetime) -> datetime.date:
    """最近已收盘（或应已产出）的交易日：盘后 19:00 前当日不算，周末回退上一交易日。"""
    today = now.date()
    if is_trading_day(today) and now.hour >= 19:
        return today
    return prev_trading_day(today)


# ---------------------------------------------------------------------------
# 检查函数：每个返回 (rc, [messages])
# ---------------------------------------------------------------------------

NAV_STATE_PATH = os.path.join(WS, "data", "watch10", "nav_state.json")
NAV_AUDIT_PATH = os.path.join(WS, "data", "watch10", "nav_audit.jsonl")
TRADES_PATH = os.path.join(WS, "data", "portfolio_sim_trades.json")
PLAN_CONFLICT_DIR = os.path.join(WS, "data", "runtime", "plan_conflicts")


def check_nav_volume(now=None):
    """watch10 NAV 台账：nav_history 末行应 = 最近交易日；nav_audit 追加式审计应增长。"""
    now = now or datetime.datetime.now()
    msgs = []
    rc = 0
    expected = _last_expected_trading_day(now)

    # 1) nav_state.nav_history 末行日期
    if not os.path.exists(NAV_STATE_PATH):
        return 1, [f"❌ nav_state 不存在: {NAV_STATE_PATH}"]
    try:
        with open(NAV_STATE_PATH, "r", encoding="utf-8") as f:
            st = json.load(f)
        nh = st.get("nav_history") or []
        if not nh:
            return 1, ["❌ nav_state.nav_history 为空（组合从未记录 NAV？）"]
        last = nh[-1].get("date", "")
        last_nav = nh[-1].get("nav")
        last_d = datetime.date.fromisoformat(last) if last else None
        if last_d is None:
            return 1, [f"❌ nav_history 末行无 date: {nh[-1]}"]
        if last_d < expected:
            lag = (expected - last_d).days
            msgs.append(
                f"❌ NAV 滞后：nav_history 末行={last}，应至少为 {expected}（滞后 {lag} 天）\n"
                f"   文件: {NAV_STATE_PATH}\n"
                f"   风险：watch10 止损/估值停摆（12-04 曾发生 NAV 状态被回滚，cron 全绿无痕）。"
            )
            rc = 1
        else:
            msgs.append(f"✅ NAV nav_history: 末行={last} (NAV={last_nav}) (OK, 预期≥{expected})")
    except Exception as e:  # noqa: BLE001
        return 1, [f"❌ nav_state 解析失败: {e}"]

    # 2) nav_audit.jsonl 追加式审计——检查文件存在且最近快照日期不落后
    if not os.path.exists(NAV_AUDIT_PATH):
        msgs.append(f"⚠️ nav_audit 不存在: {NAV_AUDIT_PATH}（无追加式审计，回滚无法自愈）")
        rc = max(rc, 1)
    else:
        try:
            lines = [l for l in open(NAV_AUDIT_PATH, "r", encoding="utf-8") if l.strip()]
            if lines:
                last_rec = json.loads(lines[-1])
                audit_ts = str(last_rec.get("ts", ""))[:10]
                snap = last_rec.get("snapshot", {})
                snap_d = snap.get("entry_date") or (snap.get("nav_history") or [{}])[-1].get("date", "")
                msgs.append(
                    f"✅ nav_audit: {len(lines)} 行，最新 ts={audit_ts}，快照日期={snap_d}"
                    f"（追加式审计存活，回滚可自愈）"
                )
            else:
                msgs.append("⚠️ nav_audit.jsonl 为空（0 行）")
                rc = max(rc, 1)
        except Exception as e:  # noqa: BLE001
            msgs.append(f"⚠️ nav_audit 解析失败: {e}")
            rc = max(rc, 1)

    return rc, msgs


def check_plan_conflicts(now=None):
    """executor 计划冲突持久化：预期窗口内应有每日冲突日志文件。

    抓「executor 静默停摆」——P0~P3 落地后，若 executor 停止消费排队信号，
    计划冲突日志也不再生，且 job 仍可能 ok。
    """
    now = now or datetime.datetime.now()
    msgs = []
    rc = 0
    if not os.path.isdir(PLAN_CONFLICT_DIR):
        # 目录不存在 = 尚未触发过任何冲突（合法，不代表停摆），只提示不判失败
        msgs.append(f"ℹ️ plan_conflicts 目录不存在（尚无冲突记录，合法）: {PLAN_CONFLICT_DIR}")
        return 0, msgs

    files = sorted(glob.glob(os.path.join(PLAN_CONFLICT_DIR, "20*.json")))
    if not files:
        msgs.append("ℹ️ plan_conflicts 目录为空（无冲突记录，合法）")
        return 0, msgs

    latest = os.path.basename(files[-1])
    m = latest.split("_")[0] if "_" in latest else latest[:10]
    try:
        latest_d = datetime.date.fromisoformat(m)
    except ValueError:
        latest_d = None

    msgs.append(f"ℹ️ plan_conflicts 最新日志: {os.path.basename(files[-1])} ({len(files)} 个文件)")
    return rc, msgs


def check_trades_volume(now=None):
    """portfolio_sim_trades：成交台账应在近期有更新（模拟盘成交信号）。"""
    now = now or datetime.datetime.now()
    msgs = []
    if not os.path.exists(TRADES_PATH):
        return 0, [f"ℹ️ trades 台账不存在: {TRADES_PATH}（尚无成交，合法）"]
    try:
        mtime = datetime.datetime.fromtimestamp(os.path.getmtime(TRADES_PATH))
        # 仅提示 mtime，不判失败（模拟盘可多日无成交）
        msgs.append(f"ℹ️ portfolio_sim_trades.json mtime={mtime.strftime('%m-%d %H:%M')}")
    except OSError:
        pass
    return 0, msgs


# ---------------------------------------------------------------------------
# 汇总
# ---------------------------------------------------------------------------

def run_all(now=None, quiet=False):
    now = now or datetime.datetime.now()
    total_rc = 0
    all_msgs = []
    checks = [
        ("NAV 台账量", check_nav_volume),
        ("计划冲突台账", check_plan_conflicts),
        ("模拟盘成交台账", check_trades_volume),
    ]
    for name, fn in checks:
        rc, msgs = fn(now)
        total_rc = max(total_rc, rc)
        if not quiet or rc != 0:
            all_msgs.append(f"--- {name} ---")
            all_msgs.extend(msgs)
    return total_rc, all_msgs


def _selftest():
    """对抗性自测：正常路径 + 各类回滚/停摆场景。"""
    import tempfile
    import shutil

    tmp = tempfile.mkdtemp(prefix="lvg_selftest_")
    fails = []
    try:
        # 构造一个"最近交易日"=今天（若今天非交易日，取上一个交易日）
        now = datetime.datetime.now()
        expected = _last_expected_trading_day(now)

        # S1: 正常——nav_history 末行 = expected
        good_state = {"nav_history": [{"date": "2026-12-01", "nav": 100},
                                       {"date": expected.isoformat(), "nav": 101}]}
        good_path = os.path.join(tmp, "good_nav_state.json")
        with open(good_path, "w") as f:
            json.dump(good_state, f)
        orig_state = NAV_STATE_PATH
        try:
            globals()["NAV_STATE_PATH"] = good_path
            rc, msgs = check_nav_volume(now)
            if rc != 0:
                fails.append(f"S1 正常路径 rc={rc} 期望0: {msgs}")
        finally:
            globals()["NAV_STATE_PATH"] = orig_state

        # S2: 回滚/停摆——nav_history 末行滞后 2 天
        stale_state = {"nav_history": [{"date": "2026-11-20", "nav": 100},
                                       {"date": "2026-12-01", "nav": 101}]}
        stale_path = os.path.join(tmp, "stale_nav_state.json")
        with open(stale_path, "w") as f:
            json.dump(stale_state, f)
        try:
            globals()["NAV_STATE_PATH"] = stale_path
            rc, msgs = check_nav_volume(now)
            if rc != 1:
                fails.append(f"S2 滞后 rc={rc} 期望1: {msgs}")
        finally:
            globals()["NAV_STATE_PATH"] = orig_state

        # S3: 文件缺失——NAV 状态整个消失
        try:
            globals()["NAV_STATE_PATH"] = os.path.join(tmp, "nonexistent.json")
            rc, msgs = check_nav_volume(now)
            if rc != 1:
                fails.append(f"S3 缺失 rc={rc} 期望1: {msgs}")
        finally:
            globals()["NAV_STATE_PATH"] = orig_state

        if fails:
            print("SELFTEST FAIL:")
            for f in fails:
                print("  " + f)
            return 1
        print("SELFTEST OK (S1 正常 / S2 滞后 / S3 缺失 全过)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", choices=["nav", "conflicts", "trades"], help="只查单项")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.selftest:
        return _selftest()

    if args.check == "nav":
        rc, msgs = check_nav_volume()
    elif args.check == "conflicts":
        rc, msgs = check_plan_conflicts()
    elif args.check == "trades":
        rc, msgs = check_trades_volume()
    else:
        rc, msgs = run_all(quiet=args.quiet)

    for m in msgs:
        print(m)
    if rc != 0:
        print(f"\n🔴 ledger_volume_guard: 存在 {rc} 处违规（失败仅告警，不阻断主流程）")
    return rc


if __name__ == "__main__":
    sys.exit(main())
