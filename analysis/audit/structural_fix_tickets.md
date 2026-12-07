# 🎫 结构性修复工单看板

_更新: 2026-12-07 22:21 | 共享源: `data/failure_cases/structural_fix_tickets.json` | OPEN/进行中 11 / 总 11_

> 本看板由 `scripts/logic_audit_board_render.py` 从共享 JSON 全量渲染。两个生产者（error_attribution / logic_audit_guard）各自只覆盖自己那一段会造成看板互相擦除，故产物以本渲染器为准。

## §1 错误归因工单（EA，pattern_class）（5）

- **SFT-20261207-001** 🟥 `OPEN` — tier_gate / ema_obv / tier
  - RC(90d) 71 | 最近 2026-12-07T15:47 | 策略 ema_obv | 守卫 tier
- **SFT-20261207-002** 🟥 `OPEN` — tier_gate / kdj_cci / tier
  - RC(90d) 16 | 最近 2026-12-07T15:46 | 策略 kdj_cci | 守卫 tier
- **SFT-20261207-003** 🟥 `OPEN` — tier_gate / bull_trend / tier
  - RC(90d) 12 | 最近 2026-11-27T15:43 | 策略 bull_trend | 守卫 tier
- **SFT-20261207-004** 🟥 `OPEN` — tier_gate / macd / tier
  - RC(90d) 8 | 最近 2026-11-30T15:42 | 策略 macd | 守卫 tier
- **SFT-20261207-005** 🟥 `OPEN` — risk_override / macd / risk_override
  - RC(90d) 4 | 最近 2026-11-20T15:40 | 策略 macd | 守卫 risk_override

## §2 逻辑审计工单（rc_signature）（6）

- **SFT-20261207-006** 🟥 `OPEN` — ops.silent-orchestrator-misjudged-as-hang
  - RC 3 | 目标关闭 2026-12-12
  - 备注: restored from logic_audit_guard list schema during EA/schema unification 2026-12-07
- **SFT-20261207-007** 🟥 `OPEN` — exec.timeout-orphan-child.cron-longrunning
  - RC 5 | 目标关闭 2026-12-12
  - 备注: restored from logic_audit_guard list schema during EA/schema unification 2026-12-07
- **SFT-20261207-008** 🟥 `OPEN` — err.dist-io-no-timeout
  - RC 4 | 目标关闭 2026-12-12
  - 备注: restored from logic_audit_guard list schema during EA/schema unification 2026-12-07
- **SFT-20261207-009** 🟥 `OPEN` — data.none-valued-key-attr-crash
  - RC 3 | 目标关闭 2026-12-12
  - 备注: restored from logic_audit_guard list schema during EA/schema unification 2026-12-07
- **SFT-20261207-010** 🟥 `OPEN` — llm.final-response-failure.loses-context-only-work
  - RC 4 | 目标关闭 2026-12-12
  - 备注: restored from logic_audit_guard list schema during EA/schema unification 2026-12-07
- **SFT-20261207-011** 🟥 `OPEN` — plan.duplicate-detector-creation
  - RC 3 | 目标关闭 2026-12-12
  - 备注: restored from logic_audit_guard list schema during EA/schema unification 2026-12-07
