# 2026-11-23 06:0x — 高危僵尸口径体检（只读）

发现 `analysis/daily/2026-11-20_intents.json` 中三条 **PENDING 卖出**（中芯国际/福耀玻璃/恒生电子，
reason=「🟡 030高风险防御：核心中军≤-3%，减仓止损」，created_at 2026-11-20T15:40~15:41）。
该口径**已退役**（11-20 起改为 directional_arb / defensive_hedge 新口径），但：

1. `analysis/auto_executor.py::load_pending_intents` 只按 `status=="PENDING"` 过滤，**无口径退役判定**；
2. 11-23 的 `arbitration_2026-11-23.json` 中，这三只仍输出 `position_mult=0.3`「减仓」→
   疑似 **由僵尸 PENDING 意向喂出来的**，而非新口径真实产出；
3. `data/trade_intents/` 目录下无 DONES/SKIPPED 落盘记录 → Cron 未消费，或消费字段缺失。

## 待确认分支

- **A. 执行器漏消费**：11-23 早盘应该按开盘价卖出 30%，但没执行 → 需查 `daily-a-share-telegram-push` / `portfolio-sim-daily` 早盘日志，确认是否遍历到该文件；
- **B. 口径 bleed 误产生**：11-23 的减仓判据走的是"读到旧 PENDING 就复写 PENDING"路径 → 应修 `load_pending_intents` 增加 `scheme_t1`/`regime_method` 字段比对，旧口径文件直接标 `EXPIRED(reason=SCHEME_RETIRED)`；
- **C. 用户需要回滚/撤单**：11-20 的「高风险防御」是当日临时拦截（`HIGH_RISK_DEFENSE` stage），而 11-23 已确认「高风险防御：否」。如果防御当日仓位已恢复、但出租单未闭环，应由用户裁决是否补卖。

## 建议

- 优先做 B：加旧口径自动过期（成本最低、阻断复现）；
- 若用户确认「不卖」，则按 C 手工刷 `status=CANCELLED` 并留 `cancel_reason`；
- 无论哪种，先确认 11-23 早盘 `trade_intents` 是否只读了 old 文件，未写入 11-23 新文件。
