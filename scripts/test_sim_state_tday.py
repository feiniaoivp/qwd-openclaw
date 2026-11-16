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
    print(f"\n{'ALL PASS' if failed == 0 else f'{failed} FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
