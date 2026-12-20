# 🎫 结构性修复工单看板

_更新: 2026-12-19 06:17 | 共享源: `data/failure_cases/structural_fix_tickets.json` | OPEN/进行中 7 / 总 19_

> 本看板由 `scripts/logic_audit_board_render.py` 从共享 JSON 全量渲染。两个生产者（error_attribution / logic_audit_guard）各自只覆盖自己那一段会造成看板互相擦除，故产物以本渲染器为准。

## §1 错误归因工单（EA，pattern_class）（13）

- **SFT-20261207-001** 🟥 `OPEN` — tier_gate / ema_obv / tier
  - RC(90d) 92 | 最近 2026-12-18T15:45 | 策略 ema_obv | 守卫 tier
- **SFT-20261207-002** 🟥 `OPEN` — tier_gate / kdj_cci / tier
  - RC(90d) 16 | 最近 2026-12-07T15:46 | 策略 kdj_cci | 守卫 tier
- **SFT-20261208-003** 🟥 `OPEN` — tier_gate / ema_obv / stale_data
  - RC(90d) 15 | 最近 2026-12-15T15:01 | 策略 ema_obv | 守卫 stale_data
- **SFT-20261207-003** 🟥 `OPEN` — tier_gate / bull_trend / tier
  - RC(90d) 12 | 最近 2026-11-27T15:43 | 策略 bull_trend | 守卫 tier
- **SFT-20261207-004** 🟥 `OPEN` — tier_gate / macd / tier
  - RC(90d) 11 | 最近 2026-12-18T15:00 | 策略 macd | 守卫 tier
- **SFT-20261207-005** 🟥 `OPEN` — risk_override / macd / risk_override
  - RC(90d) 4 | 最近 2026-11-20T15:40 | 策略 macd | 守卫 risk_override
- **SFT-20261218-007** 🟥 `OPEN` — tier_gate / bollinger / tier
  - RC(90d) 3 | 最近 2026-12-18T15:00 | 策略 bollinger | 守卫 tier
- **SFT-20261208-008** ✅ `CLOSED` — stale_data / kdj_cci / stale_data
  - RC(90d) 2 | 最近 2026-12-15T15:16 | 策略 kdj_cci | 守卫 stale_data
  - 备注: RC 去重后跌至 2 < 3（90 天窗口，语义键去重） → 此前开票基于台账重复落盘放大的伪 RC，自动收敛关闭
- **SFT-20261214-011** ✅ `CLOSED` — dedup_limit / macd / dedup
  - RC(90d) 2 | 最近 2026-12-14T15:45 | 策略 macd | 守卫 dedup
  - 备注: RC 去重后跌至 2 < 3（90 天窗口，语义键去重） → 此前开票基于台账重复落盘放大的伪 RC，自动收敛关闭
- **SFT-20261208-007** ✅ `CLOSED` — stale_data / ema_adaptive_vol / stale_data
  - RC(90d) 1 | 最近 2026-12-08T15:15 | 策略 ema_adaptive_vol | 守卫 stale_data
  - 备注: RC 去重后跌至 1 < 3（90 天窗口，语义键去重） → 此前开票基于台账重复落盘放大的伪 RC，自动收敛关闭
- **SFT-20261208-009** ✅ `CLOSED` — stale_data / ema_obv / stale_data
  - RC(90d) 1 | 最近 2026-12-08T15:15 | 策略 ema_obv | 守卫 stale_data
  - 备注: RC 去重后跌至 1 < 3（90 天窗口，语义键去重） → 此前开票基于台账重复落盘放大的伪 RC，自动收敛关闭
- **SFT-20261211-010** ✅ `CLOSED` — tier_gate / macd / stale_data
  - RC(90d) 1 | 最近 2026-12-11T15:46 | 策略 macd | 守卫 stale_data
  - 备注: RC 去重后跌至 1 < 3（90 天窗口，语义键去重） → 此前开票基于台账重复落盘放大的伪 RC，自动收敛关闭
- **SFT-20261215-012** ✅ `CLOSED` — stale_data / macd / stale_data
  - RC(90d) 1 | 最近 2026-12-15T15:31 | 策略 macd | 守卫 stale_data
  - 备注: RC 去重后跌至 1 < 3（90 天窗口，语义键去重） → 此前开票基于台账重复落盘放大的伪 RC，自动收敛关闭

## §2 逻辑审计工单（rc_signature）（6）

- **SFT-20261207-006** ✅ `CLOSED` — ops.silent-orchestrator-misjudged-as-hang
  - RC 3 | 目标关闭 2026-12-12
  - 备注: 已闭环：判定规则写入 AGENTS.md 并在后续所有长跑排查中沿用；该签名 last_seen=2026-10-06，距 2026-12-18 已 73 天，无复发。logic_audit_guard 钝化期判据（30 天）于本日生效，本单不再重开。
- **SFT-20261207-007** ✅ `CLOSED` — exec.timeout-orphan-child.cron-longrunning
  - RC 5 | 目标关闭 2026-12-12
  - 备注: 已闭环：AGENTS.md 规约 + cron_noop_guard.py 门禁双落地，2026-12-18 实测 exit 0；该签名 last_seen=2026-10-26，距今 53 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。
- **SFT-20261207-008** ✅ `CLOSED` — err.dist-io-no-timeout
  - RC 4 | 目标关闭 2026-12-12
  - 备注: 已闭环：net_guard + SIGALRM + EOF 感知代理 + 子进程隔离四层落地；该签名 last_seen=2026-10-18，距今 61 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。
- **SFT-20261207-009** ✅ `CLOSED` — data.none-valued-key-attr-crash
  - RC 3 | 目标关闭 2026-12-12
  - 备注: 已闭环：容错铁律写入 AGENTS.md 并在三条崩过的链路落实；该签名 last_seen=2026-10-23，距今 56 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。
- **SFT-20261207-010** ✅ `CLOSED` — llm.final-response-failure.loses-context-only-work
  - RC 4 | 目标关闭 2026-12-12
  - 备注: 已闭环：写盘纪律写入 AGENTS.md 两处并在本轮持续执行；该签名 last_seen=2026-10-28，距今 51 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。
- **SFT-20261207-011** ✅ `CLOSED` — plan.duplicate-detector-creation
  - RC 3 | 目标关闭 2026-12-12
  - 备注: 已闭环：盘点存量铁律写入 AGENTS.md；该签名 last_seen=2026-11-04，距今 44 天无复发。已由 logic_audit_guard 钝化期判据抑制重开。
