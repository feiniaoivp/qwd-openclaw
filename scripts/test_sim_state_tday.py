#!/usr/bin/env python3
"""scripts/test_sim_state_tday.py — data_source_sentry._sim_state_stale 的契约测试

2026-11-16 立：sim_state 滞后判定改按『交易日』计（自然小时>24h 在每周一/节后上午必误报，
因为写入方 portfolio-sim-daily 只在交易日 15:40 写）。
覆盖场景（构造正常路径永远走不到的边界，见 AGENTS.md 派生缓存铁律#4）：
  1. 周五 15:40 写 → 周一 15:31（交易日、写入窗口前）→ 不告警（当年 71.8h 假告警原样）
  2. 周五 15:40 写 → 周一 16:00（交易日、写入窗口后）→ 告警，滞后 1 个交易日
  3. 周四 15:40 写 → 周一 10:00 → 告警（周五的写入缺席）
  4. 周五 15:40 写 → 周六 10:00（非交易日）→ 不告警
  5. 周四 15:40 写 → 周六 10:00（非交易日，但周五交易日缺席）→ 告警（软）
  6. 日历不可用（tdays=[]）兜底：自然钟 100h → 告警；10h → 不告警
  7. 真实日历（tdays=None 走 get_trading_days）冒烟：当前真实 mtime 不应告警
用法: python3 scripts/test_sim_state_tday.py   （exit 0 全过 / exit 1 有失败）
"""
import os
import sys
from datetime import datetime, timedelta, timezone

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "scripts"), os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from data_source_sentry import _sim_state_stale  # noqa: E402

TZ = timezone(timedelta(hours=8))


def ts(y, m, d, hh, mm):
    return datetime(y, m, d, hh, mm, tzinfo=TZ).timestamp()


# 2026-11 周历事实：11-13 周五、11-14 周六、11-15 周日、11-16 周一（均为交易日/非交易日已由 SSOT 校验）
TDAYS = ["2026-11-10", "2026-11-11", "2026-11-12", "2026-11-13", "2026-11-16", "2026-11-17"]

CASES = [
    # (name, mtime_ts, now_dt, tdays, expect_stale)
    ("周五写→周一15:31 窗口前 不告警(原假告警)", ts(2026, 11, 13, 15, 40), datetime(2026, 11, 16, 15, 31, tzinfo=TZ), TDAYS, False),
    ("周五写→周一16:00 窗口后 告警1日", ts(2026, 11, 13, 15, 40), datetime(2026, 11, 16, 16, 0, tzinfo=TZ), TDAYS, True),
    ("周四写→周一10:00 告警(周五缺席)", ts(2026, 11, 12, 15, 40), datetime(2026, 11, 16, 10, 0, tzinfo=TZ), TDAYS, True),
    ("周五写→周六 非交易日 不告警", ts(2026, 11, 13, 15, 40), datetime(2026, 11, 14, 10, 0, tzinfo=TZ), TDAYS, False),
    ("周四写→周六 非交易日但周五缺席 告警", ts(2026, 11, 12, 15, 40), datetime(2026, 11, 14, 10, 0, tzinfo=TZ), TDAYS, True),
    ("周一写→周一16:00 当日已写 不告警", ts(2026, 11, 16, 15, 41), datetime(2026, 11, 16, 16, 0, tzinfo=TZ), TDAYS, False),
    ("日历空兜底 100h 告警", ts(2026, 11, 12, 10, 0), datetime(2026, 11, 16, 14, 0, tzinfo=TZ), [], True),
    ("日历空兜底 10h 不告警", ts(2026, 11, 16, 5, 0), datetime(2026, 11, 16, 15, 0, tzinfo=TZ), [], False),
]


def test_soft_alert_dedupe():
    """2026-11-17 新增：软检查告警按「状态翻转」判重，不按 detail 字面。

    事故背景：sim_state detail 里带「自然钟 {age_h:.1f}h」，30min tick 必然漂移，
    原实现 `detail != prev` 恒真 → 同一 NOT-STALE 状态每轮推一条
    「🟡 sim_state: 新鲜 (...)" 自相矛盾假告警（13:07 实测推送）。
    """
    from data_source_sentry import run_tick
    import data_source_sentry as m
    import json, tempfile, shutil

    tmpdir = tempfile.mkdtemp(prefix="sentry_dedupe_")
    orig_state, orig_probes, orig_soft = m.SENTRY_STATE, dict(m.PROBES), dict(m.SOFT_CHECKS)
    pushed = []

    def fake_push(text):
        pushed.append(text)
        return True

    orig_push = m._push_critical
    try:
        m.SENTRY_STATE = os.path.join(tmpdir, "state.json")
        m.PROBES = {"p_ok": lambda: (True, "ok")}
        # 模拟「不新鲜」软检查：detail 每轮漂移
        drift = {"n": 0}

        def chk_drift():
            drift["n"] += 1
            return False, f"⚠️ 模拟滞后 1 个交易日（探测 #{drift['n']}, 自然钟 {20 + drift['n'] * 0.5:.1f}h）"

        def chk_not_stale_drift():
            drift["n"] += 1
            return False, f"新鲜 (自然钟 {20 + drift['n'] * 0.5:.1f}h)"

        m._push_critical = fake_push
        m.SOFT_CHECKS = {"soft": chk_drift}
        m.run_tick(); m.run_tick(); m.run_tick()
        ok1 = len(pushed) == 3  # ⚠️ 类滞后：detail 每轮变化 → 每轮推送（保持原行为）

        # 独立 state 文件，避免上一段的 soft_ok_* 记忆串味
        m.SENTRY_STATE = os.path.join(tmpdir, "state2.json")
        pushed.clear(); drift["n"] = 0
        m.SOFT_CHECKS = {"soft": chk_not_stale_drift}
        m.run_tick(); m.run_tick(); m.run_tick()
        # 非 ⚠️ 文案 + 状态未翻转 → 首轮推一次，后续不重复
        ok2 = len(pushed) == 1

        print(f"{'✅' if ok1 else '❌'} ⚠️ 滞后类：detail 每轮变化逐轮推送（3 轮应 3 条）")
        print(f"{'✅' if ok2 else '❌'} 非 ⚠️ 文案+状态未翻转：只推 1 次（实际 {len(pushed)} 次）")
        return (0 if ok1 else 1) + (0 if ok2 else 1)
    finally:
        m.SENTRY_STATE = orig_state
        m.PROBES, m.SOFT_CHECKS = orig_probes, orig_soft
        m._push_critical = orig_push
        shutil.rmtree(tmpdir, ignore_errors=True)


def main():
    failed = 0
    for name, mtime, now, tdays, expect in CASES:
        stale, msg = _sim_state_stale(mtime, now, tdays=tdays)
        ok = stale == expect
        print(f"{'✅' if ok else '❌'} {name} -> stale={stale} (期望 {expect}) | {msg}")
        if not ok:
            failed += 1
    # 真实日历冒烟：tdays=None 走 get_trading_days()，当前生产 state 不应告警
    sim_state = os.path.join(WORKSPACE, "data", "portfolio_sim_state.json")
    if os.path.exists(sim_state):
        stale, msg = _sim_state_stale(os.path.getmtime(sim_state), datetime.now(), tdays=None)
        ok = not stale
        print(f"{'✅' if ok else '❌'} 真实日历冒烟(生产state) -> stale={stale} | {msg}")
        if not ok:
            failed += 1
    else:
        print("⚠️ 生产 state 文件不存在，跳过真实日历冒烟")
    failed += test_soft_alert_dedupe()
    print(f"\n{'ALL PASS' if failed == 0 else f'{failed} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
