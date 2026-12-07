# tier-gate advise 观察轨追踪台账（2026-12-07 立项，用户拍板「盯住」）

## 背景
- kdj_cci CCI>80 单独触发卖出 = 信号病根（16 案全含，T+3 净成本 +0.54）
- 已落地：策略级表(kdj_cci=advise) + ADVISE 审计留痕 + advise_signal 案型 + EMA 趋势确认对齐
- commits: 5d9f84f → 994ef4b
- 追踪状态: ~/proactivity/session-state.md [2026-12-07 19:2x]

## 每日验证清单（15:45 与 16:15 cron 后）

### 2026-12-08（新代码首跑日）
- [ ] 15:45 后：`grep -c 'ADVISE' audit/trades_audit.jsonl` 或确认金力永磁降级持有
- [ ] 16:15 后：`grep -c 'advise_signal' data/failure_cases/ledger.jsonl`
- [ ] 任一为 0 且当日 kdj_cci 有卖出信号 → 排查链路断裂

### 2026-12-09 起每交易日
- [ ] 新 advise_signal 案数（目标：滚动积累）
- [ ] strat_summary 中 tier_advise 行（n≥3 才显示）

## 判决标准（预注册，防事后归因偏倚）
- **n≥30 案评估**：kdj_cci advise sum_excess(T+3) < 0 → advise 净避损，考虑 passthrough
- **n≥30 案评估**：sum_excess(T+3) > +0.30 → advise 也是错的，回 block + 修信号触发条件
- **信号手术门**（CCI>80 需 j_cross_down 确认）：仅在判决标准触发或 n≥30 且中位 excess 显著为负时立项
- 期间不动 signal_kdj_cci 主逻辑（防过拟合）

## 已知反直觉证据（勿忘）
12 案「EMA 趋势向下」的 kdj_cci 卖出，T+3 中位 +2.32%、75% 正收益——趋势确认治不了 CCI>80 病根，
真正的判决数据来自 advise 观察轨。
