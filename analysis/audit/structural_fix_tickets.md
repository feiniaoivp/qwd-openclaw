# 🎫 结构性修复工单看板

_更新: 2026-12-09 16:16 | 规则: 滚动 90d 内同签名 RC≥3 自动开票（仅 blocked_signal）_
_OPEN 15 / 总 15_

## SFT-20261207-001 — tier_gate / ema_obv / tier
- RC(90d): **80** | 最近: 2026-12-09T15:45 | 创建: 2026-12-07
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-11-05 通富微电(002156) 卖出→拦 tier
  - 证据: 2026-11-05 中信金属(601061) 卖出→拦 tier
  - 证据: 2026-11-04 通富微电(002156) 卖出→拦 tier

## SFT-20261208-003 — tier_gate / ema_obv / stale_data
- RC(90d): **21** | 最近: 2026-12-09T15:30 | 创建: 2026-12-08
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-12-08 亿纬锂能(300014) 卖出→拦 stale_data
  - 证据: 2026-12-08 巨化股份(600160) 卖出→拦 stale_data
  - 证据: 2026-12-08 中信金属(601061) 卖出→拦 stale_data

## SFT-20261207-002 — tier_gate / kdj_cci / tier
- RC(90d): **16** | 最近: 2026-12-07T15:46 | 创建: 2026-12-07
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-11-09 中芯国际(688981) 卖出→拦 tier
  - 证据: 2026-11-10 中芯国际(688981) 卖出→拦 tier
  - 证据: 2026-11-17 金力永磁(300748) 卖出→拦 tier

## SFT-20261207-003 — tier_gate / bull_trend / tier
- RC(90d): **12** | 最近: 2026-11-27T15:43 | 创建: 2026-12-07
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-11-04 亿纬锂能(300014) 卖出→拦 tier
  - 证据: 2026-11-11 亿纬锂能(300014) 卖出→拦 tier
  - 证据: 2026-11-12 亿纬锂能(300014) 卖出→拦 tier

## SFT-20261207-004 — tier_gate / macd / tier
- RC(90d): **8** | 最近: 2026-11-30T15:42 | 创建: 2026-12-07
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-11-17 中金公司(601995) 买入→拦 tier
  - 证据: 2026-11-20 科华数据(002335) 卖出→拦 tier
  - 证据: 2026-11-24 恒力石化(600346) 卖出→拦 tier

## SFT-20261207-005 — risk_override / macd / risk_override
- RC(90d): **4** | 最近: 2026-11-20T15:40 | 创建: 2026-12-07
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-11-05 长电科技(600584) 买入→拦 risk_override
  - 证据: 2026-11-05 国瓷材料(300285) 买入→拦 risk_override
  - 证据: 2026-11-05 科华数据(002335) 买入→拦 risk_override

## SFT-20261208-007 — stale_data / ema_adaptive_vol / stale_data
- RC(90d): **4** | 最近: 2026-12-08T15:15 | 创建: 2026-12-08
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-12-08 恒生电子(600570) 买入→拦 stale_data
  - 证据: 2026-12-08 恒生电子(600570) 买入→拦 stale_data
  - 证据: 2026-12-08 恒生电子(600570) 买入→拦 stale_data

## SFT-20261208-008 — stale_data / kdj_cci / stale_data
- RC(90d): **4** | 最近: 2026-12-08T15:15 | 创建: 2026-12-08
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-12-08 福莱蒽特(605566) 卖出→拦 stale_data
  - 证据: 2026-12-08 福莱蒽特(605566) 卖出→拦 stale_data
  - 证据: 2026-12-08 福莱蒽特(605566) 卖出→拦 stale_data

## SFT-20261208-009 — stale_data / ema_obv / stale_data
- RC(90d): **4** | 最近: 2026-12-08T15:15 | 创建: 2026-12-08
- 交付物: gate_script, pipeline_hook, root_cause_note
  - 证据: 2026-12-08 中联重科(000157) 卖出→拦 stale_data
  - 证据: 2026-12-08 中联重科(000157) 卖出→拦 stale_data
  - 证据: 2026-12-08 中联重科(000157) 卖出→拦 stale_data


## 逻辑审计工单（logic_audit_guard，详见 logic_audit_guard 看板）

- SFT-20261207-006 [OPEN] ops.silent-orchestrator-misjudged-as-hang RC=3
- SFT-20261207-007 [OPEN] exec.timeout-orphan-child.cron-longrunning RC=5
- SFT-20261207-008 [OPEN] err.dist-io-no-timeout RC=4
- SFT-20261207-009 [OPEN] data.none-valued-key-attr-crash RC=3
- SFT-20261207-010 [OPEN] llm.final-response-failure.loses-context-only-work RC=4
- SFT-20261207-011 [OPEN] plan.duplicate-detector-creation RC=3
