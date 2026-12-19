> **[2026-10-18 维护 · RC>=3 终态确认]** 本 Pattern-Key 共享计数条目 = ERR-20261006-PM（RC=3 跨 3 任务：weekly 09-26 / premarket 10-06 / 本条；跨 30 天内），本条为早期实证不单独计数。防治规则 TOOLS.md「🔴 长跑 pipeline 卡死判定规则」2026-10-18 复核确认在位，无新复发，终态保持 promoted。

> **[2026-10-31 每周维护 · RC≥3 家族合并终态确认]** 本轮覆盖 6 条 RC≥3 共享计数家族：
> `ops.silent-orchestrator-misjudged-as-hang`(RC=3) / `err.dist-io-no-timeout`(RC=4) / `cron.silent-noop-fake-ok`(RC=3, LEARNINGS)
> / `exec.timeout-orphan-child.cron-longrunning`(RC=3) / `data.none-valued-key-attr-crash`(RC=3) / `llm.final-response-failure.loses-context-only-work`(RC=3)。
> 逐一复核：防治规则 grep 全在位（TOOLS.md「网络调用超时铁律」L461、「长跑 pipeline 卡死判定规则」L382；AGENTS.md 配套铁律「数据源容错」L168、「cron 真健康」L182、「run 产出禁止只存在于最终回复」L218），
> 近 7 天窗口（10-25~10-31）零新复发（`openclaw cron list` 实跑 0 error job；memory 10-30/10-31 无新事故；amd-radeon 最终轮失败簇仍无确证丢稿，RC 不虚增）。
> **六条全部维持 promoted 终态，本轮零新晋升、零 RC bump。** 依 10-24 收敛规约，各条不再逐条追加重复确认注记，以本合并注记为准。
> 同日销案：`auction-signal-push` 终验观察项关闭（见 ERR-20261023-BacktestCaliberDegradedSilentPush 尾注）。
> 红线核对：`openclaw_session_sweep` 仍不在现存 cron 列表 (2026-11-01 复核) → 历史误报维持，仅 warn，未新增条目。

> **[2026-11-05 每日维护 · 新增 1 条晋升 + 家族复核]**
> ① **本轮唯一晋升**：`plan.duplicate-detector-creation`(RC=3，跨 pre_response_guard/is_trading_day/data_freshness_guard 三案，
> 30 天内) → AGENTS.md 配套铁律「**立项前先盘点存量**」（上轮运行中断致条目标 promoted 但规则本体未落盘，本轮补齐并 grep 验证在位）。
> ② RC≥3 存量家族（10-31 六条 + 本条新晋升）grep 复核防治规则全部在位；近 7 天（10-29~11-05）无同 Key 新复发，零 RC bump。
> ③ 新增条目清点：ERR-20261101-C01(RC=1 resolved)、ERR-20261104-T12AuditNeverWritten(resolved)、
> ERR-20261105-BaostockProbeOrphanSpin(孤儿家族第 3 例变体，RC=1 首证)、ERR-20261105-CommitSweptStagedIndex(RC=1) —— 均未达阈值，维持观察。
> ④ 无 pending 残留；红线核对：`openclaw_session_sweep` 不在现存 cron 列表（11-05 cron list 复核）→ 历史误报维持，仅 warn。

## [2026-12-01 每日维护 · 自查（本轮零新晋升）]
① RC≥3 存量 9 家族 grep 复核防治规则全部在位（本轮唯一新晋升「批量代码改写禁止文本正则定位」见 ERR-20261105-RuntimeMigrationSplitBrain 尾注；其余 8 家族零新复发、零 RC bump、promoted 终态维持）。
② RC=2 观察条复核零复发：cron.mcp-add-delivery-override（多例新建/改造 job 已带 add→复核 delivery 流程）、GatewayThinkingFieldFamilyContract（nvidia 模型 pin 后 cron-health-scan/error-pattern-injector 复发同签名已闭环 pin，证据 memory/2026-12-01.md）。
③ 全库 pending 残留 0；同日验证点闭合：kb_variant_merge dry-run 0 组（ERR-20261108-KBDedupeHookPrefixBlindspot 最后验证点，销案）。
④ 红线核对：`openclaw_session_sweep` 不在现存 cron 列表（12-01 cron list 85 jobs 复核）→ 历史误报维持，仅 warn，未新增条目。

## [2026-12-02 每日维护 · 自查（新晋升 1 条 + RC bump 1 条）]
① **新晋升**：`cron.inference-account-gate` RC 2→3（12-01 error-pattern-injector 复发第二案实锤，本 job 自身 pin 后首次自然 run 成功）→ AGENTS.md 配套铁律「agentTurn cron/automation 建 job 后必须显式 pin 推理账户 + cron get 复核落库」，源条 ERR-20261130-CronInferenceAccountGate 升 promoted。
② **RC bump**：`exec.timeout-orphan-child.cron-longrunning` RC 3→5（11-25/26 quant_push TimeoutExpired×2 + 12-01 news-monitor-afternoon 外层180s<内层600s 同构第三根因形态）；已修 quant_push 超时哨兵兑底（d056298）+ news_push 外层 180→600，规则并入 AGENTS.md 铁律（多层 subprocess 超时单调不减 + 超时先查落盘哨兵）。
③ ERR-20261201-FlClash 观察点闭合（0.9.5 ≥9h 零崩溃，watchdog 全绿，监控保持）；ERR-20261108-KB 去重季节性复核有效（3 周零复发，终态维持）；GatewayThinkingFieldFamilyContract 零复发保持观察。
④ 全库 pending 残留 0；stderr-sweep 新增 0 条（Triage-Outcome 样板条目与旧 resolved 条目维持原判）。
⑤ 红线核对：cron list 85 jobs，`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。
⑥ 观察轨记录（不立条，避免误报噪声）：昨 19:06 news-monitor-afternoon error 与 20:30 quant-backtest-daily error（gateway 重启中断，回测本体 183s 完成、报告已落盘、仅提醒未发）——二者已在 ②处置/②兑底范围内，ce 重置待今日自然 run。

## [2026-12-04 每日维护 · 自查（补落 12-03 丢失写盘 3 处 + 新入账 2 条）]
① **12-03 维护丢失写盘修复（llm.final-response-failure 家族第 4 实证，RC 3→4）**：12-03 06:2x 维护的 memory note 声称 3 处写盘，实际 ERRORS.md/AGENTS.md 零落盘（git log 末次 12-02 6b67a08、status clean 坐实）。本轮补齐：(a) ERR-20261112 RC 2→3 + promoted + Follow-up；(b) AGENTS.md 配套铁律「模型族 thinking 兼容修复必须一次覆盖该族全部 def」；(c) ERR-20261202-MarketContextSinaSpotParseCrash retro 条目。AGENTS.md 产出写盘纪律补「写盘后 git status/log 自证」条款。
② **新入账**：ERR-20261203-BaostockPersistentConnRecvHang（RC=2 同日跨 2 任务：universe-build 取数 + sentry tick；err.dist-io-no-timeout 家族变体——socket 级超时对已建长连接无效）。已修 5068775+8b33508（SIGALRM 硬看门狗 + net_guard 前移 import 期）；AGENTS.md 铁律补判据④ + 修正 91d005e「已闭环」表述（被 12-03 实证证伪）。
③ RC≥3 存量 10 家族 grep 复核防治规则在位；RC=2 观察条（datasource-failover / StopGatewayScriptSelfKill / late-start 等）零新复发，维持观察。Pattern-Key 查重：4 组双条目（runtime.failure / silent-orchestrator / timeout-orphan-child / datasource-failover）均为已注记共享计数，无未登记重复。
④ 全库 pending 残留 0。
⑤ 红线核对：cron list 实跑——近期失败事件 job 名全部在列（cron健康度检查 b5943dcf、blogwatcher-health dbaf7fb3、universe-build-daily 138bcb9a running、data-source-sentry ab1c8d58 ok、market-context 96ce82c1 ok=12-03 15:35 验证点通过、news-monitor 7e0dc37b ok=19:06 验证点通过）；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn。
⑥ 观察轨（不立条）：cron健康度检查 12-04 04:13/24/39 三连「job execution timed out (tool-execution-started)」（04:00 重 job 窗口疑似挤兑；00:03/04:03 计划 run 均 ok，交 08:03 自然 run 复核）；universe-build-daily 05:10 run 进行中（12-03 thinkingFormat 修复验收点，timeout 5400s）。

## [2026-12-05 每日维护 · 自查（新晋升 1 条 + 新入账 6 条）]
① **新晋升**：`data.sentry-alert-predicate-fragility` RC=3（11-16 / 11-17 / 12-04 三连，同组件 sentry 软检查告警判据、跨 3 个独立判据洞、30 天内）→ AGENTS.md 配套铁律「告警幂等/新鲜度判据改动必须带对抗性回归」，源条 ERR-20261204-SentrySoftcheckFalseRealert 升 promoted。
② **新入账 6 条**：ERR-20261204-SentrySoftcheckFalseRealert（晋升）、ERR-20261204-PrematureCommitHashClaim（llm.final-response-failure 家族相邻变体「claim-before-execution」，无丢稿不计入家族 RC，AGENTS.md 产出写盘纪律补「禁止预写 commit hash」条款）、ERR-20261204-ClashHotReloadGlobalReset（热重载副作用，AGENTS.md TG/代理节补一条）、ERR-20261204-MarketHealthProducerUnwired、ERR-20261205-ForceReloginGlobalDeclaration、ERR-20261205-DataLakeNoDataAsFailure——均 RC=1 resolved，未达阈。
③ RC≥3 存量 11 家族 grep 复核防治规则全部在位；RC=2 观察条零新复发维持观察（baostock 家族两变体 12-03/12-04 均 resolved，err.dist-io-no-timeout 家族 RC 维持 4——变体独立计数已注记）。
④ 全库 pending 残留 0（「状态: resolved」47 处 + promoted，无 pending/待审）。
⑤ 红线核对：cron list 实跑 85 jobs 全绿（无 non-ok lastStatus、无 consecutiveErrors>0）；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。12-04 17:45 data-lake-daily-incremental error（job 在列）已定性为「无新数据计失败」并修复（7e8af6f）。
⑥ 观察轨（不立条）：cron健康度检查(b5943dcf) 12-04 timeout 簇已自愈——12-05 04:03 自然 run ok/30s；结构性隐患（04:00 重 job 窗口 + timeoutSeconds=600）待用户拍板 600→1800；12-05 08:00 breadth 判决点一按 12-04 落盘口径执行（baostock 停摆期失败≠吞吐证据，判决顺延）。

## [2026-12-06 每日维护 · 自查（补录声称已并入的 3 条 + 1 条误报纠正 + 家族 RC bump 1）]
① **llm.final-response-failure 家族 RC 4→5（第 5 实证）**：12-06 两个 memory 文件（2026-12-06.md 05:00 压缩冲刷节 + 2026-12-06-weekly-retrospective.md §六）声称 close_scan 补跑教训「已并入 ERRORS」，实未落盘（grep 0 命中；git log 末次 12-05 5b9932b 坐实）——「声称写盘 ≠ 写盘」同型复发。本轮补录 3 条完成该次声称的并入；AGENTS.md 产出写盘纪律（git 自证 + 禁预写）规则已在位，无需新规则。
② **新入账 4 条**（均 RC=1）：ERR-20261206-CloseScanReplayMissingAggregates（11-27 复盘用个股反推大盘指数；补跑型 close_scan 缺大盘聚合字段，guard 已升级 ec56355）、ERR-20261205-FillUniverseAppendNoopFakeOk（cron.silent-noop-fake-ok 家族变体首立条：append-noop 把查询失败当成功，fe41531）、ERR-20261205-Watch10NavStateRollback（状态被未知写者清空，追加式审计自愈防线 3bcbc22；写者未定罪挂观察轨）、ERR-20261206-CronDbRelicMisdiagnosis（🔴 误报纠正非故障入账：8 月遗物 0 字节 cron.db/gateway.db 被误判为活动存储并定性 CRITICAL——cron list 85 jobs 在册 + openclaw.sqlite 141MB 当日活跃 + 遗物 mtime 8 月 + 三次升级重启 jobs 完好，四证推翻；memory/2026-12-06.md 已就地纠正，防「全量重注册」有害动作）。
③ RC≥3 存量 11 家族 grep 复核防治规则全部在位（12 条规则标记 OK）；Pattern-Key 查重：runtime.failure / datasource-failover 两组双条目均沿用 12-04 已注记共享计数，无未登记重复。
④ 全库 pending 残留 0。
⑤ 红线核对：cron list 实跑 85+ jobs 全 ok（无 non-ok lastStatus、无 consecutiveErrors>0）；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。
⑥ 观察轨（不立条）：watch10 NAV 回滚写者未定罪（nav_audit 对账防线已上线，若再触发即升级追凶）；cron-health-check timeoutSeconds 600→1800 待用户拍板；10 只策略变更候审待 /approve；「cron 全绿 ≠ 管道活」三起同症状异根因事件（market_health 未接线 / append-noop / NAV 回滚）已由 ledger_volume_guard（周流水线 0e2 + 每日 17:30 cron）结构性覆盖，症状家族不合并计 RC。

## [2026-12-07 每日维护 · 自查（新晋升 1 条 + 家族链 1 + 归一 2 条）]
① **新晋升**：`ops.completion-metadata-not-written-back` RC=3（12-06 同日跨 3 任务 3 面：zsh 外发草稿头「待 /approve」标注过时（原信/评论 11-05 已发出）/ proactivity-review 告警源已修但监控口径未更新 / 周一审计待批清单含已失效项；来源 memory/2026-12-06.md 22:31-22:4x 深究节）→ AGENTS.md 配套铁律新增「完成动作后必须回写触发源/清单的元数据」，源条 ERR-20261206-StalePendingMetadata 升 promoted。顺带核实：12-06 note 称该细则「已加入 SOUL 契约⑤执行细则（memory 层面）」，SOUL.md 本体 grep 0 命中——本轮以 AGENTS.md 为操作规范唯一落点补齐（SOUL ⑤「杜绝敷衍套路」语义相邻，不重复落）。
② **家族链 1**：ERR-20261207-EodSmokePollutedDaily 归入 `test.sandbox-incomplete-isolation` 家族（12-06 portfolio 落点 → 12-07 DAILY 路径+时段守卫，跨 2 任务）共享计数 RC=2，维持观察——既有 test_isolation_guard 只覆盖 portfolio_core 直调脚本，eod/smoke 类「调生产 main()」脚本不在清单，若再复发即晋升触发点（防治已部分落地：eod_summary_1207.py 时段守卫 cee91a7）。
③ **归一 2 条**：ERR-20261207-TradePlanOverwrite（新立 `llm.file-overwrite-no-bak-precheck`，RC=1，相邻 backup_guard「重写型写入必 .bak」——该规则管脚本产物，本条为交互式 write 误覆盖，暂不晋升）与 ERR-20261207-EodSmokePollutedDaily 补 Pattern-Key/RC/状态元数据行。
④ RC≥3 存量 11 家族 grep 复核防治规则全部在位（AGENTS.md 锚点 12 处；历史条目所引「TOOLS.md」实际已迁移并入 AGENTS.md 同名节）；RC=2 观察条零新复发维持观察。
⑤ 全库 pending 残留 0。
⑥ 红线核对：cron list 实跑 88 jobs——唯一 error = portfolio-sim-daily(b954c808)（job 在列，12-06 15:00 历史残留，命令链已修+手动全链 exit 0，今日 15:45 自然 run 验清零，不算新失败）；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。
⑦ 观察轨（不立条）：universe-build-daily 05:10 run 未产 build_report、05:20 自动重试已入轨（5400s 超时内，心跳 05:48 坐实进度 225/800）；breadth-verdict-check-1208 一次性观测 job 待 12-08 04:15。

## [2026-12-08 每日维护 · 自查（新晋升 1 条 + 去重合并 1 组 + 补元数据 4 条）]
① **新晋升**：`ops.intent-execution-chain-gap` RC=3（计划/意向动作零成交家族：12-06 首证（计划减仓零成交被当执行率空转，引擎无读计划通道）→ 12-07 复发（计划文件 10:49 已自行记下「两套体系混写」但未升级为门禁，次日仍按执行率验收）→ 12-08 三发（PLAN_UNCONDITIONAL 意向 PENDING 无人消费，同日续查消费时点实为 15:45 收盘后）；跨 030 计划验收 / auto_executor / portfolio-sim 调度 ≥2 任务，30 天内）→ AGENTS.md 配套铁律新增「意向/计划动作按四点链路验收」，源条 ERR-20261207-PlanNotWiredToEngine + ERR-20261208-TodayIntentsNeverConsumed + ERR-20261208-IntentsConsumeAtCloseNotOpen 共享 Pattern-Key 升 promoted。
② **去重合并 1 组**：ERR-20261206-CronStorePathMisdiagnosis（12-06 08:32 升级快照 commit 9392d52 归档）与 ERR-20261206-CronDbRelicMisdiagnosis（06:1x 维护归档）实为同日同事故两阶段（0 字节遗物误判 → 升级会话 86 job 全量重建出 35 重复 → 逐一 cron rm 清理）；统一 Pattern-Key `ops.stale-relic-misread-as-live-storage`，RC 共享 =1，独有事实并入主条「后续」节，副本改指针。顺带修正主条「有害动作未执行」的时点真值（06:1x 纠正防住当手，08:3x 跨会话未传递仍发生）。
③ **补元数据 4 条**：ERR-20261206-ShadowTablePKMergesTrades / ERR-20261207-BoardClobberedBySingleWriter / 12-08 意向双条随 ① 一并补 Pattern-Key/状态行——均 RC=1 resolved，未达阈。
④ RC≥3 存量 12 家族 grep 复核防治规则全部在位；RC=2 观察条（test.sandbox-incomplete-isolation / datasource-failover / late-start 等）零新复发维持观察。
⑤ 全库 pending 残留 0。
⑥ 红线核对：cron list 实跑——portfolio-sim-daily(b954c808) 在列且 12-08 调度修复后 lastStatus=ok（12-07 历史 error 已清零）；error-pattern-injector 本 job 在列 running；无新增「Cron: X failed」未核事件；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。

## [ERR-20260926-WBP] weekly_full_pipeline 长跑无输出

**Logged**: 2026-09-26
**Priority**: medium
**Status**: promoted (2026-10-07 → TOOLS.md「长跑 pipeline 卡死判定规则」；2026-10-09 复核确认提升生效)

### What happened The `python3 analysis/weekly_full_pipeline.py` command was executed as part of the weekly backtest pipeline cron job. The script ran for several minutes without producing any output to stdout or stderr. Attempts to poll for output returned nothing. The process was eventually killed as it appeared to be hanging.
### What to do differently
Investigate `analysis/weekly_full_pipeline.py`; check for deadlocks/infinite loops/dependency issues.

### Triage Outcome (2026-10-07)
同一模式 `ops.silent-orchestrator-misjudged-as-hang`（见 ERR-20261006-PM）：长跑 pipeline
无 stdout 输出是正常设计，非卡死。已按该模式定型处理并标记 resolved。

### Metadata
- Source: cron
- Reproducible: yes
- Pattern-Key: ops.silent-orchestrator-misjudged-as-hang
- Recurrence-Count: 3 [Promoted] (2026-10-07 → TOOLS.md「🔴 长跑 pipeline 卡死判定规则」)
> **[2026-10-24 每周维护]** 共享计数主条目（本条 + ERR-20260926-WBP，RC=3 跨 3 任务）周度终态确认：TOOLS.md 规则在位，Last-Seen 维持 2026-10-06，无新复发，promoted 终态不变。

> **[2026-10-19 每日维护 · 第2轮]** RC≥3 共享计数条目（跨 3 任务 30 天内）终态复核：TOOLS.md 规则在位（grep 确认「长跑 pipeline 卡死判定规则」章节存在），无新复发，RC 维持 3 不虚增，保持 promoted。
> **[2026-10-20 每日维护]** 第三轮终态确认：TOOLS.md L367 规则仍在位，Last-Seen 维持 2026-10-06，无新复发，promoted 终态不变。
> **[2026-10-22 每日维护]** 第四轮终态确认：TOOLS.md「长跑 pipeline 卡死判定规则」在位，RC 维持 3（跨 3 任务），Last-Seen 维持 2026-10-06，无新复发，promoted 终态不变。
> **[2026-10-23 每日维护]** 第五轮终态确认：RC≥3 且 30 天内（Last-Seen 10-06），grep 复核 TOOLS.md 规则在位；无新复发，RC 不虚增，promoted 终态不变。
> **[2026-10-24 每周维护]** 第六轮终态确认：RC 维持 3，TOOLS.md 规则 grep 在位，无新复发；每日重复终态确认收敛为每周一次。

> **[2026-10-10 维护去重]** 本条目与 ERR-20261006-PM 同 Pattern-Key `ops.silent-orchestrator-misjudged-as-hang`
> （Recurrence-Count=3 共享计数，First-Seen 2026-09-26）。已合并为一条模式，保留两条作为
> 不同任务的实证记录，不再重复计入。防治规则已落地 TOOLS.md 同名章节。
> 2026-10-18 维护复核：TOOLS.md 规则在位于位（含 pgrep -P / 缓存 mtime / timeout 估算三判据），无新复发，终态保持 promoted。

## [ERR-20260927-87V] openclaw_session_sweep
> **[2026-10-29 维护 · 同类归并声明]** 本库共 3 条 `openclaw_session_sweep` sweep 条目（本条 09-27 / ERR-20261016-C02 /
> ERR-20261025-GZY），共享 Pattern-Key `runtime.failure` 家族。它们均属**同一个 sweep-hook 误报源**（钩子在 `/new` 扫会话
> 尾部日志，把 transient/误报名当失败上报），**不计入彼此 Recurrence-Count**（误报不是真复发，虚增会污染 promote 阈值），
> 且均已按红线判定为历史误报名（2026-10-29 再次 `openclaw cron list` 复核：52 jobs 中仍无此名）。后续再入同类 sweep 条目：
> 先看 Pattern-Key 是否已在本三条内，在则仅在本声明追加日期，**不新建条目、不 bump RC**。
> **[2026-10-22 维护 · 防误报红线核对]** 本条属历史 `Cron: … failed` 类事件，已按红线跑 `openclaw cron list` 核对：`openclaw_session_sweep` **不在现存 48 个 job 列表中** → 判定为历史误报名，**不转发、不计入失败统计、不新增条目**（2026-10-18 auction-analysis-0926 教训）。

**Logged**: 2026-09-27T12:00:56.623Z
**Priority**: medium
**Status**: resolved (2026-10-01 triage)
**Area**: config

### Summary
Session-end sweep detected 5 possible errors in the previous OpenClaw session.

### Error
```
{"0":"{\"subsystem\":\"bundle-mcp\"}","1":"failed to start server \"filesystem\" (npx -y @modelcontextprotocol/server-filesystem /Users/duguke/.openclaw/workspace /Users/duguke/Projects /Users/duguke/…
{"0":"{\"subsystem\":\"plugins\"}","1":"memory-core: dreaming promotion complete (workspaces=1, candidates=4, applied=4, failed=0).","_meta":{"runtime":"node","runtimeVersion":"26.3.1","hostname":"iMa…
{"0":"{\"subsystem\":\"diagnostic\"}","1":"lane task error: lane=dreaming-narrative:dreaming-narrative-light-3bf1d8270dc7 durationMs=20650 error=\"FailoverError: LLM request timed out.\"","_meta":{"ru…
{"0":"{\"subsystem\":\"diagnostic\"}","1":"lane task error: lane=session:agent:main:dreaming-narrative-light-3bf1d8270dc7 durationMs=20651 error=\"FailoverError: LLM request timed out.\"","_meta":{"ru…
{"0":"{\"subsystem\":\"model-fallback/decision\"}","1":{"event":"model_fallback_decision","tags":["error_handling","model_fallback","candidate_failed"],"runId":"[REDACTED-BLOB]","sessionId":"2375fcd7-…
```

### Context
- Detected by the self-improvement hook on `/new` (OpenClaw has no per-tool-call hook, so errors are swept from the session transcript at session end)
- Session key: agent:main:dashboard:13366f89-5df4-4c3b-89bb-3acce3bd152f
- Session transcript: /Users/duguke/.openclaw/agents/main/sessions/53c98e54-8e8b-48c9-a8f0-ab2de9968a40.jsonl
- Excerpts are truncated and redacted; check the transcript for full context

### Suggested Fix
Triage this entry: if the error was real and non-obvious, keep it and fill in the fix; otherwise mark it resolved or delete it. Before keeping it, grep for its Pattern-Key(s) and fold recurrences into the existing entry (bump Recurrence-Count) instead of duplicating.

### Triage Outcome (2026-10-01)
已分诊关闭：① filesystem MCP 启动失败为**一次性事件**——本会话 filesystem 工具全程正常可用，
`openclaw mcp doctor --probe` 实测 filesystem/tradingwizard 双 ok，无复现；② dreaming-narrative
LLM timeout 为模型侧瞬时故障，非代码问题。无需行动。

### Metadata
- Source: openclaw-error-sweep
- Reproducible: unknown
- Pattern-Key: runtime.error
- Pattern-Key: runtime.failure

---

## [ERR-20261002-BSL] quant-backtest-daily: baostock 登录失败导致推送中断

**Logged**: 2026-10-02 20:30 (Asia/Shanghai)
**Priority**: high
**Status**: resolved (2026-10-07 triage: 修复+端到端跑通, 同一模式 See Also ERR-20261005-ZL)

### Summary
cron `quant-backtest-daily` 运行 `analysis/quant_push.py` 报
`❌ 回测结果 JSON 解析失败: substring not found`。

### Root cause
- baostock 登录在协议握手阶段被重置（TCP 可连通 39.98.161.20:10030，但 `Connection reset by peer`，error_code=10002007），疑似服务端抖动。
- `backtest_strategies.py::main()` 把 `ensure_login()` 失败当作致命错误直接 early-return（exit 0），stdout 里没有 `=====BACKTEST_RESULT=====` 块 → quant_push 解析失败。
- 放大因素：每次失败登录耗时 ~60s 且无负缓存，DataRouter 逐股重试导致整体拖死。
- 当天新浪(hq.sinajs.cn)与 akshare(东财)实测可用，降级链本可工作。

### Fix applied (2026-10-02)
1. `backtest_strategies.py`: baostock 登录失败不再中止，降级 akshare/新浪 继续；`fetch_index_data` 增加 akshare `stock_zh_index_daily` 兜底。
2. `bs_session.py`: 登录失败加 5 分钟负缓存冷却 (`_LOGIN_FAIL_COOLDOWN=300`)，避免每次查询重复 ~60s 失败登录。

### What to do differently
- 回测/数据管道中「主源登录失败」应视为降级信号而非致命错误；只有全链路失败才中止。
- 若明晚仍失败：检查本机 Clash TUN 是否干扰 baostock 长连接（机器上有 ~/.config/clash）。
**Pattern-Key**: data.datasource-failover
- See Also: ERR-20261005-ZL (data.datasource-failover same pattern, zhonglian task)
- Recurrence-Count: 2（与 ERR-20261005-ZL 共享计数，跨 quant-backtest / zhonglian-monitor 两任务；10-19 维护去重标注，勿逐条把 2 当本条独立复发次数）
- First-Seen: 2026-10-02
- Last-Seen: 2026-10-05

### Follow-up (same evening)
第一轮修复后 quant_push 内层 `subprocess timeout=600` 又超时（akshare 降级链更慢）。
已提高到 1800s；随后端到端跑通，Telegram 推送成功 (ok=True)。

---

## [ERR-20261005-ZL] zhonglian-monitor-morning: 新浪 SSL 握手失败导致数据获取异常

**Logged**: 2026-10-05 09:00 (Asia/Shanghai)
**Priority**: medium
**Status**: resolved (2026-10-06 triage)

### Summary
cron `zhonglian-monitor-morning-cmd` 运行 `analysis/zhonglian_monitor.py` 时，akshare 拉取 `stock.finance.sina.com.cn` 的成交额接口报
`SSL: SSLV3_ALERT_HANDSHAKE_FAILURE sslv3 alert handshake failure`，随后进程在长时间重试后被超时 SIGKILL，未产出简报。

### Root cause
- 新浪接口 TLS 握手被拒（Max retries exceeded），疑似数据源瞬时故障或本机代理 (Clash) 干扰；与 ERR-20261002-BSL 中「主源失败应降级而非致命」同类模式。
- 脚本异常处理只 print 一个 error JSON 后 main() 即结束第一段，但实际进程仍卡在后续重试/挂起直到被杀。

### What to do differently
- 对新浪/东财等多数据源配置降级链（primary 失败换 backup），主源握手失败应快速失败并切换。
- 考虑给该 cron 加重试或在脚本内 catch 后改用本地缓存数据出一份简报。

### Resolution (2026-10-06)
- **Resolved**: 2026-10-06 (triage)
- **Notes**: 根因与 ERR-20261002-BSL 同类——主数据源（新浪/东财）瞬时故障导致脚本未走降级链而挂起。
  修复模式已由 ERR-20261002-BSL 落实：`backtest_strategies.py` 主源失败降级 akshare/新浪，`bs_session.py` 增加负缓存冷却。
  本任务（zhonglian_monitor.py）需同样接入降级链，已归入统一模式 `data.datasource-failover`。
  本历史故障为数据源抖动（非代码缺陷），按同类已定型处理，标记 resolved。

### Follow-up Closure (2026-10-11 复核)
skill 周期性复核发现遗留待办「zhonglian_monitor.py 接入降级链」一直未落地（3 个活跃 cron
早/午/收盘仍每日跑该脚本，单源无降级）。已闭环：接入多源降级链
（新浪akshare → 东财akshare手→股换算 → baostock，pd.to_numeric coerce 容错），
端到端实测通过（data_date 2026-10-09, price 6.04），commit 500dfda。
**Pattern-Key**: data.datasource-failover
- See Also: ERR-20261002-BSL (data.datasource-failover same pattern, quant-backtest task)
- Recurrence-Count: 2（与 ERR-20261002-BSL 共享计数，同模式跨任务；10-19 维护去重标注）
- First-Seen: 2026-10-02
- Last-Seen: 2026-10-05

> **[2026-10-19 每日维护]** `data.datasource-failover` 两条目为同模式共享计数（RC=2 < 3，跨 2 任务，30 天窗口内），未达 promote 阈值；修复已全部在位（backtest_strategies 降级链 + bs_session 负缓存 + zhonglian_monitor 三源降级 commit 500dfda），维持 resolved + 观察。若第三次复发（任一主源失败且降级链被绕过）则 bump 至 3 并评估提升。
> **[2026-10-21 每日维护]** 第四轮复核：Last-Seen 维持 2026-10-05，无新复发，RC 维持 2；修复三连（降级链/负缓存/三源降级）无绕过证据，终态不变。

---

## [ERR-20261006-PM] premarket-pipeline 被误判"卡死"而误杀两次

**Logged**: 2026-10-06 06:10 (Asia/Shanghai)
**Priority**: medium
**Status**: promoted (2026-10-07 → TOOLS.md「🔴 长跑 pipeline 卡死判定规则」；事故本身 2026-10-06 第三次运行成功已 resolved，2026-10-13 维护统一 Status 为 promoted)
**Area**: ops/misjudgment

### Summary
cron `daily-premarket-analysis-cmd` 运行 `analysis/premarket_pipeline.py`。前两次尝试中，我看到 process poll 长时间无输出，误判为进程卡死，先后 kill 了两次（gentle-ember、lucky-cedar），并在错误时机用 `pkill`/`kill -9` 杀掉了仍在正常运行的 python 子进程。

### Root cause
- premarket_pipeline.py 是**静默编排器**：5 个阶段全部通过 `subprocess.run(capture_output=True)` 运行，stdout 被捕获不透传，只有**全部阶段跑完后**才一次性 `print(final_report)`。运行期间零输出是**正常设计**，不是卡死。
- 阶段总耗时（scan ~214s + dual ~69s + news + audit + agent 降级跳过 ≈ 10-13 分钟）远超我当时的耐心阈值。
- 期间我错误地用了 `pkill -f`/`kill -9` 直接杀 python 进程，破坏了正在跑的任务。

### Fix applied
第三次以 background 方式启动，另起一个 `while kill -0 <pid>; do sleep 5; done` 监听进程等退出码；期间用 `ps -o ppid/etime` + `ls data/pipeline_cache/*.json` 的 mtime 变化来观测各阶段进展（scan_last.json/dual_last.json 更新说明阶段在推进），耐心等待直至 `PIPELINE_EXITED`。最终退出码 0，报告 `analysis/daily/2026-10-06_premarket_report.md` 生成，Telegram 推送成功（无 push_alert 文件）。

### What to do differently
- 判断长跑 pipeline 是否卡死，不要只看 stdout：应检查 ①子进程树 `pgrep -P <pid>` 是否有活跃子阶段脚本 ②产出缓存文件 mtime 是否在更新 ③对照各阶段 timeout 配置估算总时长（本 pipeline 最坏情况 ~20+ 分钟）。
- 永远不要对疑似卡死的长跑任务直接 `kill -9`，先确认阶段进展。
- 静默编排器（capture_output 模式）"无输出"是常态，需按预期总时长耐心等待。
**Promoted**: TOOLS.md (2026-10-07)「🔴 长跑 pipeline 卡死判定规则」/ 2026-10-09 复核确认生效
**Pattern-Key**: ops.silent-orchestrator-misjudged-as-hang
- See Also: LEARNINGS 2026-09-29 cron.silent-noop-fake-ok (同主题：表面状态不可信,需看真实执行); ERR-20260926-WBP (same pattern)
- Recurrence-Count: 3 [Promoted] (2026-10-07 → TOOLS.md「🔴 长跑 pipeline 卡死判定规则」)

## ERR-20261008-ModelGarbledOutput
**Date**: 2026-10-08 18:18
**Priority**: high
**Status**: resolved (2026-10-09 triage: 两处根因均已定型并提升至 AGENTS.md)
**Area**: runtime/model
**What Happened**: 长任务（关注池35只全量扫描）后台跑时，主模型 GLM-5.3-Flash 在 visible reply 输出完全乱码（中英日混杂、无关字符墙），用户质问"你这写的是什么啊"。同轮脚本自身也崩（第4只票 baostock 返回含空字符串 `''`，`astype(float)` 直接 ValueError）。
**Root Cause**: ①模型级输出退化（GLM-5.3-Flash 此前已因 26s 超时被排除，本轮又乱码——免费快速模型长任务不可靠的又一实证）；②baostock 停牌/缺失日返回空字符串而非 NaN，需 `pd.to_numeric(errors='coerce')` 容错。
**Pattern-Key**: model.free-quick-garbled-longtask; data.empty-string-float
**Fix**: 模型乱码无法会话内自修，只能换模型/重试；脚本修复=to_numeric coerce + dropna 后重跑，35/35 全成。
**See Also**: MEMORY 2026-10-01 模型发坏条目（Vision-Exp 参数多包层）

### Resolution (2026-10-09 triage)
- **Resolved**: 2026-10-09
- **Notes**: ①`data.empty-string-float` 已修复（pd.to_numeric(errors='coerce')+dropna，35/35 跑通）并提升为 AGENTS.md
  “配套铁律 数据源返回类型必须容错”；②`model.free-quick-garbled-longtask` 为模型侧退化，防治规则已提升为
  AGENTS.md“配套铁律 免费快速模型不许跑长任务”。两条根因均已固化，本条目关闭。
**Promoted**: AGENTS.md (2026-10-09, 配套铁律 ×2)
**Recurrence-Count**: 1
**First-Seen**: 2026-10-08
**Last-Seen**: 2026-10-08

## ERR-20261009-AuctionLateStartEmptySnapshot
**Date**: 2026-10-09 09:25
**Priority**: high
**Status**: resolved (2026-10-11 triage: 修复已提交并实测验证；2026-10-13 复核项清零，彻底销账)
**Area**: analysis/auction_feed
**What Happened**: cron 09:25 触发 `analysis/auction_feed.py`，产出 0/27 空快照（新浪0+pytdx0），exit 1。与 10-08 空快照假 ok 同一类事故。
**Root Cause**: 脚本设计为"09:15 前启动、持续轮询、09:25:05 快照"，但 cron 在 09:25:00 才拉起。启动耗时（import + pytdx TCP 连接，含连不通的 180.153.18.170 超时）使实际进入循环时已 ≥09:25:05。`sina_loop` 与 pytdx `run_loop` 的首个循环检查立即命中"硬截止"分支并 break，**从未抓取过一次** → merged_snapshot 为空。新浪源本身完全正常（手动 fetch_batch 27/27）。
**Fix**: 两个循环的硬截止分支增加"晚启动兜底"：若尚未抓取过，则在 break 前强制抓取一次当前行情（sina `late_start_fetch_done` 标志 + pytdx `fetched_once` 标志），保证即使晚启动也至少落一次真实快照。已通过隔离模拟验证新浪路径 27/27。
**Pattern-Key**: analysis.late-start-cutoff-before-first-fetch
**See Also**: cron.silent-noop-fake-ok（空快照=未抓取一次的假 ok）；ERR-20261008-AuctionEmptySnapshot 已并为本条目同一 Pattern-Key（旧ID不单独存在）
**Recurrence-Count**: 2
**First-Seen**: 2026-10-08
**Last-Seen**: 2026-10-09

### Resolution (2026-10-11 triage)
- **Resolved**: 2026-10-11（self-improving 每日维护分诊）
- **Notes**: 兜底修复已提交 commit `344c790`（晚启动强制首抓，sina `late_start_fetch_done` + pytdx `fetched_once`）；
  实测验证：`data/auction/2026-10-09_9_25.json`（17KB 真实快照，非空）+ `decision_2026-10-09.json` 正常产出。
  10-10/10-11 为周末非交易日，无快照属预期，不是复现。Recurrence-Count 修正为 2（10-08、10-09 两次事故已并入本条目）。
  下周一（10-12）盘前可顺手复核一次 09:25 快照非空即可彻底销账。

### Maintenance (2026-10-12 每日维护)
- 复核项移交：10-12（周一）09:25 盘后，后续维护（或任何盘后会话）需确认 `data/auction/2026-10-12_9_25.json` 非空（>1KB 为真实快照）→ 非空则本条彻底销账；空/缺则视为复现，bump Recurrence-Count 至 3 并重查晚启动兜底（cron add 在维护 job 中被 restricted，改为手动跟进项）。
- Pattern-Key `analysis.late-start-cutoff-before-first-fetch` RC=2 < 3，暂不提升，继续观察。

### Maintenance (2026-10-13 每日维护) — 彻底销账 ✅
- 实测复核：`data/auction/2026-10-12_9_25.json` = 17,230 字节，count=27 真实快照（`snapshot_time 09:25:00`，含中联重科等全池行情），`decision_2026-10-12.json` 同步产出 → 晚启动兜底（commit `344c790`）在真实 cron 09:25 拉起场景下验证有效，**无复现**。
- Recurrence-Count 维持 2（10-08/10-09 两次事故），10-12 为验证通过非新事故，不虚增。
- 本条目复核项清零，彻底销账；Pattern-Key RC=2 < 3 继续观察，若再复现则触发 promote 评估。

### Maintenance (2026-10-14 每日维护) — 持续无复现
- 顺延复核：`data/auction/2026-10-13_9_25.json` = 17,249 字节，count=27 真实快照（`snapshot_time 09:25:00`），`decision_2026-10-13.json` 同步产出（10-13 为交易日，is_trading_day=True）→ 连续第 2 个交易日正常，晚启动兜底持续有效。
- Validation 维持 verified；RC 维持 2 不虚增。若后续再复现（RC→3，跨 10-08/10-09 与复现日 ≥2 任务）再触发 promote 评估。

### Maintenance (2026-10-15 每日维护) — 持续无复现
- 顺延复核：`data/auction/2026-10-14_9_25.json` = 17,221 字节，count=27 真实快照（`snapshot_time 09:25:00`），`decision_2026-10-14.json` 09:26 同步产出 → 连续第 3 个交易日正常，晚启动兜底持续有效。
- Validation 维持 verified；RC 维持 2 不虚增。promote 触发条件不变：再复现（RC→3）才评估，否则本条目保持「已销账、持续观察」状态。

### Maintenance (2026-10-16 每日维护) — 持续无复现
- 顺延复核：`data/auction/2026-10-15_9_25.json` = 17,269 字节，count=27 真实快照（`snapshot_time 09:25:00`），`decision_2026-10-15.json` 09:31 同步产出 → 连续第 4 个交易日正常，晚启动兜底持续有效。
- Validation 维持 verified；RC 维持 2 不虚增。RC≥3 三模式（silent-orchestrator / cron.silent-noop / 无新增）复核均保持 promoted；`data.datasource-failover` 两条目为同模式跨任务共享计数（RC=2 <3，已去重标注），继续观察。

### Maintenance (2026-10-17 每日维护) — 持续无复现
- 顺延复核：`data/auction/2026-10-16_9_25.json` = 17,232 字节，count=27 真实快照（`snapshot_time 09:25:00`），`decision_2026-10-16.json` 09:26 同步产出（10-16 为交易日，is_trading_day=True）→ 连续第 5 个交易日正常，晚启动兜底（commit `344c790`）持续有效。
- Validation 维持 verified；RC 维持 2 不虚增。promote 触发条件不变：再复现（RC→3）才评估。
- 全库终态：RC≥3 的 `ops.silent-orchestrator-misjudged-as-hang`（TOOLS.md）与 `cron.silent-noop-fake-ok`（AGENTS.md）均已 promoted，防治规则在各自目标文件中确认在位；本周无新模式达 promote 阈值（RC=2 的 datasource-failover / late-start / gate-path-window-mismatch 均维持观察）。ERRORS.md 无 pending 残留（10-16 sweep 条目已当日分诊 resolved）。

### Maintenance (2026-10-18 每日维护) — 持续无复现（第 6 个交易日）
- 顺延复核：`data/auction/2026-10-16_9_25.json` = 17,232 字节、`snapshot_time 09:25:00`、`count=27`（脚本实测读出），`decision_2026-10-16.json` 09:26 同步产出 → 连续第 5 个交易日正常（10-14/15/16 三份快照均 27/27 全量）。
- 10-17 为周六非交易日，无快照属预期；因此本次可核对的最新交易日仍为 10-16，无新证据。
- Validation 维持 verified；RC 维持 2 不虚增。promote 触发条件不变：再复现（RC→3）才评估。

### Maintenance (2026-10-19 每日维护) — 无新交易日证据
- `data/auction/` 最新仍为 10-16（17,232 B / count=27，ls 实测）；10-17（六）/10-18（日）非交易日，无快照属预期。下一核对点：10-19（周一）09:25 快照非空则连续第 6 交易日。
- Validation 维持 verified；RC 维持 2 不虚增；promote 触发条件不变（再复现 RC→3 才评估）。

### Maintenance (2026-10-21 每日维护) — 持续无复现（连续第 7、8 个交易日）
- 顺延复核：`data/auction/2026-10-19_9_25.json`（17,238 B）与 `2026-10-20_9_25.json`（17,225 B）均 `snapshot_time 09:25:00`、`count=27` 真实快照（python 实测读出）→ 晚启动兜底连续第 7、8 个交易日有效。
- Validation 维持 verified；RC 维持 2 不虚增；promote 触发条件不变（再复现 RC→3 才评估）。每日顺延复核可止于本条目，除非再出现空快照。

## ERR-20261009-QuantPushDetachedOutputLost
**Date**: 2026-10-09
**Priority**: high
**Status**: promoted (2026-10-10 → AGENTS.md「🧠 教训固化原则 · 配套铁律」cron 长任务产出落盘/孤儿进程防护)
**Error**: quant_push.py launched via exec was SIGKILLed at ~300s (exec timeout), and its child backtest_strategies.py was orphaned (reparented to init, kept running). No stdout captured → JSON summary lost; report file still written but Telegram push never fired.
**Root cause**: quant_push.py uses subprocess.run(capture_output=True); killing the parent kills the pipe consumer, but the child survived because the exec kill didn't cascade to the process group. Meanwhile a well-intentioned "restart with logging" created a SECOND parallel run (duplicate compute).
**Resolution**: Let the surviving original run finish (~13min total, 20:30→20:43); report analysis/backtest/2026-10-09.md written; Telegram push lost (stdout unrecoverable, avoided duplicate re-push).
**Prevention**:
1. For this cron, do NOT use short-timeout exec + relaunch. Launch directly with `nohup ... > logs/quant_push_YYYYMMDD.log 2>&1 &` so output survives regardless of exec lifecycle.
2. Before relaunching, ALWAYS `pgrep -f quant_push.py` — SIGKILL on the parent does not necessarily kill the child backtest run.
3. Consider adding stdout tee-to-log inside quant_push.py so the JSON block is always persisted.
**Pattern-Key**: exec.timeout-orphan-child.cron-longrunning
**Recurrence-Count**: 5（共享计数：10-09 quant_push / 10-19 同 cron 复发 / 10-26 PPO-CCI 复扫 / 11-25+11-26 quant_push TimeoutExpired×2 / 12-01 news-monitor-afternoon 外层 180s<内层 600s 同构；跨 quant-backtest、ppo-cci-rescan、news-monitor-afternoon 三任务，30 天窗口内；2026-12-02 维护 bump）
**First-Seen**: 2026-10-09
**Last-Seen**: 2026-12-01
**Promoted**: AGENTS.md「🧠 教训固化原则 · 配套铁律」(2026-10-10, Source: .learnings/ERRORS.md#ERR-20261009-QuantPushDetachedOutputLost)

### Follow-up (2026-12-02 每日维护) — 超时分层的根因补齐 + 双修复落地（RC 3→5 bump）
- 11-25/11-26 quant_push.py 两连败（cron runs 逐日坐实）：内层 backtest 降级链慢于 1800s → wrapper `TimeoutExpired` **裸 traceback 退出**，而 `logs/backtest_run_YYYYMMDD.log` 里常已含完整 `=====BACKTEST_RESULT=====`——推送本可 salvage，与 10-19「落盘防御救回推送」同构但无兜底代码。同族新变体：**cron news-monitor-afternoon（7e0dc37b）12-01 19:06**：`news_push.py` 外层 `timeout=180` < 内层 `news_monitor.py` 允许的 600s → 内层慢时外层先炸（run trace 坐实 TimeoutExpired @180s）。「同一脚本链条、外层超时 < 内层预算」是此前条目未点名的第三种根因形态。
- 已修（commit d056298，fault-injection 两分支实测通过）：quant_push.py 超时后检查落盘日志哨兵，完整则照常推送、不完整才红告警——不再因 wrapper 超时直接丢推送。news_push.py 外层 180→600（对齐内层预算，12-01 19:06 自然 run 为验证点）。
- 规约补强（并入既有 AGENTS.md 铁律，不另立）：**同一脚本链内多层 subprocess 超时必须单调不减（外层 ≥ 内层）**，改动任何一层预算前先 grep 另一层；wrapper 超时 ≠ 任务失败，先查落盘哨兵再定性。

### Maintenance (2026-10-27 每日维护) — RC 2→3 升格促发条件命中，规则已在前位
- 10-26 PPO/CCI 复扫第三次命中同模式（见 ERR-20261026-PpocciExecTimeoutOrphan，共享计数）：exec timeout=300 前台跑 → 父死子孤儿。与前两次的区别：本次落盘+孤儿处置规约当场执行（detached 重跑 ~1min 完成），零损失。
- 复发的不是「无规则」而是「长任务判定阈值靠拍脑袋」：AGENTS.md 铁律已补一句最小必要规则（exec 短超时只留给确定秒级调用；降级链耗时按最坏腿×票数估）；门禁层面不新增（AGENTS.md 铁律 + cron_noop_guard 已覆盖产物侧）。终态保持 promoted。

### Follow-up (2026-10-19) — 同模式复发，但落盘防御生效 ✅
- 复发经过：同 cron 仍被以 `exec timeout:300` 短超时启动，wrapper `quant_push.py` 于 300s 被杀（lucky-zephyr failed 5m9s），子进程 `backtest_strategies.py` 再次成孤儿继续跑完（20:30→20:5x，~26min，36 票 x10 策略）。
- 与 10-09 的关键区别：**10-09 落的盘防御奏效** —— quant_push.py 已把子进程 stdout 重定向到 `logs/backtest_run_YYYYMMDD.log`，JSON 摘要完整保留在磁盘；孤儿跑完后从日志提取 JSON 手动 `send_with_retry` 推送成功（message_id 3244），零数据损失。
- 本次未违反规则 #2：cron 二次投递到达时先 `ps aux | grep` 确认无存活回测进程（孤儿已完成）才做恢复处理，**未产生重复实例/重复推送**。
- 仍违反规则 #1：未用 `nohup ... > logs/... 2>&1 &` 直启。下次该 cron 触发必须按 AGENTS.md 铁律 nohup 直启、exec 不带 timeout。
- Recurrence-Count 1 → 2；Last-Seen 2026-10-19。RC=2 < 3，规则已 promoted 维持终态，继续观察；若第三次复发（且落盘防御也失效导致推送丢失）则 bump 3 并复核提升。

### Maintenance
- Claim: 长任务 cron/脚本产出必须落盘日志(`nohup ... > logs/xxx.log 2>&1 &`)，不依赖 exec stdio；重跑前 `pgrep -f` 防孤儿重复实例。
- Scope: 本 workspace 长跑脚本 + cron 任务。
- Authority: quant_push.py `subprocess.run(capture_output=True)` 实测行为。
- Decay: reality / medium
- Revalidate: 新增/改造长跑任务启动方式时。
- Validation: verified（已有防御原则，quant_push.py 已改为 stdout 落盘 logs/）。
- Evidence: 2026-10-09 SIGKILL 父进程后子进程被 init 收养、stdout 丢失、Telegram 推送丢失。
- Disposition: retain/externalize — 已提升为 AGENTS.md 铁律，以后改启动方式即可。
- Guidance: AGENTS.md「🧠 教训固化原则 · 配套铁律」。

## [ERR-20261010-GPWD] weekly_full_pipeline 步骤 0d 固定 today 路径导致门禁误报

**Logged**: 2026-10-10
**Priority**: medium
**Status**: resolved (2026-10-11 triage: 修复已验证并提交 691061b)
**Area**: ops/gate

### What happened
周六 06:00 跑周报流水线时 `verify_market_data.py --report ../analysis/daily/{today}_dual.md` 恒失败（"报告文件不存在"），10-03、10-10 两轮连续误报。

### Root cause
当天 dual 日报尚未生成（06:00 早于盘后扫描），而门禁意图是验证"最新已生成日报"；路径写死 today 属于窗口错配。

### Fix applied
改为 glob 取 `analysis/daily/*_dual.md` 最新一份传入；无 dual 文件时才回退 today 路径（此时报错合理）。10-09 dual 实测通过门禁；修复提交 691061b（此前停留在未提交工作区，triage 时补交）。

### What to do differently
给"最新产物"类门禁传路径前先取实际最新文件（glob 排序取末位），别按运行日期硬拼——运行日 ≠ 产物日。

**Pattern-Key**: ops.gate-path-window-mismatch
- Recurrence-Count: 2
- First-Seen: 2026-10-03
- Last-Seen: 2026-10-10

### Maintenance
- Claim: "验证最新产物"的门禁必须用 glob 取实际最新文件，不得用运行日期硬拼路径。
- Scope: 本 workspace 所有带 --report/--file 参数的门禁脚本（verify_market_data.py 等）。
- Authority: `analysis/weekly_full_pipeline.py` L139-141 修复实现 + 10-09 dual 实测通过。
- Decay: reality / slow
- Revalidate: 新增/改造产物型门禁时检查路径来源。
- Validation: verified (2026-10-11, commit 691061b)。
- Evidence: 10-03/10-10 两轮同因误报 → glob 修复后 10-09 dual 通过门禁。
- Disposition: retain — 已修复提交，模式留存供新增门禁时复用。
- Guidance: 暂无（单模式首次定型，暂不提升）。

### Resolution
- **Resolved**: 2026-10-11T05:40:00+08:00
- **Commit/PR**: 691061b
- **Notes**: glob 取最新 dual + today 兜底；两轮误报根因同一（运行日与产物日错配），Recurrence-Count 记 2。

## [ERR-20261016-C02] openclaw_session_sweep
> **[2026-10-22 维护 · 防误报红线核对]** 同上：`openclaw_session_sweep` job 名不存在于现存 cron 列表 → 历史误报，仅告警不转写。

**Logged**: 2026-10-16T12:33:47.429Z
**Priority**: medium
**Status**: resolved
**Area**: config

### Summary
Session-end sweep detected 1 possible error in the previous OpenClaw session.

### Error
```
Error: Unknown option: --count. Run with --help for usage.
```

### Context
- Detected by the self-improvement hook on `/new` (OpenClaw has no per-tool-call hook, so errors are swept from the session transcript at session end)
- Session key: agent:main:explicit:model-run-79c396a0-c0bb-4353-8d68-eb3269dbf828
- Session transcript: /Users/duguke/.openclaw/agents/main/sessions/86618f62-8707-45be-b68d-7cb501ae8402.jsonl
- Excerpts are truncated and redacted; check the transcript for full context

### Suggested Fix
Triage this entry: if the error was real and non-obvious, keep it and fill in the fix; otherwise mark it resolved or delete it. Before keeping it, grep for its Pattern-Key(s) and fold recurrences into the existing entry (bump Recurrence-Count) instead of duplicating.

### Pattern
跨工具参数混淆：把内置 `web_search`（Brave）的 `--count` 参数当成了 `prismfy-search` CLI 的 flag。
实际命令（transcript 复原）：`~/.prismfy/bin/prismfy-search "A股 10月15日 大跌 原因 上证指数" --engine brave --count 6` → `Unknown option: --count`，该会话 2 次 Prismfy 查询全灭，消息面引用回退本地新闻归档（回退已显式声明，合规）。

### Validation
- 实测 `~/.prismfy/bin/prismfy-search --help`：有效 flag 仅 `--engine/--engines/--time/--domain/--page/--lang/--quota/--raw`，确无 `--count`。

### Disposition
- retain — 真实、非显然、可复用；已固化到 TOOLS.md Prismfy 节 + `~/self-improving/domains/prismfy-search.md`。

### Resolution
- **Resolved**: 2026-10-16T21:19:00+08:00
- **Commit/PR**: N/A（文档/自提升层，无代码变更）
- **Notes**: SOP：条数控制用 `--raw` 出 JSON 自行截取；报 Unknown option 先 `--help` 对照再重试，不要直接放弃搜索（balanced 模式下 Prismfy 是强制首选，直接回退=合规缺口）。

### Metadata
- Source: openclaw-error-sweep
- Reproducible: yes
- Pattern-Key: prismfy.cli-flag-mismatch

---

## ERR-20261017-C01 cron MCP add 忽略 delivery:none 落库成 announce（10-06 教训新变体）

### Summary
- **Date**: 2026-10-17T10:00:00+08:00
- **Component**: cron MCP tool (action=add) — daily-evening-brief-push 新建
- **Error**: 调用 add 时显式传 `delivery={"mode":"none"}`，响应体却返回 `"delivery": {"mode": "announce"}`（无 channel/to）。若不修正，每次运行本体成功后 announce 无目标报错 → job 被误标 error（同 10-06 6/6 全灭事故同根因）。

### Resolution
- **Resolved**: 2026-10-17T10:00:00+08:00
- **Fix**: add 后立即用 update（完整 UUID）重写 `delivery={"mode":"none"}`，response 复核为 none 才算建好。
- **Notes**: 规约升级：**agentTurn/脚本自推型 job 的「add→复核 delivery==none→不符即 update」是三步固定动作**，不能假设 add 参数会原样落库。与 MEMORY.md [2026-10-06]（cron edit --command 隐式改 announce）同族，第二处入口确认。

### Metadata
- Source: manual-session
- Reproducible: yes
- Pattern-Key: cron.mcp-add-delivery-override
- Recurrence-Count: 2（10-06/10-17 两处入口同根因；10-17 当日 add→复核失败为同一次事故的两面，不重复计入）
- First-Seen: 2026-10-06
- Last-Seen: 2026-10-17

### Promotion (2026-10-18 每日维护)
- 触发：同 Key 跨 2 个任务（10-06 edit 入口 / 10-17 add 入口）、30 天窗口内；RC=2 但同一根因连开两处入口，按「最小必要防治」提前提升（与 research.json-int-str-keys 同批），避免第三次入口才补。
- **Status**: promoted → TOOLS.md「🔴 cron job 创建/修改交付口径」（2026-10-18）
- Source: .learnings/ERRORS.md#ERR-20261017-C01

---

## ERR-20261017-C02 json int 键序列化后恒为 str——同日两连坑

### Summary
- **Date**: 2026-10-17T16:0x
- **Component**: rsi30_event_study / dual_signal_event_study 两研究脚本
- **Error**: dict 用 int 键 (HORIZONS=(1,5,10)) 建统计表，json.dump 后键变 "1"/"5"；读取/打印处混用 int 与 str 键 → 统计全 None（rsi 研究）与 KeyError 崩溃（dual 研究，且崩在写盘前的 excess 循环导致 5 分钟数据白跑）。

### Resolution
- **Resolved**: 2026-10-17T16:0x
- **Notes**: 规约：①研究脚本统计表键一律 str(h) 从建表起统一；②大计算主结果先落盘再打印摘要（dual 研究已改：json.dump 前移）。同类坑当日两发，int/str 键不匹配是 pandas/json 研究脚本高频事故。

### Metadata
- Source: manual-session
- Reproducible: yes
- Pattern-Key: research.json-int-str-keys
- Recurrence-Count: 2（同日 rsi30_event_study 统计全 None + dual_signal_event_study KeyError 崩溃，两处独立脚本）
- First-Seen: 2026-10-17
- Last-Seen: 2026-10-17

### Promotion (2026-10-18 每日维护)
- 触发：同 Key 同日两发、30 天窗口内（RC=2，本轮按「同 Key 合并计数」批次纳入；未达 3 但已非一次性，按最小必要规则提升）。
- **Status**: promoted → AGENTS.md「配套铁律 · 研究脚本 JSON 键统一 str + 主结果先落盘」（2026-10-18）
- Source: .learnings/ERRORS.md#ERR-20261017-C02

## ERR-20261018-C01a RiskGuard.refresh 裸网络无超时 → 回测进程永久 sock_read 挂死（第3次同类）
> ⚠️ **ID 消歧（2026-10-22 维护）**：本条目原 ID `ERR-20261018-C01` 与同日 `ERR-20261018-C01（刷新脚本标志位反转）` 撞号。
> 本条目为**网络超时类**，现加后缀 `a` 号；旧引用 `#ERR-20261018-C01` 在 AGENTS.md 指代标志位反转条（C01b），歧义已解除。历史正文不改。
- 现象: cluster_window_ab 两次于逐日循环中 CPU~0%、无产出；/usr/bin/sample 坐实 SSL sock_read。
- 根因: FatalRiskDetector 的 akshare 涨停池/龙虎榜调用无 timeout；net_guard 虽被 import 但进程级默认值未在该链路安装前就已建连/或依赖库自带无限等待。
- 修复: portfolio_core.RiskGuard.refresh() 刷新体包 network_timeout_guard(15)，超时降级旧缓存+可见告警（commit fc625ed）。
-  lesson: 入口脚本装 net_guard ≠ 全链路免疫；**任何被回测/循环调用的风控刷新必须自带超时**。

### Metadata
- Source: cron/manual-session（cluster_window_ab 回测任务）
- Reproducible: yes
- Pattern-Key: err.dist-io-no-timeout（2026-10-19 维护定 key；此前无 key 导致跨任务复发不可计数）
- Recurrence-Count: 5 [Promoted] (2026-11-10 → TOOLS.md「🔴 网络调用超时铁律」；2026-12-13 bump 第 5 实证 12-12 akshare 指数拉取无超时挂死，规则已在位)
- First-Seen: 2026-09-17
- Last-Seen: 2026-12-12
- Status: promoted (2026-10-19 → TOOLS.md「🔴 网络调用超时铁律」)
- Promoted: TOOLS.md「🔴 网络调用超时铁律」(2026-10-19, Source: .learnings/ERRORS.md#err.dist-io-no-timeout)
- Maintenance (2026-10-23 每日维护): RC=4 ≥3、Last-Seen 10-18 在 30 天窗口内；grep 复核 TOOLS.md「网络调用超时铁律」在位，无新复发，promoted 终态不变。
- Maintenance (2026-10-24 每周维护): RC 维持 4，Last-Seen 维持 2026-10-18，TOOLS.md 铁律 grep 在位，无新复发，promoted 终态不变。注意：10-23 quant-backtest 窗口内 baostock/akshare 瞬态失败属已降级故障（ERR-20261023-BacktestCaliberDegradedSilentPush，已盖戳修复），非无超时挂死，不计入本 RC。
- Maintenance (2026-12-13 每日维护): RC 4→5（第 5 实证 2026-12-12：universe_weekly_refresh.py 步骤1 akshare `index_stock_cons_csindex` 拉 zz1000 间歇挂死 >120s、原代码无单步超时 → 整脚本卡死 log 0 字节被外部杀；修复=SIGALRM `fetch_index` 60s 硬超时（backup .bak-20261212-akshare-hang）+ 4b8b6df 分段预算+串行无并行）。规则已在位（AGENTS.md 铁律判据④），不重复晋升；验收点 12-19 06:00 cron 自然 run。
- See Also: memory/dreaming/daily-report-2026-09-17.md（sock_recv 挂起 → net_guard 立项）；
  memory/dreaming/daily-report-2026-09-30.md（baostock 常驻会话先于护栏建连，遗留未治）；
  ERR-20261002-BSL（baostock 登录 ~60s 无负缓存，同类无超时放大因素）

### Promotion (2026-10-19 每日维护；2026-10-20 维护复核 TOOLS.md L446 铁律在位，Last-Seen 维持 10-18，终态不变)
- 触发：同根因跨 ≥4 个任务（09-17 net_guard 立项 / 09-29 baostock 常驻会话 / 10-02 回测登录 / 10-18 RiskGuard），30 天窗口内，RC=4 ≥ 3，且此前无防治规则落在 TOOLS.md/AGENTS.md（护栏只有代码，没有行为规则）。
- 验证：`analysis/portfolio_core.py:668-672` 修复在位；`grep -rl net_guard analysis scripts` = 80 文件已接线，但 09-30 遗留项（bs_session 旧连接先于护栏）仍未闭环 → 规则强调「函数体内自带超时」而非仅入口接线。
- 写入：TOOLS.md「🔴 网络调用超时铁律」三条判据（函数体内护栏 / 超时必降级可见 / sample 诊断）。
- 复核（10-19 第 2 轮维护）：TOOLS.md「🔴 网络调用超时铁律」在位（grep 确认章节存在），RC=4 跨 4 任务共享计数为终态，无新复发，保持 promoted。

## ERR-20261018-C02 三臂 A/B 结果逐字节相同 = 门禁不在执行路径的信号
- cluster cap 三臂（prod/roll/off）回测权益/交易完全相同 → run_backtest 主循环不含簇拦截（只在 run_portfolio_scan）。
- lesson: 做门禁 A/B 前先 grep 门禁代码是否真的在被打分的执行路径里（`grep -c cluster portfolio_executor.py` 一条命令即可提前发现，浪费了 ~15 分钟回测）。

### Metadata (2026-10-19 维护补全)
- Source: manual-session（cluster_window_ab 三臂 A/B）
- Reproducible: yes
- Pattern-Key: research.gate-not-in-exec-path
- Recurrence-Count: 2
- First-Seen: 2026-10-18
- Last-Seen: 2026-10-18
- Status: resolved（2026-10-18 当日定位 actuator 路径，非代码缺陷）
- Disposition: retain — 可复用排查启发式，但 RC=2 < 3，暂不提升；若再遇到一次 A/B 空结果则复核提升。

## ERR-20261018-C01b: 刷新脚本标志位反转导致 41 个基准池 CSV 被截断为 1 行（已自愈）

> ⚠️ **ID 冲突（2026-10-19 维护）**：本条目与 ERR-20261018-C01（RiskGuard 挂死）同日同号。历史保留不改名，
> 引用请用 Pattern-Key `data.rewrite-script-flag-inversion`；后续同一事件一律挂此 key。
- **经过**: 写 scripts/refresh_stock_data.py 时，todo 元组第 5 位语义是「是否标准格式(std)」，循环里却当成「是否重建(rebuild)」用 → 标准文件走了全量重写分支，且 start=last 只拉到 1 行 → 41 个 CSV 被截成单行。
- **发现**: 写后自检只跑了 compile/grep '***'，没做语义走查；首跑输出「✅ 41」当时未核对行数，直到第二批 11 个失败才回查。
- **修复**: ①标志位改正；②桩文件自愈规则（<30 行全量重建）；③重写前 .bak_refresh 备份 + 行数防倒退检查（新行数 < 旧行数且旧≥30 → 拒绝写盘）。全部 41 文件已从 baostock 重建（2025-06-30 起，净效果：陈旧 10-08 → 新鲜 10-16）。
- **教训**: ①「重写型」数据脚本必须有写前备份+行数防倒退检查，这是第三个必配防线（前两个: compile 检查、静默 except）；②首跑的「成功」必须抽样核对产物形态（行数/日期范围），不能只看退出码——本轮 41 个 ✅ 全是假成功；③元组多字段传参时用命名元组/dataclass，位置语义最易反转。

### Metadata (2026-10-19 维护补全)
- Source: simplify-and-harden（数据债治理任务）
- Reproducible: yes
- Pattern-Key: data.rewrite-script-flag-inversion
- Recurrence-Count: 1
- First-Seen: 2026-10-18
- Last-Seen: 2026-10-18
- Status: resolved（2026-10-18 自愈：标志位改正 + 桩自愈 + .bak_refresh + 行数防倒退，commit 24e7230）
- Validation: verified — 2026-10-19 实测 `/Users/duguke/stock_data/*.csv` 53 个文件、**0 个 < 30 行**，最新 mtime 10-18 22:12（900925 为已知跳过项）。
- Promoted: AGENTS.md「配套铁律 · 全量/快速双模式 quick 写独立文件 + 重写型脚本备份/行数防倒退」(2026-10-19)
- 附注：教训①③属单次事件、样本 1，未单独提升；提升的是「首跑 ✅ 必须抽样核对产物形态」这一可复用门禁习惯。

## ERR-20261018-C03 三因素门控「缺数据→中性 50」把 fail-open 做成「缺数据必放行」，且 `except: pass` 再兜一层
- **现象**：`three_factor_helper.ResonanceGate.check_buy` 在情绪/基本面取数失败时按 50 计；`W=(0.45,0.30,0.25)`、`BUY_LINE=60` → 技术=90（调用方强买信号）时 `90*.45+50*.30+50*.25=68` 已过线。情绪低到 20 分也仍 60.5 放行。更糟：`portfolio_core.execute_trade` 里 `try: ResonanceGate().check_buy(...) except Exception: pass` —— 门控自身抛错时**直接放行**，形成第二层 fail-open。
- **根因**：把「数据缺失」映射成「中性分」参与加权，等价于给缺失项发及格分；阈值 60 又低于「三分之二中性」的组合分。**缺失 ≠ 中性**，是 `picks` 隐性 5.0 填充同款病（10-08 已立契约修复，门控这一路漏网）。
- **规约**：①多因子门控里缺失维必须以 `None` 传播，由判定层显式选择 fail-open/fail-closed 并在 reason 留痕，禁止在取数层塞默认分；②门控调用处禁止 `except: pass`，异常必须降级为「不确定 → 记录 + 按配置策略」③改门控阈值前先做「缺数据分布」实测，否则永远测不出拦截率。
- **状态**：已量化（矩阵实测见 `<会话日志>`），修复方案待用户拍板（情绪维度可能已退化，见同日观察）。

### Metadata (2026-10-19 维护补全)
- Source: manual-session（三因素门控审计）
- Reproducible: yes
- Pattern-Key: gate.fail-open-missing-as-neutral
- Recurrence-Count: 1
- First-Seen: 2026-10-18
- Last-Seen: 2026-10-18
- Status: promoted (2026-10-19 → AGENTS.md「配套铁律 · 缺失维 None 传播 / 门控禁 except:pass」)
- Validation: verified — `analysis/three_factor_helper.py:50/69-72` 已改为 `score=None` 传播 + `GATE_MISSING_POLICY`（默认 fail_closed）；`analysis/portfolio_core.py:882-885` 已去 `except: pass`，改 `GATE_ERROR_POLICY`（默认 blocked），commit f470472。
- 注：RC=1 但属「安全级 fail-open 缺陷」，按最小必要防治即时提升（与 10-18 安全类条目同口径）；
  同日观察到的「情绪维度可能退化」为独立待验证假设，不并入本规则。
- Maintenance (2026-10-29 每日维护): 正文「修复方案待用户拍板」为 10-18 会话旧表述——Validation 已坐实修复落地（f470472，None 传播 + GATE_MISSING_POLICY/GATE_ERROR_POLICY），本条修复侧终态；仅「情绪维度退化」假设仍挂观察（独立事项，不阻塞本条）。

## ERR-20261018-C04 多臂对照各配"自然基准" → 基准口径差冒充实验效应，结论自动反转
**日期**: 2026-10-18
**场景**: gap 成本重放（理想臂 close(T) 买入 vs 现实臂 open(T+1) 买入）。
**错误做法**: 给每条臂配它"最自然"的基准 —— A 臂用 `close(T)→close(T+6)` 全池等权，
B 臂用 `close(T)→open(T+1)` 全池等权。两条基准**持有期完全不同**（6 天 vs 隔夜），
基准均值本身差 **0.918pp**。
**症状（关键）**: 输出「执行成本 −0.22%（实盘吃亏）」但「现实臂超额 +1.27% > 理想臂 +0.58%」——
两个结论方向相反，却各自都带显著 CI，**看起来完全合理**，极易被当结论采信。
**定位**: 单独统计两条基准的均值 → 差 0.918pp 恰好等于两臂超额差，锁定是基准口径而非实验效应。
**修复**:
1. 两臂共用**同一基准**（持有区间与两臂完全一致：`open(T+1)→close(T+1+HOLD)`）；
2. 加**恒等自检** `max|(exB−exA)−cost| ≈ 0`，超 0.005pp 直接 exit 3 拒绝出结论。
**通用规则**: 多臂/多策略对照，**所有臂必须减同一个基准**。臂间差只能来自被控变量，
不能来自基准定义。对照实验必须写一个恒等式自检，用数学关系锁死口径，而不是靠人工核对。

### Metadata (2026-10-19 维护补全)
- Source: manual-session（gap 成本重放）
- Reproducible: yes
- Pattern-Key: research.benchmark-basis-mismatch
- Recurrence-Count: 1
- First-Seen: 2026-10-18
- Last-Seen: 2026-10-18
- Status: promoted (2026-10-19 → AGENTS.md「配套铁律 · 多臂共用同一基准 + 恒等自检」)
- Validation: verified — `scripts/gap_cost_replay.py:156/241` 同基准实现 + 恒等式自检（不过 exit 3）在位；报告 `analysis/research/2026-10-18_gap_cost_replay.md:28/84`。
- 注：RC=1，属「结论方向会自动反转」的高危实验口径缺陷，按最小必要即时提升。

## ERR-20261018-C05 缓存文件"无条件命中 + 无刷新方"= 派生指标会带着新价格用旧状态静默失效

**现象**: chip 第 5 维复活后接进生产，三个读写点全是 `if os.path.exists(): return`
（`fetch_chip_input` / `main()` / `load_chip_metrics` 只取 `iloc[-1]`），且 cron 里
没有任何 chip 刷新任务。当时数据是新的（刚补过），所以实测"一切正常"。

**为什么危险**: `cost_bias = close(T) / avg_cost(T0) - 1` 是一个**跨时间相减**的量。
缓存冻结后分子用今天的价、分母用冻结日的成本：
- 上行行情 → cost_bias 被系统性推高 → `−0.20` 深度折价档**永不触发** → 加分项失效
- 下行行情 → 批量误判"深度折价" → 加分项**错误触发**

两种都是**静默**的：不报错、分数看起来合理、维度覆盖率仍是 36/36。
比"数据缺失"危险得多——缺失会被 `valid_dims` 暴露，静默错误不会。

**修复**:
1. 新增 `analysis/chip_freshness.py` 纯逻辑判定（滞后按**交易日**，基准取价格缓存
   最新日而非 `date.today()`，否则节假日会误判陈旧）
2. 滞后 > CRITICAL(10) 交易日 → 该维返回 `None` + 可见告警（复用「缺失不填充」纪律）
3. `refresh_metrics(--refresh)` 增量刷新接周流水线 0s，契约门禁接 0t

**截断测试揭出的第二层缺陷**: 首版同步判据是「chip 最后日 >= 价格最后日」。
把两者**一起**截到 10-09 时该条件恒真 → 36/36 全 skip，永远不追。
**只有构造"两边同时落后"这种对抗性场景才会暴露**——正常路径下它是绿的。
修正：同步判据必须同时对齐「全市场行情基准日」（跨票最新日期）。

**通用规则**:
1. **凡是"派生指标缓存 + 无条件命中"的组合，必须同时回答两个问题**：谁负责刷新？
   怎么判定过期？缺任一个 = 定时炸弹。接线当天数据是新的不算验证。
2. **陈旧度基准要用"同体系最后成功拉到的行情日"，不能用 `date.today()`**。
3. **同步判据不能只做两两比较**（A>=B），必须引入**绝对参照**（A>=市场基准），
   否则两者一起退化时恒真。
4. 契约测试要构造「两边同时落后」这类**正常路径永远走不到**的场景。

**产物**: `analysis/chip_freshness.py`、`scripts/chip_freshness_test.py`（17 项）、
周流水线 0s/0t、commit f940370

### Maintenance (2026-10-19 每日维护)
- 复核：防治规则 TOOLS.md「🔴 派生指标缓存铁律」四条在位；产物 `analysis/chip_freshness.py`、`scripts/chip_freshness_test.py` 均在位（10-18 更新）。
- Pattern-Key 本文件仅此一处，无跨文件重复；RC 维持 2 不虚增（10-19 无新复发）。
- Validation 维持 verified；终态保持 promoted。

### Metadata (2026-10-20 每日维护补全)
- Source: manual-session（chip 第 5 维接线复核）
- Reproducible: yes
- Pattern-Key: data.derived-cache-unconditional-hit（2026-10-20 维护定 key，消除无 key 盲区）
- Recurrence-Count: 2（10-18 发现 + 同日截断测试揭出第二层同步判据缺陷，两处独立读写点实证；10-19/10-20 无新复发不虚增）
- First-Seen: 2026-10-18
- Last-Seen: 2026-10-18
- Status: promoted (2026-10-19 → TOOLS.md「🔴 派生指标缓存铁律」；2026-10-20 维护 grep 确认规则四条 + chip_freshness 三产物在位)

## ERR-20261018-C06 门控阈值标定用「代理分」= 把变量的维度当常量、常量的维度当变量

**现象**: GATE_BUY_LINE=55 的标定（10-18 f470472）用 `tech×0.45 + 50×0.55` 代理分，
理由是"情绪/基本面历史实值不可回放"。但读生产源码后发现方向性错误：
  * 生产三处 `check_buy(sym)` 都不传 `tech_score` → tech 硬编码 90（**常量**）
  * fund/sent 才是**变量**（0~100），代理分却用 50 顶替了它们
→ 旧研究测的"区分度"来自技术三档（60/75/90），而真实门控的驱动因子（fund+sent）
被压成常量，**测错了维度**。

**修复**: 真实口径重建 `buy_score = 90×0.45 + fund×0.30 + sent×0.25`：
  * 基本面历史 data/research_fund_history.json（36只×504报告期，防前视 pub<=T）
  * 情绪 = 关注池自算上涨占比（非全市场，有局限）
结论: 唯一显著分界在 50（<50 档 −3.43% 显著负超额），55 无统计支撑（只拦 3%，
且 50~55 档 +0.75% 被误杀）。

**通用规则**:
1. **标定任何阈值前，必须先读生产源码确认每个因子的真实身份（变量 vs 常量）**，
   不能凭"接口名/文档印象"假设。代理分/近似分的**方向**错了，结论必然反。
2. 代理分要显式回答：哪些维度被压成常量、哪些被当成变量——**常量维度会掩盖真实区分度**。
3. 阈值标定要做**分年稳健性**（本次发现 2024 主导、2025/2026 反转为正）+
   **随机基准对照**（未超自然命中率）才能判断"有区分度"是否真实。

**产物**: scripts/gate_threshold_study_v2.py / scripts/fund_history_builder.py /
data/research_fund_history.json / analysis/research/2026-10-18_gate_threshold_study_v2.{md,json}

### Metadata (2026-10-19 维护补全)
- Source: manual-session（门控阈值标定 v2）
- Reproducible: yes
- Pattern-Key: research.proxy-score-dimensional-swap
- Recurrence-Count: 1
- First-Seen: 2026-10-18
- Last-Seen: 2026-10-18
- Status: promoted (2026-10-19 → AGENTS.md「配套铁律 · 标定前确认因子是变量还是常量」)
- Validation: verified — 真实口径重建脚本 `scripts/gate_threshold_study_v2.py` 与 `scripts/fund_history_builder.py` 在位；结论「55 线无统计支撑、唯一显著分界 50」已入库（commit 9db0cb8/21b3846）。
- 注：RC=1，与 ERR-20261018-C03 同属「门控因子语义」类，合并为一条贯穿规则写入 AGENTS.md（一条规则覆盖两处根因，避免重复纠偏）。

## ERR-20261018-C07 --quick 冒烟测试覆盖全量数据产物（相同库内数据债）

**现象**: `fund_history_builder.py --quick`（开发验算，只建 5 只）和全量（36 只）写同一个
`data/research_fund_history.json`。冒烟测试跑 --quick 时**覆盖了刚跑完的 36 只全量产物**，
导致提交到 git 的是 5 只的残缺版（+3100 行差异，下一 commit 才发现补回）。

**为什么危险**: 这种"quick 覆盖全量"是**静默**的——文件存在、JSON 合法、键名正确，
只是内容从 36 只缩到 5 只。下游 `gate_threshold_study_v2` 若此刻跑，31 只票 fund=None，
会被「缺失不填充」纪律静默降级成 None 传播，标定结论偏移且无任何报错。

**修复**: quick 模式改写独立文件 `*.quick.json`（`fund_history_builder` / `market_breadth_builder`
两个都改了），全量产物永不被 quick 覆盖。

**通用规则**: 任何「全量/快速」双模式的构建脚本，quick 必须写**不同文件名**，不能靠
"用完就删"或"记得别跑 quick"这种约定——约定必然被违反（本次就是冒烟测试忘了）。

**产物**: scripts/fund_history_builder.py / scripts/market_breadth_builder.py 的 QUICK 分支写独立文件

### Metadata (2026-10-19 维护补全)
- Source: manual-session（fund/tier 数据构建）
- Reproducible: yes
- Pattern-Key: data.quick-mode-overwrites-full
- Recurrence-Count: 1
- First-Seen: 2026-10-18
- Last-Seen: 2026-10-18
- Status: promoted (2026-10-19 → AGENTS.md「配套铁律 · quick 写独立文件名」)
- Validation: verified — `scripts/fund_history_builder.py:50` / `scripts/market_breadth_builder.py:48` 均写 `*.quick.json`。
- 注：RC=1，与同日 CSV 截断事故（`data.rewrite-script-flag-inversion`）同属「重写型数据脚本静默破坏产物」家族，合并为一条铁律提升。

## ERR-20261019-C01 pre_response_guard 的 PE/PB 子串误报（技术报告被拦成市场数据违规）

**现象**: 04:1x 用 `scripts/pre_response_guard.py --stdin` 自检 dreaming 日报，报 **16 条违规**，
逐条看全是 `pe 数值:` 形式的空关键词命中（上下文是 `update` / `spec` / `type_percent` / `patch`），
真实市场数据引用 **0 条**；同一文本里唯一真实的一条（国联先例「量比 0.52」）确实该拦且已补来源。
修完 PE 误报后，该报告才正确 exit 0。

**根因**: `MARKET_KEYWORDS` 里的 `r'PE'` / `r'PB'` 用 `re.IGNORECASE` + 无词边界子串匹配
→ `up**pe**r` / `s**pe**c` / `ty**pe**` 全部命中，且 `NUMBER_PATTERN` 会把 80 字符内的任意数字抓来配对。
2026-10-07 修过「单位组捕获」同类 bug，但没意识到短 ASCII 缩写本身会撞普通英文词。

**修复** (scripts/pre_response_guard.py): PE/PB 从 `MARKET_KEYWORDS` 移出，单独用 `r'\bPE\b'` / `r'\bPB\b'`
+ **区分大小写**（flags=0）匹配；中文关键词保持 IGNORECASE。

**通用规则**: 往「关键词正则列表」里加**短 ASCII 缩写**（PE/PB/AI/ROE 等）必须同时加词边界 + 区分大小写，
否则在中文技术文档里会被普通英文单词大量误命中；**门禁误报比漏报更危险——它会训练人绕过门禁**。

**验证**: 8 例自测全过（有来源放行 / `spec_update` 放行 / 裸成交额拦 / 裸 PE 拦 / 带来源 PE 放行 / 裸量比拦 / 无市场词放行）。

### Metadata (2026-10-19 维护补全)
- Source: manual-session（dreaming 日报自检）
- Reproducible: yes
- Pattern-Key: guard.short-ascii-substring-false-positive
- Recurrence-Count: 1
- First-Seen: 2026-10-19
- Last-Seen: 2026-10-19
- Status: resolved（2026-10-19 当日修复 + 8 例自测）
- Disposition: retain — 可复用提示（门禁误报比漏报更危险），RC=1 < 3，暂不提升；若再出现「门禁刷屏式误报」则复核。

## ERR-20261020-BP brief-push 消息 782 字符超 700 上限（发送前未做长度校验）
- **现象**（2026-10-20 22:40 premarket-news-format 推送，成功 message_id=3301）：全消息 782 字符 > 700 上限，发送前未做字符数校验，靠超限硬发。
- **规约**：推送前必须 `len(text) <= 700` 校验再 send；超限按优先级压缩（先删对垒第 3 只票，再裁背景段），禁止裸发超限消息。

### Metadata (2026-10-21 每日维护登记)
- Source: cron 运行备注（ERRORS.md 末尾游离记录，本次维护登记为正式条目）
- Reproducible: yes
- Pattern-Key: err.push-length-no-precheck
- Recurrence-Count: 1
- First-Seen: 2026-10-20
- Last-Seen: 2026-10-20
- Status: resolved（当日推送实际成功送达，属规范缺口非故障；RC=1 < 3 暂不提升，若再超限则复核）

## ERR-20261021-PremarketAgentTurnNoop
**Date**: 2026-10-21
**Priority**: high
**现象**: `daily-premarket-analysis-cmd`（agentTurn，model=nvidia/nemotron-3-ultra）10-21 06:00 run 记 **ok（23.2s）**，但当日 `2026-10-21_premarket_report.md` 与 `run_20261021_*.json` 双缺。transcript（5cae8518）坐实：模型 read 完 `premarket_pipeline.py` 后回复「需要我做什么？」即结束，**从未执行命令**。**【10-21 21:4x 纠错（证据重核）】** 初稿曾称「10-17（周五交易日）同样双缺」——错误：10-17 为**周六非交易日**（job schedule `0 6 * * 1-5` 周末不跑；weekly-backtest 周六 job 同日 06:00 正常运行可互证），不构成空转证据。确证空转 = **10-21 一次**（RC=1）。随附观察：`zhonglian-monitor-morning-cmd`（同款 nemotron）本地流水 49 次中 4 次「ok 且时长 <35% 中位」（12.6~18.2s vs 中位 55.7s）疑似空转但无法回溯确证；周六 weekly-backtest-pipeline 6.2min 短时长经产物核对（validation 06:04 + adaptive_params 06:01 + backtest 报告 06:01 全在）为健康，销案。当日 06:40 一次性验证 job 虽正确诊断缺失，但自身 model-call 超时（600s、finalStatus=error、assistantTexts 空）且 `deleteAfterRun` 自删，结论未送达——验证网自身也是脆弱 agentTurn，且失败后无痕消失。
**修复**: ① `scripts/cron_health_check.py` 新增产物存在性检查 `missing_products()`（交易日 06:45 后须有当日 premarket_report、19:00 后须有当日 dual；should_alert 冷却去重；selftest 15 例全过）——接入既有 4h 一次的 cron-health-check 自然运行（三层防线第 2/3 层）；② 结构性修法（agentTurn→command 模式）已执行（10-21 21:29 用户批准）：`openclaw cron edit 87c6b7f9... --command "cd /Users/duguke/.openclaw/workspace && python3 analysis/premarket_pipeline.py" --no-deliver --timeout 1800000`，edit response 复核 payload.kind=command / delivery.mode=none（未被隐式改写）/ timeoutSeconds=1800（ms 自动换算，与原 agentTurn 对齐）/ schedule+enabled 零副作用；pipeline 无 argparse 旗标故无 dry-run，明晨 06:00 首个自然 run 为收口验证点（missing_products 06:45 兑底）。
**规约**: **status=ok ≠ 产物存在**。命令型 cron 的唯一可靠健康判据是产物在盘，不是 run 状态、不是时长（23s 说废话与 20min 实干都「合理」）。确定性命令优先 `--command` 直跑（LLM-in-the-loop 仅用于真正需要智能的环节）。一次性验证 job（deleteAfterRun）不得作为生产产物的唯一防线：超时即静默且自删无痕。
### Metadata (2026-10-21 manual-session 登记)
- Source: manual-session（webchat 深究轮；transcript 取证 5cae8518 / a50ba956）
- Reproducible: yes
- Pattern-Key: cron.agentturn-noop-product-missing（同族 cron.silent-noop-fake-ok 第三变体）
- Recurrence-Count: 1（确证 10-21；zhonglian-morning 4 次短时长可疑未计入）
- First-Seen: 2026-10-21
- Last-Seen: 2026-10-21
- Status: resolved（2026-10-22 06:0x 验收通过 ✅）：①`premarket_pipeline.py` 06:00:00 触发、06:01:24 产出 `analysis/daily/2026-10-22_premarket_report.md`（12KB）+ `data/agent_runs/run_20261022_060123.json` + pipeline_cache 四产物（scan/dual/audit/agent），即「产物在盘」判据满足；②首轮实测 `cron get` 的 state 一度残留昨日 agentTurn 的 `ok/23197ms` + agent 口吻 summary（agent 25s 说废话 vs command 1.4min 实干，`lastDurationMs` 一字未变 → 状态字段滞后于真实执行，**再次印证「状态不可信、只有产物可信」**）；③durationMs 在长跑命令模式下存在滞后显示，健康判定一律以产物 mtime 为准。本条终态。

## ERR-20261021-DailyNoteSelfDestruct
**Date**: 2026-10-21
**Priority**: high
**现象**: 19:46:48 一次性验证岗（04f400ef，会话 868398a8）向 memory/2026-10-21.md 补写记忆，写入本身成功；但同一 python 脚本的校验表达式 `print('memory updated ok, *** count:', open(p,'w') and open(p).read().count('***'))` 里 `open(p,'w')` 被求值 → **文件被截断成 0 字节**，`.read()` 读到空串、`count('***')=0`，脚本仍打印 "memory updated ok"。当日全文（dreaming 修复全程 + 傍晚链核对等 6 节）丢失，20:5x 由会话 d0700d43 从 transcript 碎片（18:47 全文快照 + 18:58 diff + 19:46:31 尾部 + 被毁前 append 块）逐字重建。波及：当晚 03:00 light 层当日原料。
**修复**: 日记已重建；promotion_guard 同轮发现「冻结事件假活」语义失真已修（skip 条件扩展 minRecallCount≥999999 硬闸变体）。
**规约**: **验证表达式严禁求值带副作用的写模式调用**。`'w'` 模式 open 只准出现在赋值/with 语句；写后校验必须只读（`len(open(p).read())` / `wc -c` 复核字节数）；「写→验」两步必须用两个独立语句/命令，禁止把校验塞进表达式链。与 10-09 脱敏坑同族：验证手段自身可以成为新的故障注入点（本条 = cron.silent-noop-fake-ok 第四变体：操作报 ok 但效果为毁）。
### Metadata (2026-10-21 manual-session 登记)
- Source: manual-session（webchat 深究轮；transcript 取证 868398a8 / d0700d43）
- Reproducible: yes
- Pattern-Key: ops.verify-expression-destructive-side-effect（同族 cron.silent-noop-fake-ok 第四变体）
- Recurrence-Count: 1
- First-Seen: 2026-10-21
- Last-Seen: 2026-10-21
- Status: resolved（当日重建 + 规约入 MEMORY.md；若再出现「验证/清理动作毁数据」升级三层防线）

## ERR-20261022-HeartbeatFinalTurnIdleTimeout
**Date**: 2026-10-22
**Priority**: high
**现象**: 20:52:05-20:57:38 心跳 run（cdee04a4，isolatedSession+lightContext 首跑）把 3 个任务检查全部执行，且首个工具调用即为 state 回写做准备（`cat memory/heartbeat-state.json; date +%s`），但**最终回复轮 LLM idle timeout (120s)**（amd-radeon/Qwen3.8-Flash-Next，output 2708 tokens 含 1943 reasoning 全部丢弃，`aborted:true idleTimedOut:true`）→ fallback 链 DeepSeek-V4-Flash→MiMo-V2.6-Flash→deepseek-chat 返回裸 `HEARTBEAT_OK`（5 tokens）→ 计划中的 state 回写从未执行。且 taskState 按 `startedAt=20:52:02` 标记完成（源码坐实：marking 在回复路径完成时写 startedAt 值）→ **失败 run 消耗了整个任务周期**。
**修复**: HEARTBEAT.md 新增 `state-bookkeeping` 首位任务（60m，"本 run 第一动作立即执行" + os.replace 原子写），standing rules 记录「回复前补写会被最终轮 LLM 失败连带丢掉」教训；git 159ff62 → fix commit。
**规约**: ①**「回复前补写」类收尾动作必须提前到 run 早期**——最终轮是 LLM 失败高发区（idle timeout/fallback 降级），晚期写入与最终轮共命运；②fallback 链的裸 HEARTBEAT_OK = **假 ok 家族第五变体**（run 半途而废但回复路径「正常完成」，表面全绿）；③一次性验证 cron 的 grep 证据会被**自身命令回显与分析引用污染**（本次 'Run the following periodic tasks' ×5/×9 命中全为自回显/分析引用，非真实注入证据）——验证证据必须先排除自身 transcript 污染再下结论。
### Metadata (2026-10-22 manual-session 登记)
- Source: manual-session（webchat 深究轮；transcript 取证 cdee04a4 / 9e1fb0b1 / e7d1befd）
- Reproducible: yes
- Pattern-Key: llm.final-turn-idle-timeout-loses-deferred-writes + cron.verification-evidence-self-echo（同族 cron.silent-noop-fake-ok 第五变体）
- Recurrence-Count: 1
- First-Seen: 2026-10-22
- Last-Seen: 2026-10-22
- Status: resolved（state-bookkeeping 前置落地；21:5x 首个自然 tick 为验证点）
- Promotion (2026-10-28 每日维护): 同族家族键 `llm.final-response-failure.loses-context-only-work` RC 升至 3（10-22 心跳 / 10-27 KB 子代理 / 10-27 Obsidian cron，跨 3 任务、30 天内）→ 家族规则已提升至 AGENTS.md 配套铁律「凡有价值的 run 产出，禁止只存在于最终回复/上下文」。本条具体修复（state-bookkeeping 前置）继续有效，Status 维持 resolved + promoted 标注。
- Maintenance (2026-10-23 每日维护): 验证点通过 ✅ —— `memory/heartbeat-state.json` mtime 2026-10-23 05:54（修复后多个自然 tick 持续回写），state-bookkeeping 前置任务实测生效，本条终态。

---
## ERR-20261023-AuctionSigNullCrash
**Date**: 2026-10-23
**Priority**: medium
**现象**: 09:27 auction-signal-push 调度 run exit 1：`AttributeError: 'NoneType' object has no attribute 'get'`——竞价池个股（000708 中信特钢）在 close_scan 信号档案中 `signal` 值为 null，旧码 `(sig or {}).get("signal", {}).get("level", "")` 两段兜底都挡不住「键存在但值为 None」；当日命中告警（🔴信号+低开共振，开盘 -5.06%）未送达 TG（09:44 重跑后推送又遇 TG TLS 潮汐，两段式故障）。
**修复**: fe36ddf（`(sig.get("signal") or {})` 兜底 + 09:44 重跑产物落盘）→ 291f1e2（`signals.get(code) or {}` + isinstance 二层，个股无档场景）→ aef3b95 入账。同日 10:30 intraday-alert-watch 同为 curl 35 TG TLS（11:00 自愈）。
**规约**: 外部数据取嵌套字段统一 `(x.get(k) or {})` 写法——`dict.get(k, {})` 的默认值只在**键不存在**时生效，键存在且值为 None 时返回 None，链式 `.get` 必崩（与 2026-10-08「数据源返回 `''` 而非 NaN」同族：外部数据形态不容错）。
### Metadata (2026-10-23 manual-session 登记)
- Source: manual-session（webchat 验收终态轮；cron runs traceback + git log 实证）
- Reproducible: yes
- Pattern-Key: data.none-valued-key-attr-crash（同族 data.source-type-intolerance；共享计数含 ERR-20261023-CloseScanPocBinFloat、
  与 2026-10-08 ERR-20261008-ModelGarbledOutput 的 data.empty-string-float 同属「外部数据形态不容错」家族）
- Recurrence-Count: 3 [Promoted]（共享计数：10-08 空字符串崩扫描 / 10-23 本条 None-signal 崩溃 / 10-23 CloseScanPocBinFloat pd.cut 边界；
  跨 close_scan、auction_signal_push、daily_push 三任务，30 天窗口内；2026-10-25 维护升格 bump）
- First-Seen: 2026-10-08
- Last-Seen: 2026-10-23
- Status: promoted (2026-10-25 → AGENTS.md「配套铁律 · 数据源返回类型必须容错」同族扩展段：(x.get(k) or {}) / include_lowest=True / int() 强转 / 禁剥 error 字段)
- Promoted: AGENTS.md 配套铁律（2026-10-25, Source: .learnings/ERRORS.md#data.none-valued-key-attr-crash）
- Status (原 2026-10-23 登记): resolved（两层修复已入库；复核点 2026-10-26 周一 09:27）
- Maintenance (2026-10-24 每周维护): 旁证 ✅ —— `data/auction/2026-10-23_9_25.json` = 17,222 B 真实快照（10-23 交易日）；cron 列表 `auction-signal-push`(cc1e9a93) 显示的 error 为 10-23 09:27 修复前 run 的残留状态，非新事故。终验等 10-26（周一）09:27 自然 run。
- Maintenance (2026-10-26 每日维护): 终验点=今日 09:27 自然 run（维护时 06:15 尚未发生，末次 run 为 10-25 下午、status ok）。run 后核对 `data/auction/2026-10-26_9_25.json` 产物 + cron runs 无 traceback 即可终态销账；若再次 None 崩溃则 bump 共享计数并复核 (x.get(k) or {}) 兜底覆盖面（291f1e2 二层）。
- Maintenance (2026-10-27 每日维护): **终验通过 ✅ 本条终态销账** —— 10-26 09:27 自然 run 三证齐：①`data/auction/2026-10-26_9_25.json` = 17,236 B 真实快照（09:25 落盘）；②`data/auction/signal_push_2026-10-26.json` 09:27 正常产出（212 B，hits/fade_risk 结构完整，非 traceback）；③`openclaw cron list` 复核 `auction-signal-push`(cc1e9a93) status=ok，10-24 记载的 error 残留态已被自然 run 覆盖清除。共享计数维持 RC=3 不虚增（终验通过非新事故），promoted 终态（AGENTS.md 配套铁律在位，grep 复核 L168）。

---
## ERR-20261023-CloseScanPocBinFloat
**Date**: 2026-10-23
**Priority**: high
**现象**: 越秀资本(000987) 在 10-22 18:31 与 10-23 06:00 两次 close_scan 指标计算抛 `TypeError: list indices must be integers or slices, not numpy.float64`（close_scan_v2.py calc_support_resistance:270）→ 股票变 error 行；daily_push slim 变换层 `r.get("signal")` 把 error 行写成 signal=null 并剥掉 error 字段（无痕降级）；下游 auction_signal_push 09:27 对 null signal 链式 .get 崩溃（fe36ddf 误归因 000708，实为 000987）。
**根因**: 窗口内 min(close)==min(low)（收盘恰在 60 日最低价边界）时，pd.cut 默认左开区间 (low,…] 把边界值判 NaN → vol_profile 变 float64 → groupby 键 float64 → idxmax() 返回 np.float64 → python list 以 float 索引崩溃。数据形态触发，非代码变更引入（close_scan_v2 自 10-20 零改动）。
**修复**: 0c86f99——include_lowest=True（边界值归入 bin0，同时修复 poc 一直丢边界样本）+ int(vol_by_bin.idxmax()) 兜底；daily_push slim 增 scan_error 字段保住 error 血统。回归：崩溃态重放 OK + 全池 36 只 0 崩溃。
**规约**: ①pd.cut 用数值边界时一律 include_lowest=True，且 idxmax()/index 取值进 list 前必须 int() 强转（与「键存在但值 None」同族：统计对象/外部数据形态不容错）；②变换层（raw→slim）必须透传 error 字段——剥掉 error = 无痕降级 = 下游拿 null 当数据（假 ok 家族：错误被清洗层吞掉）。
### Metadata (2026-10-23 manual-session 登记)
- Source: manual-session（webchat 深究轮；/tmp 复现脚本真栈 + scan_last.json 实录 + 档案逐日扫描）
- Reproducible: yes（df 终点=10-22 稳定复现；修复后重放通过）
- Pattern-Key: pandas.pd-cut-boundary-nan-float-index（同族 data.none-valued-key-attr-crash；ERR-20261023-AuctionSigNullCrash 为其下游）
- Recurrence-Count: 2（10-22 18:31、10-23 06:00 两次运行）
- First-Seen: 2026-10-22
- Last-Seen: 2026-10-23
- Status: resolved（0c86f99；验证点=今晚 18:30 全池扫描自然运行）
- Maintenance (2026-10-24 每周维护): 验证点通过 ✅ —— 10-23 18:30 自然运行产物在盘（`analysis/daily/2026-10-23_dual.md` 18:46 生成，000987 行正常「⚪双持有」非 error；`pipeline_cache/close_scan_2026-10-23.json` 全池 0 个 error/None-signal 行），0c86f99 边界修复自然场景生效，本条终态。RC 维持 2 不虚增。

---
## ERR-20261023-GhTlsFingerprintBlocked
**Date**: 2026-10-23
**Priority**: low
**现象**: `gh repo view / issue create` 全部报 `net/http: TLS handshake timeout`（直连与 7890 代理同败），同刻 curl 直连/代理均亚秒响应——gh 的 Go crypto/tls 指纹被网络侧针对 api.github.com 的 TLS 拦截甄别掉（与东财 curl_cffi 指纹拦截同族）。
**修复**: curl + `gh auth token`（keyring 取 token 写 600 临时 header 文件，用后即删）直接 POST API，issue 成功创建（airbing11/memory-lancedb-dreaming#4）。
**规约**: gh 遇 TLS handshake timeout 不要反复重试/换代理——先用 curl 同 URL 诊断（能通=指纹问题），走「token 临时文件 + curl」兜底；token 严禁进 stdout/日志/命令历史。
### Metadata (2026-10-23 manual-session 登记)
- Source: manual-session（webchat；用户 /approve 提 issue 执行时发现）
- Reproducible: yes
- Pattern-Key: net.gh-go-tls-fingerprint-blocked（同族 net.tls-fingerprint-interception）
- Recurrence-Count: 1
- First-Seen: 2026-10-23
- Last-Seen: 2026-10-23
- Status: resolved（curl+token 兜底可用；TOOLS.md 已固化）

---
## ERR-20261023-StaticInferenceFiledAsFact
**Date**: 2026-10-23
**Priority**: medium
**现象**: 对 memory-lancedb-dreaming tag 前缀冲突做了三段式静态推演（收养→深梦境哑火→60s message 振荡）并写进已提交的上游 issue #4；随后用插件真实导出函数 + mock cron 跑 5 tick 实测，两条被推翻：真实机制 = 日报 job id 每 60s 删+建漂移（插件自残，与用户 job 无关），深梦境 job 通过夺取日报 job 正常产生，无 message 振荡。
**修复**: 5-tick mock 实测取证（recon_5tick.mjs）；issue #4 更正评论起草待批；daily-note 已勘误。
**规约**: 对外提交（issue/报告/文档）的行为结论必须先用**真实导出函数 + 最小 mock** 跑过再落笔——静态推演只能产出「待验证假设」标注，不能写成结论（同族：「没有新版接口」需实测、「会话自报闭环」需 grep 核实）。
### Metadata (2026-10-23 manual-session 登记)
- Source: manual-session（webchat 深究轮；node import dist/cron.js 直跑）
- Reproducible: yes（/tmp/recon_5tick.mjs）
- Pattern-Key: analysis.static-inference-not-executed（同族 cron.verification-evidence-self-echo）
- Recurrence-Count: 1
- First-Seen: 2026-10-23
- Last-Seen: 2026-10-23
- Status: resolved（更正评论已发 #4#issuecomment-6364978142，2026-10-23 20:3x；上游作者 2026-10-26 16:55 确认并在 v0.3.19/8965d95 修复，含 5-tick 回归测试 77/77，issue 保持 open 至 ClawHub 发布可见）

## ERR-20261023-BacktestCaliberDegradedSilentPush
**Date**: 2026-10-23
**Priority**: high
**现象**: quant-backtest-daily（20:30）运行窗口内 baostock 登录全败（"网络接收错误"）+ akshare 走 7890 代理被拒（ProxyError RemoteDisconnected），36/36 全部回退新浪【不复权】；逐股 WARNING 只进 stderr，backtest 报告/JSON 摘要/TG 推送对口径降级零标注，"EMA12/26金叉 +46.48%" 照发——与历史前复权报告不可比却无任何提示。18:30 close_scan 时 baostock 尚完全正常（fail_count=0）、21:0x 代理实测存活（200/1.8s），属瞬态上游+代理窗口。
**修复**: backtest_strategies.py 新增 `_data_caliber_summary()`（读 DataRouter provenance 落盘态）→ 报告头口径降级戳 + JSON `data_caliber` 字段；quant_push.format_summary 有降级即追加"勿跨日比较"行。活测：今晚真实 provenance 36/36 fallback 全部命中。当晚报告已会话补注（显式标注非脚本生成）。
**规约**: ①产物必须自带口径标注——降级信息只进 stderr = 推送层失明（同族：daily_push slim 剥 error 字段、except 静默）；②"内部一致但与历史不可比"的降级（全池统一回退）比混合降级更隐蔽，因无跨标的矛盾可察觉；③数据源状态是时变的——"上游正常"结论必须绑定验证时刻。
### Metadata (2026-10-23 manual-session 登记)
- Source: manual-session（webchat 复验轮；logs/backtest_run_20261023.log.err 全量归因 + provenance 活测）
- Reproducible: yes（_data_caliber_summary(syms) → fallback=36）
- Pattern-Key: data.caliber-degradation-invisible-downstream（同族 data.none-valued-key-attr-crash 的"无痕降级"面）
- Recurrence-Count: 1
- First-Seen: 2026-10-23
- Last-Seen: 2026-10-23
- Status: resolved（脚本自动盖戳已落地；下轮 20:30 自然验证）
- Maintenance (2026-10-27 每日维护): **自然验证通过 ✅ 本条终态** —— 10-26 20:30 自然 run 产物 `analysis/backtest/2026-10-26.md` 第 5 行为脚本自动生成的「🔴 口径降级告警：36/36 只为不复权数据(新浪日K兜底)…不得跨日比较」戳（当晚恰为真实降级场景，脚本戳实弹生效，非人工补注）。RC 维持 1 不虚增。

> **[2026-10-25 每日维护]** cron failed 红线核对：本条 Source 为 manual-session 非 cron-failed 事件，不受误报红线约束；
> rc=1 < 3 维持观察，验证点 = 下个工作日 20:30 自然运行报告头部口径戳。另：`auction-signal-push`（cc1e9a93）在现存 52 jobs
> 列表内属实（非误报名），其 status=error 残留经 `cron runs` 坐实为 10-23 09:27 修复前末次 run，非新失败，终验等 10-26 周一自然 run。
> **[2026-10-31 每周维护 · 销案 ✅]** `auction-signal-push` `cron list` 复核 status=ok（末次 run 10-30 09:27 前后，21h ago），
> error 残留已被后续成功 run 覆盖 → 终验观察项关闭。本条（口径戳实弹验证 10-27 已过关）维持终态，RC 维持 1。

## ERR-20261025-EditHeaderSwallowOnAppend
**Date**: 2026-10-25
**Priority**: medium
**现象**: 用 edit 工具向 memory 日志 append 新章节时，两次把「下一章的标题行」当 oldText 且 newText 未保留原文 → 下一章标题被吞、正文悬挂无归属。同日两次（线 C 标题、深究②标题），均靠事后 `grep -n "^## \|^### "` 结构检查发现并修复。
**规约**: ①append 新章节时 oldText 取「前一章末尾的最后一行」而非「下一章的标题行」；若必须以标题为锚点，newText 必须原样保留该标题；②多章节重排优先用 python 脚本按行剪切（本次实测安全），不用 edit 标题替换法；③编辑 memory/*.md 后必跑 `grep -n "^## \|^### "` 验证章节结构完整再收尾。
**防线**: ①本条目（文档层）②编辑后章节结构 grep 自检（流程层，与「写完必验语法」同族）。
### Metadata (2026-10-25 manual-session 登记)
- Source: manual-session（webchat D/E/F 落地轮）
- Pattern-Key: ops.edit-header-swallow-on-append（同族 err.write-tool-mangle 10-09 脱敏坑——验证/写入手段自身是故障注入点家族）
- Recurrence-Count: 2（同日两次，同工具同模式）
- First-Seen: 2026-10-25
- Last-Seen: 2026-10-25
- Status: resolved（两处标题已当日修复；规约固化至本条目）

## ERR-20261025-SessionsCorpusDoomedCatchupSync
**Date**: 2026-10-25
**Priority**: medium
**现象**: memory_search corpus=sessions 本机 4 次调用全部 `unavailable + "timed out after 15s"`（16:47/16:53/17:05/17:23）。实测定性：①`memory_index_meta.sources=["memory"]`、memory_index_sources 零条 sessions 行——sessions 语料从未被索引；②每次调用挂死在嵌入之前（实测窗口零 HTTP POST、零 WAL 增长），疑似 10,211 个会话文件（2.4GB）的脏检查/枚举超出 15s 工具预算；③16:47-17:01 出现 memory-reindex-cc6bc16a 临时库（WAL 41MB）后自行消失且 meta/sources 未变（补索引未持久化即被清理）；④gateway 日志全程零记录。docs 口径：默认 sources=["memory"]，需显式加 "sessions" 才启用。
**修复**: 本地规避（TOOLS.md 标注勿用 corpus=sessions；查会话历史用 sessions_history/文件直读）。上游已立项：[#183499](https://github.com/openclaw/openclaw/issues/183499)（搜索时无界 catch-up 同步 × 15s 工具超时 + 误导性 provider-error 诊断 + 零日志可观测性缺口，附 5 条修复建议）。
**规约**: ①工具描述宣称的 corpus ≠ 可用——首次使用新 corpus 前先小成本验证（maxResults=1）；②「搜索时补索引」类设计在大库上必然超时，调用方无法从错误信息区分"挂死"与"在补索引"；③memory_search 各 corpus 是独立健康面——heartbeat 守卫只测 memory corpus，覆盖不了 sessions/wiki 面。
### Metadata (2026-10-25 manual-session 登记)
- Source: manual-session（webchat 复检+深究④轮）
- Pattern-Key: memory.sessions-corpus-unbounded-catchup-timeout
- Recurrence-Count: 1
- First-Seen: 2026-10-25
- Last-Seen: 2026-10-25
- Status: resolved（本地规避落地 + 上游 #183499 跟踪；本机 corpus=sessions 可用性待上游修复后复评）

## [ERR-20261025-GZY] openclaw_session_sweep
> **[2026-10-27 维护 · 防误报红线核对]** 同上：`openclaw_session_sweep` 不在现存 `cron list`（52 jobs）中 → 历史误报名，仅告警不转发；本条已经 10-25 heartbeat 正常分诊 resolved，维持不变。

**Logged**: 2026-10-25T12:23:57.548Z
**Priority**: medium
**Status**: resolved (2026-10-25 20:4x heartbeat triage)
**Area**: config

### Summary
Session-end sweep detected 4 possible errors in the previous OpenClaw session.

### Error
```
[assistant turn failed before producing content]
"content": "#!/usr/bin/env python3\n# -*- coding: utf-8 -*-\n\"\"\"\n斐波那契扩展位止盈参考扫描 (fib_extension_scan.py)\n==================================================\n对关注池/持仓股票计算\"上升波段的斐波那契扩展位\"(1.0/1.272/1.…
SyntaxError: unexpected character after line continuation character
**Method note:** 4 次 web_search 首轮 fetch failed，已全部重试成功；每条结论均附具体来源（USITC新闻稿、巨潮公告PDF、财联社、中指CREIS等）与日期。
```

### Context
- Detected by the self-improvement hook on `/new` (OpenClaw has no per-tool-call hook, so errors are swept from the session transcript at session end)
- Session key: agent:main:dashboard:13366f89-5df4-4c3b-89bb-3acce3bd152f
- Session transcript: /Users/duguke/.openclaw/agents/main/sessions/0d86903c-853e-46da-81d3-e3ba9deaf06f.jsonl
- Excerpts are truncated and redacted; check the transcript for full context

### Suggested Fix
Triage this entry: if the error was real and non-obvious, keep it and fill in the fix; otherwise mark it resolved or delete it. Before keeping it, grep for its Pattern-Key(s) and fold recurrences into the existing entry (bump Recurrence-Count) instead of duplicating.

### Metadata
- Source: openclaw-error-sweep
- Reproducible: unknown
- Pattern-Key: runtime.failure
- Pattern-Key: runtime.exception
- Pattern-Key: runtime.syntax-error

### Triage Outcome (2026-10-25 20:4x heartbeat 维护)
- ①SyntaxError ×4 均为 dashboard 会话（0d86903c）内临时命令迭代（exit 1 即抛）；`analysis/fib_extension_scan.py` 落盘版最后修改 10-12、本次 py_compile 通过 → 写作/迭代过程瞬时失败，非代码缺陷，无数据损失。
- ②"assistant turn failed before producing content" 为模型侧瞬时故障，与 ERR-20260927-87V 分诊同类，无需行动。
- ③method note（web_search 重试全成功）为过程记述，非错误。
- 一次性 transient（RC=1），不立 Pattern，本条关闭。

---

## ERR-20261026-PpocciExecTimeoutOrphan
- **日期**: 2026-10-26 21:06-21:16
- **现象**: 盘后 PPO/CCI 复扫在 exec 内跑（timeout=300s），baostock 不可达时 DataRouter 全链每票白付 2-3s 登录重试 → 36 只拖到 >5min → 被 exec timeout SIGKILL，父 shell 死而 python 子进程幸存成孤儿（stdout 管道断裂，输出不可回收）。
- **根因**: ①低估降级路径耗时（复权源全败 ×36 票的乘数效应）；②已知 3-5 分钟量级任务仍放 exec 前台跑而非 nohup detached——同族第 3 次实证（10-09 quant_push / 本条 / TOOLS.md 既有铁律）。
- **处置**: kill 孤儿 → 改直连新浪腿（跳过死腿）→ nohup > log 2>&1 & detached 重跑，~1min 完成。
- **规约**: 预估 >2min 或耗时受外部源健康度影响的任务，一律 nohup detached + 轮询日志文件；exec timeout 只留给确定秒级返回的调用。给降级链设超时预算时按「最坏腿 × 票数」估算，不按 happy path。
- **状态**: resolved（已提交 sina 直连腿 + detached 运行规约本条）
### Metadata (2026-10-27 维护补全)
- Source: manual-session（盘后复扫任务）
- Reproducible: yes（baostock 不可达 + 36 票全链重试即可复现耗时膨胀）
- Pattern-Key: exec.timeout-orphan-child.cron-longrunning（与 ERR-20261009-QuantPushDetachedOutputLost 共享计数，RC=3 已 bump 至主条目，本条为其第 3 次实证，勿单独重复计数）
- Status: promoted（随主条目终态，规则已补强至 AGENTS.md 配套铁律 2026-10-27）

---

## ERR-20261027-BlogwatcherFeedUrlTruncated
- **日期**: 2026-10-27 06:50-07:00
- **现象**: blogwatcher 重建 FT中文网镜像 源（Google News RSS 带查询参数 URL）后，扫描抓回 38 条英文默认头条（CNBC/Reuters/NYT），冒充 FT 内容入库。
- **根因**: `blogwatcher add <name> <url>` 不带 `--feed-url` 时走自动发现，对带 query string 的 URL 会把 feed_url 截断成 `https://news.google.com/rss`（丢整个 query）→ 扫描实际请求 Google 默认 feed。curl 直测同 URL 完全正常，UA 无关。
- **处置**: remove 后用 `--feed-url` 显式指定完整 URL 重加，scan 后 `articles --blog` 抽样核对内容形态（确为 FT 中文文章）。
- **规约**: ①blogwatcher 对参数化 feed URL 必须显式传 `--feed-url`，add 后必查 `blogwatcher blogs` 的 Feed 字段是否完整；②换源后首次 scan 必须**抽样核对文章内容语言/主题**，不能只看 Found/New 计数（默认 feed 注入 = 计数也合理、内容全错，属「假 ok 家族」变体）；③Google News RSS 的 `+` 空格分隔符建议改 `%20` 规避解析歧义。
- **状态**: resolved（FT 源已修复并验证；676 条积压已备份至 data/blogwatcher/unread_backup_2026-10-27.txt 后 read-all 清零）
### Metadata
- Source: manual-session（blogwatcher 换源任务）
- Reproducible: yes（add 带 query URL 不传 --feed-url 即复现）
- Pattern-Key: blogwatcher.add-feedurl-truncation
- Pattern-Key: feed.default-feed-injection.silent

## ERR-20261027-SpawnDefaultModelUnresolved
- **日期**: 2026-10-27 07:17
- **现象**: sessions_spawn 派出 kb-backfill-batch16 子代理，status=accepted 但立即回失败事件：`Model not found: "amd-radeon/Gemma-4-31B-IT" (disabled)` + `No fallback models available (provider=amd-radeon, model=gemma-4-31b-it)`，消耗一次 spawn 往返。
- **根因**: 未传 `model` 参数时子代理继承会话 default_model（Gemma-4-31B-IT），该模型在 amd-radeon 端点已 disabled，且 amd-radeon 无 fallback 模型列表 → 启动即失败。同会话 session_status 显示实际运行模型为 `amd-radeon/MiMo-V2.6-Flash`（主模型 ≠ default_model），先例 batch_14 曾解析到 z-ai/glm-5.3-flash——子代理模型解析路径不稳定，不能假设默认可跑。
- **处置**: 显式传 `model="amd-radeon/MiMo-V2.6-Flash"` 重派，resolvedModel=modelApplied=true，二次成功。
- **规约**: ①sessions_spawn 长任务必须显式传 `model`，不依赖 default_model 解析（主模型/默认模型/disabled 三态不一致）；②accepted≠running——spawn 后留意首个事件是否为失败，失败即带显式 model 重派，不要空等；③模型不可用时优先换同 provider 已验证可用模型（MiMo-V2.6-Flash 本会话实测可用），而非等 fallback（amd-radeon 无 fallback 列表）。
- **状态**: resolved（batch_16 二次 spawn 成功）
### Metadata
- Source: kb-backfill-batch14→16 续轮派批
- Reproducible: yes（不传 model + default disabled 即复现）
- Pattern-Key: spawn.model-default-unresolved

## ERR-20261027-BaostockFakeLoginRetrySpin
- **日期**: 2026-10-27 05:24 故障 / 17:20 修复
- **现象**: 手动全量扫描 24/36 只失败，连续报 `[BS] 查询错误: 用户未登录, 重试 1/2 → 2/2`；登录本身成功（前 12 只正常），第 13 只起全挂。
- **根因**: baostock 服务端在会话中途踢线（TCP 层全程可达，应用层 reset），但本地 `_bs_logged_in` 标志仍在 30min TTL 内为 True → `ensure_login()` 直接放行 → 重试永远复现「用户未登录」，24 只 × 2 次重试全部空转。**「本地登录态标志」与「服务端会话状态」是两个独立事实，TTL 内的本地标志不能证明服务端会话还活着。**
- **处置**: `analysis/bs_session.py` 新增 `_is_session_dead_error()` 关键词表（用户未登录/登录失效/会话/网络接收错误/接收数据异常），查询错误命中时 `force_relogin()` 后再重试（commit e88d231）。实测 force_relogin 恢复 + 全量重扫 36/36。
- **规约**: ①凡「本地缓存的会话/凭证态」遇服务端拒绝，重试前必须强制重建会话，不能信 TTL 内的本地标志；②诊断这类故障先分三层：TCP 连通性 → 应用层登录握手 → 会话中途错误，登录成功≠会话能撑完整批；③单连接长批量查询要预期服务端踢线，批量越大越要有会话死亡自愈。
- **状态**: resolved（36/36 重扫验证；18:30 cron 前落地）
### Metadata
- Source: manual-session（baostock 诊断任务）
- Reproducible: yes（服务端踢线 + 无自愈逻辑即复现）
- Pattern-Key: baostock.session-death.fake-login-flag.retry-spin

## ERR-20261027-KbBackfillSubagentTimeoutLostWork
- **日期**: 2026-10-27 21:02~22:05
- **现象**: KB 回填 batch_21 双段子代理两轮 dispatch：第一轮两段均 LLM 请求超时（0 token、无任何产物）；重派后 A 段长时间运行后被超时杀掉，已合成条目只存在于上下文、未落盘 → 稿件全部丢失重跑（B 段正常完成）。
- **根因**: 免费端点（glm-5.3-flash）瞬时故障叠加子代理「全部内容攒上下文、最后一次性写盘」的默认产出模式——中断点落在写盘前，已完成工作不可恢复。
- **处置**: batch_22 起任务简报强制「写盘纪律」：每判定完 1 条立即 append 暂存文件（write 首建 + 后续追加），任何时刻中断已写内容必须在盘上。batch_22 实测一次跑通、全部自检通过、零丢稿；batch_21 重派后亦完成并落库。
- **规约**: ①多条目/多阶段产出的子代理任务简报必须写明「逐条落盘、禁止末尾一次性写」；②超时重派前先 ls 暂存件确认有无半成品（0 token 失败=未开始可整段重派；有 token 无产物=可能丢稿，需先找残件）；③同批次两段同型失败优先怀疑端点级故障而非任务内容。
- **状态**: resolved（batch_21/22 均落库，batch_22 按新纪律零丢稿）
### Metadata
- Source: subagent-dispatch（KB 回填 batch_21/22）
- Reproducible: yes（端点抖动 + 末尾一次写模式即复现）
- Pattern-Key: subagent.llm-timeout.context-only-work.write-as-you-go
- Promotion (2026-10-28 每日维护): 同族家族键 `llm.final-response-failure.loses-context-only-work` RC 升至 3（10-22 心跳 / 10-27 KB 子代理 / 10-27 Obsidian cron，跨 3 任务、30 天内）→ 家族规则已提升至 AGENTS.md 配套铁律。本条 write-as-you-go 纪律即该规则的子代理形态实例，Status 维持 resolved + promoted 标注。

## ERR-20261028-KbBackupOverwrittenByStaleRerun
- **日期**: 2026-10-27 06:45（发生）/ 2026-10-28 04:5x（复验发现并恢复）
- **现象**: `knowledge_base.md.bak-batch14`（pre-batch_14 冻结快照，已随 999657e 入库）在 batch_15 合并窗口后被**整份覆盖**为当时的 KB 状态（5110 行/含 batch_13+14+15 三个回填标记）——备份冻结性被破坏，且无任何告警。10-28 复验时靠「备份行数 > 后继备份行数」的异常（473651B > bak-batch15 的 469658B）+ 标记数审计抓出。
- **根因（假说，高置信）**: batch_15 前后存在一次带错误批次号的合并脚本重跑：脚本先 `cp KB bak-batch14`（覆盖历史快照）再进入 assert 防重断言 → 断言命中中止、KB 本体无损，但备份已被覆盖。即「备份先于断言」的顺序 + 批次号来源不可靠（stale counter/queue）共同作用。
- **处置**: `git checkout -- bak-batch14 ×2` 从 999657e 恢复冻结快照原貌（5086 行/仅 batch_13 标记）；七个后继备份标记链审计全部自洽。
- **规约**: ①合并脚本的断言/防重必须放在**任何写操作（含备份）之前**；②备份文件名生成禁止依赖可变计数器——写前应校验目标备份**不存在**才允许创建（存在即中止并报批）；③备份链完整性验证 = 行数单调性 + 标记集单调性双向审计（行数必须随批次号单调递增，标记集必须是前缀关系）——建议并入 kb 灌溉门禁。
- **状态**: resolved（git 恢复 + 全链审计通过）
### Metadata
- Source: 复验会话（KB 备份链审计）
- Reproducible: yes（合并脚本重跑 + 批次号错位即复现）
- Pattern-Key: kb.backup-chain.frozen-snapshot.overwrite-before-assert

## ERR-20261028-ObsidianCronNoResponse
- **日期**: 2026-10-27 19:30 触发 / 19:33 失败（2026-10-28 每日维护发现并登记）
- **现象**: cron `Obsidian笔记→投资理念归纳`（181b0304，agentTurn，model=z-ai/glm-5.3-flash）运行 204s（含 Obsidian Vault 全量扫描工具调用）后 `Agent couldn't generate a response`，零 summary、零产物、announce 未投递 → 10-26 19:30→10-27 19:30 窗口的投资理念归纳完全丢失（后续 24h 窗口不会自动补扫该区间）。
- **根因**: LLM 最终回复轮失败（免费快速模型 + ~3.5min 长 run），唯一成果 = 最终回复文本，失败即全丢。该 job 历史失败同族：10-06 ×4「All models failed (7) deepseek timeout」、10-16 ×4 OutboundDeliveryError（有内容未送达）——**失败高发点始终是「回复/投递」一端，而非扫描本身**。
- **处置**: 登记本条并并入家族键。10-27 缺口如需补齐须手动指定窗口重跑（涉及 telegram 投递，待用户决定，不自动重跑）。
- **规约**: ①cron 归纳类任务的成果先落盘产物文件再 announce 引用，不把唯一成果押在最终回复上；②长 run（>3min）的 agentTurn cron 不用免费快速模型（AGENTS.md 既有铁律的又一实证）；③「couldn't generate a response」= run 内已完成工作全部在上下文中，重跑是唯一恢复路径——凡此失败先查产物侧有无部分落盘。
- **状态**: resolved（登记完成，家族规则已提升；缺口补扫待用户决定）
### Metadata
- Source: cron（每日维护 06:00 巡检发现）
- Reproducible: yes（长 run + 免费模型 + 唯一成果=最终回复即复现丢稿）
- Pattern-Key: llm.final-response-failure.loses-context-only-work（家族键，本条为第 3 次实证）
- Recurrence-Count: 5 [Promoted] (2026-11-03 → AGENTS.md「产出写盘纪律」；2026-12-04 bump 第 4 实证：12-03 维护 run 声称 3 处写盘实未落盘；2026-12-06 bump 第 5 实证：12-06 两个 memory 文件声称 close_scan 教训「已并入 ERRORS」实未落盘，grep 0 命中 + git log 末次 12-05 5b9932b 坐实，本轮补录 3 条完成并入。家族规则 AGENTS.md 产出写盘纪律「git 自证 + 禁预写」已在位)
- See Also: ERR-20261022-HeartbeatFinalTurnIdleTimeout（家族第 1 实证）、ERR-20261027-KbBackfillSubagentTimeoutLostWork（家族第 2 实证）、12-03 每日维护丢稿（家族第 4 实证，memory/2026-12-03.md 06:2x 节 vs git log）、12-06 维护核查补录（家族第 5 实证，memory/2026-12-06.md 05:00 节 + weekly-retrospective §六 vs git log）、AGENTS.md「免费快速模型不许跑长任务」
- Source: .learnings/ERRORS.md#llm.final-response-failure.loses-context-only-work
- Maintenance (2026-10-29 每日维护): ①**缺口销账 ✅** —— 10-27 归纳缺口无需人工补扫：10-28 19:30 自然 run status=ok（382s，delivered），产物 `wiki/sources/investment-philosophy-2026-10-28.md`（19:36 落盘 2.2KB）按 48h 窗口已覆盖 10-27 区间（Vault 0 篇命中、无积压，会话核实）→「缺口补扫待用户决定」关闭，本条终态。②**观察项（不 bump RC）**：10-28 深夜~10-29 凌晨 dashboard webchat 会话（8eadc40c）出现 ≥6 次 `[assistant turn failed before producing content]`（amd-radeon 端点，用户多次「继续」恢复）——属最终轮失败簇，但已完成工作经会话续跑全部找回、**无确证丢稿**，按「无确证不虚增」纪律 RC 维持 3；若后续出现同簇真丢稿则 bump 至 4 并复核端点健康。

## ERR-20261030-CoverageBoardDisclosureFalseNegative
- **日期**: 2026-10-29 20:03（特变披露）/ 2026-10-30 05:34（兜底核对假阴性）/ 2026-10-30 06:2x（batch_26 补采发现）
- **现象**: 05:34 覆盖板兜底核对报「7 只全部未披露，无漏采」，但特变电工 Q3 已于 10-29 20:03 披露（核对时点前 ~9.5h）——新闻流关键词检索式核对漏检。**同族第 2 次**：10-22 中信特钢漏采 7 天（batch_25 stale_articles 捞回，间隔 24h 内复发）。
- **根因**: 兜底核对用「新闻流检索」而非「公告口径直查」——晚间披露（20:0x）常以「{名称}：2026年第三季度报告」公告快讯形式出现，泛关键词（股票名+业绩/净利）在多源噪声下命中率不稳定；「核对完成」被当成「确认无披露」，实为「本次检索未命中」（假 ok 家族：以动作完成替代事实确认）。
- **处置**: batch_26 特变补采入 KB（db9610a）+ 覆盖板主表 30/0/0/6 + 剩余 6 只落地前预锚预注册（算术自检公式 + 2025 双源基数，10-30 晨落盘）。
- **规约**: ①披露收官周兜底核对必须**逐只用公告口径直查**（「{名称} 三季度报告/三季报」），新闻流检索只作补充；②「未披露」结论 = 公告口径零命中 + 公告页/官方渠道核对，不得由单轮新闻检索推出；③落地前预锚（基数+公式）使漏采在落地日必被算术自检暴露（恒力/特变两轮实证有效）。
- **状态**: resolved（数据补齐；收官窗内控制 = 预锚表 + 19:06 收官抓取 runbook）
### Metadata
- Source: 覆盖板兜底核对（05:34 会话）/ batch_26（并行会话补采）/ 本会话登记
- Reproducible: yes（晚间公告快讯 + 泛关键词检索即复现）
- Pattern-Key: kb.coverage-board.disclosure-false-negative（家族：ops.fake-ok，第 2 次实证）
- Recurrence-Count: 2（特钢 10-22 / 特变 10-29；跨 2 个核对轮次）
- First-Seen: 2026-10-25（特钢披露日）
- Last-Seen: 2026-10-29
- Gate-Status: 文档层（覆盖板规约+本条）已落；可执行门禁**有意缓建**——覆盖板为三季报季季节性产物（10-31 收官后退役 36/36），通用「公告口径直查」规则已入预锚 runbook；若非季报窗口复发（如年报季），届时按三层防线建门禁

## ERR-20261030-Tier1SuppressionNoAuditTrail
- **日期**: 2026-10-27（信号被吞日）/ 2026-10-30 06:1x（发现并修复 e5cbc73）
- **现象**: 10-27 越秀 MACD 死叉卖出信号被 tier1 择时拦截无痕改写为「持有」，当日 signal_audit 却报「0 冲突/各源一致」——被吞信号直接从审计里消失，审计自身成为盲区，且这是 10-18 留痕协议的第三次同族暴露。
- **根因**: `_mark_suppressed` 留痕只挂在 tier2/tier3 **买入**拦截分支，tier1 **卖出**拦截分支漏挂。「留痕协议已落地」被当成「全路径留痕」，实际协议覆盖面从未按分支枚举核对（假 ok 家族：以动作存在替代覆盖完整）。
- **处置**: e5cbc73 为 tier1 卖出拦截分支补挂 `_mark_suppressed(signal, "tier1")`，语法+脱敏检查通过。
- **规约**: ①任何「拦截/抑制/降级」类留痕协议，落地时必须按**决策树全分支枚举**核对挂点（买入×卖出×每个 tier），禁止只覆盖当次触发的那条分支；②审计报「0 冲突」≠「无拦截」——审计侧需能区分「无信号」与「信号被吞」，否则该结论不可用于放行。
- **状态**: resolved（e5cbc73；验证点 = 下次 tier1 卖出拦截自然发生时 signal_audit 出现 suppressed 留痕行）
### Metadata (2026-10-31 每日维护补登记)
- Source: manual-session（10-30 晨审计，memory/2026-10-30.md「发现 B」）
- Reproducible: yes（构造 tier1 卖出拦截信号即无留痕）
- Pattern-Key: ops.silent-suppression-audit-blindspot（假 ok 家族 ops.fake-ok；与 data.caliber-degradation-invisible-downstream、kb.coverage-board.disclosure-false-negative 同族「以动作完成替代事实确认」）
- Recurrence-Count: 1（家族面计：本条为该家族「审计盲区」变体首证；口径无痕/核对假阴性各为其姊妹变体，不共享计数）
- First-Seen: 2026-10-27
- Last-Seen: 2026-10-30
- Status: resolved（修复已落地；RC=1 < 3 暂不 promote，若留痕协议再漏分支则按三层防线建枚举门禁）

## ERR-20261030-KbStubDuplicationReshaped
- **日期**: 2026-10-28~30（发现）/ 10-30 当日治理（db9610a）
- **现象**: KB writer 重复机制未死、**形态已变**——由旧字段级重复变为跨块 stub 重复：10-28 存在两个盘后块（手抓 25 条 vs 官方 19:06 cron 28 条，12 同标题 stub 重叠 ~45%）；特变「Q3 业绩说明会公告」同标题 stub ×3（多晚重抓挂架公告）。危害 = KB 膨胀 + 检索噪声，无事实污染。
- **根因**: writer append 路径无全文查重，防重只在字段级旧机制上生效；跨块/跨日重抓同标题即产 stub 副本（旧机制治理后残留的形态迁移，非新故障源）。
- **处置**: news_monitor.py append 前 • 行全文查重（统计行豁免、fail 告警不静默）+ 存量一次性清理 -84 行（69 重复标题→0，detailed 187 保持，.bak-stubdedup 留底）→ db9610a。量化依据先行（真实重复仅 69 标题/84 行），故选「防重+清理」而非接受现状。
- **规约**: ①旧去重机制修复后必须用**新形态枚举**复查（字段级≠跨块级≠跨日级），"已根治"结论要绑定当时的重复形态；②治理决策前先量化重复规模，规模可控选一次性清理。
- **状态**: resolved（防重钩子 + 存量清零；验证点 = 后续 KB append 后重复标题数持续为 0）
### Metadata (2026-10-31 每日维护补登记)
- Source: manual-session（10-30 webchat 深挖，memory/2026-10-30.md）
- Reproducible: yes（跨日重抓同标题公告即产 stub 副本，修复前）
- Pattern-Key: kb.writer.stub-duplication.reshaped-form
- Recurrence-Count: 1（旧字段级重复为同一机制的前一形态，但旧治理无独立条目可 bump，本条起新计数）
- First-Seen: 2026-10-28
- Last-Seen: 2026-10-30
- Status: resolved（RC=1 < 3 暂不 promote）

## ERR-20261031-ExecPipeHeredocLost
- **日期**: 2026-10-31（03:12/05:12/07:00/09:11/11:43/14:41 六次 Exec failed 推送；当日 15:5x 会话定案）
- **现象**: 心跳 cron-health-scan 反复报 `NameError: name 'true' is not defined. Did you mean: 'True'?`（line 10/12 漂移）；proactivity-review 链偶发 Exec failed。所有 run 模型均同 run 内用「先落盘再读文件」重试成功；cron 舰队实际全绿（4h cron job 当日三报 0 告警）——纯噪声告警，无真实监控盲区。
- **根因**: ①主因=模型习惯写 `openclaw cron list --json | python3 - <<'EOF'`（管道+heredoc 同命令）。【10-31 19:5x 深究修正】机制非「exec 层丢 heredoc」：exec 封装（zsh -f -c + snapshot 前置 + eval 包裹，ps 取证）对命令文本无损，真凶是 **zsh 5.9（macOS 自带版）对「管道非首级段挂 heredoc/here-string」的行为=上游管道输出⊕heredoc body 按序拼接**（bash/sh 均正确覆盖管道；zsh 文件模式/eval 包裹/前导行/三级管道全部复现，与 OpenClaw 无关，exec 仅继承）→ 管道输出（cron JSON）被当 Python 源码执行，JSON 语法合法到首个裸 true → NameError（报错行号=JSON 首个布尔行，故 line 10/12 漂移；会话存档脚本第 12 行与报错不符是突破口）。双复现实证（echo JSON 小样 + cron list 全量均复现；独立 heredoc 无管道正常）。【11-05 终版定性，zsh-workers 双回复纠正】该行为=zsh **MULTIOS 选项（默认开启）的文档化设计，非 bug**：stdin 多重为读重定向→后台进程拼接喂入；POSIX 语义需 `set +o multios`；zsh 也不承诺解释任意 bash 脚本（Daniel Shahaf 引 zsh.org/workers/53892）。归档：原信 55234 / Stephane 55235 / Daniel 55237。②次因=proactivity 链尾裸 grep -c 零匹配 / cat 缺文件（~/proactivity/session-state.md 已丢失）exit 1 被误报。
- **规约**: ①exec 内联脚本一律「先落盘再 heredoc 读文件」，禁 `cmd | python3 - <<EOF`；②心跳链尾必须 exit 0（grep/find 零匹配、缺文件用 `|| true` 收尾）；③防线已落 HEARTBEAT.md（两任务 prompt + standing rules 两条红线）与 TOOLS.md 红线条目。
- **规约**: ①exec 内联脚本一律「先落盘再 heredoc 读文件」，禁 `cmd | python3 - <<EOF`；②心跳链尾必须 exit 0（grep/find 零匹配、缺文件用 `|| true` 收尾）；③防线已落 HEARTBEAT.md（两任务 prompt + standing rules 两条红线）与 TOOLS.md 红线条目。
- **状态**: promoted (2026-11-08 → TOOLS.md「🔴 exec 管道+heredoc 丢失红线」)
- **Promoted**: TOOLS.md (2026-11-08)
### Metadata
- Source: manual-session（用户问询触发，memory/2026-10-31.md）
- Reproducible: yes（echo JSON 管道样例 100% 复现）
- Pattern-Key: exec.pipe-heredoc-lost.json-as-python-source
- Recurrence-Count: 6 [Promoted]（同日六次心跳触发，同一根因；坏写法在会话史最早见于 10-23，此前未归档）
- First-Seen: 2026-10-31
- Last-Seen: 2026-10-31
- Status: resolved（单根因单日集中爆发，当日修复；不另立独立规则）

## [2026-11-01] ERR-20261101-C01: 模拟盘成交档案平仓量不入档 + 指数代码路由误判
- **现象**: ①执行审计按「BUY 累计−SELL」重建持仓得 9 只，与实际（越秀 1 只）严重不符；②反转模块拉沪深300 得 `sz.000300 返回空序列`。
- **根因**: ①portfolio_sim_trades.json 的 SELL 单 **15/15 全部 shares=0**（平仓量从不写入该档案）→ 任何基于成交差值的持仓重建必然虚增；②baostock 代码路由按「0/3 开头=深市」前缀规则把指数 000300 误判为 sz.（指数在沪市 sh.000300），个股路由规则不适用于指数代码。
- **规约**: ①模拟盘「时点持仓」的权威口径 = 仲裁档案 stop_loss 非空（030 幽灵过滤保证 shares>0 才算）或 portfolio_sim_state；禁用 trades 差值重建；②已执行匹配对 SELL 不看 shares、只看 note 无「冲销」；③baostock 指数代码必须显式指定（sh.000300），不走个股前缀路由。
- **状态**: resolved（执行审计 v1.1 + emotion_reversal bs_code 参数当日修复，自测覆盖三场景）
### Metadata
- Source: manual-session（量化系统加固落地，memory/2026-11-01.md）
- Reproducible: yes（10-28 审计复现 / sz.000300 空序列复现）
- Pattern-Key: data.sim-trades-sell-shares-zero + api.bs-index-code-routing
- Recurrence-Count: 1（首证）
- First-Seen: 2026-11-01
- Last-Seen: 2026-11-01
- Status: resolved

## [ERR-20261104-T12AuditNeverWritten] T12 审计报告未写盘
- **日期**: 2026-11-04
- **状态**: resolved (2026-11-05 triage: 补写落盘逻辑 + 验证通过)
- **现象**: 审计脚本运行完毕但未生成报告文件。
- **Metadata**: 
- Pattern-Key: audit.output-lost
- Recurrence-Count: 1
- First-Seen: 2026-11-04
- Last-Seen: 2026-11-04

## [ERR-20261104-DuplicateGuardName] 重名 Guard 脚本导致潜在双跑
- **日期**: 2026-11-04
- **Status**: promoted [Promoted] (2026-11-05 → AGENTS.md「立项前先盘点存量」)
- **现象**: 新建 `scripts/guards/data_freshness_guard.py` 时未发现根目录下已有同名脚本，导致职责重叠。
- **Metadata**: 
- Pattern-Key: plan.duplicate-detector-creation [Promoted]
- Recurrence-Count: 3 [Promoted] (2026-11-05 → AGENTS.md「立项前先盘点存量」)
- First-Seen: 2026-10-06
- Last-Seen: 2026-11-04
- Promoted: AGENTS.md (2026-11-05)
  同名不同职 → 若上线必致消费方混淆/双跑。
- **拦截**: 晚间做治理清单盘点 manifest 时发现，git mv 改名 data_lake_freshness_guard + cron 改指向。
- **规约**: 新建任何 *guard*/*checker*/*monitor* 脚本前，第一动作 `ls scripts/ | grep -i <关键词>`
  + grep 周流水线步骤清单；重名即改名，跨文件头部互相引用说明职责边界。
- **升级**: 同族第 3 次（10-06 pre_response_guard / is_trading_day 三实现 / 本次），已具备升格为
  可执行门禁条件——gate_runner --verify 已校验 manifest 内路径唯一性；补：新建 guard 类脚本的
  命名查重可纳入 script_path_guard 或未来 lint 步骤。

## ERR-20261105-BaostockProbeOrphanSpin
- **日期**: 2026-11-05
- **模式**: ops.network-probe-orphan-busy-spin（孤儿家族新变体：临时诊断脚本孤儿化 + baostock 忙等死循环）
- **经过**: 05:12/05:14 两个 `python -c`/heredoc baostock 连通性测试孤儿化（PPID=1），
  各吃 99% CPU 空转 16-18 分钟——半死 ESTABLISHED 连接上 `rs.next()` 忙等，
  3 行查询永不返回。用户指令巡检时发现并 kill。
- **根因**: ①诊断型网络探测无自身超时（依赖外层 wrapper，wrapper 被杀后 python 孤儿继续转）；
  ②baostock 在连接半死时 `rs.next()` 是 CPU 忙等而非阻塞等待（0% 判据失效，99% 才是它的卡死形态）。
- **修复**: kill -TERM 清理；无 cron 重生风险（62 job 全扫确认）。
- **规约**: ①任何数据源连通性诊断必须自带硬超时（signal.alarm 或 subprocess timeout），
  禁止裸 `python -c` 探测；②baostock 卡死形态是 99% CPU 忙等（区别于编排器 0% 等待），
  巡检判据按进程区分；③网络源诊断会话结束后 `pgrep -fl baostock` 清场；
  ④data_source_sentry.probe_baostock 为进程内探测，存在同款挂死风险（agentTurn 超时兜底较慢），
  建议后续加 per-probe 硬超时（daemon thread + join timeout）。
- **计数**: 孤儿进程家族第 3 例（SIGKILL 不级联 / 10-26 PPO 复扫孤儿 / 本次诊断探测孤儿）。

## ERR-20261105-CommitSweptStagedIndex
- **日期**: 2026-11-05
- **模式**: git.targeted-commit-swept-prestaged（定向提交被索引连坐）
- **经过**: `git add send_telegram.py && git commit` 意图只提交 1 个文件，
  实际提交 13 个——索引里残留先前（他会话）已暂存的 12 个运行时数据文件删除
  （execution_audit/trade_intents/sentry_state/heartbeat_dashboard 等）被一并带入。
- **根因**: `git commit` 提交的是整个索引，不是「刚 add 的那个文件」；
  本仓多会话并行 + 150+ 未提交项，索引状态不可假设干净。
- **修复**: 无需回滚（均为可再生/历史产物，git 历史可恢复，功能无损）；如实披露。
- **规约**: 🔴 **2026-12-19 已改写（原规约失效）**——多会话工作区做定向提交的正确做法是：
  ① `git status --porcelain` 看已暂存区（第一列非空行）；② `git restore --staged .` 或 `git reset` **清空暂存区**；
  ③ `git add -- <我的路径>`（只 add 我的）；④ **核对 `git diff --cached --stat`** 确认暂存区内容 == 意图；
  ⑤ 用**不带路径参数**的 `git commit`（提交的是暂存区，不是工作区）。
  ❌ **禁用 `git commit -- <paths>`**：git 语义是「提交工作区中这些路径的当前内容，**绕过暂存区**」，
  会把他人在同文件的未暂存改动一并卷入——2026-12-19 第 3 次实证即栽在此处
  （见 ERR-20261219-CommitPathsBypassesIndex）。
  同文件多人并行改动时的正确做法：`git apply --cached` 只暂存自己的 hunk，核对后普通 `git commit`。
- **计数**: RC=3（第 3 实证 2026-12-19 00:39，** promote 阈值已达** → 必须转结构性修复：禁用 `git commit -- <paths>` 写法 + 新增提交集门禁）。
  第 3 次实证机制 = `git commit -- <paths>` **绕过暂存区**导致同文件他人未暂存 hunk 被卷入
  （误提交 portfolio_core.py 的 T-1 容忍度功能改动 28 行；自查发现后 `git reset --soft HEAD~1` →
  `git reset` 清空暂存区 → `git apply --cached` 只暂存自己的注释 hunk → 普通 `git commit` 重提，
  最终 0582611 仅 13 行注释、他人改动完整留在工作区未暂存）。
  历史：第 1 次 2026-11-05（索引连坐 13 文件）、第 2 次 2026-12-18 00:30（误卷 28 文件，symlink 别名 + `git add -f` 混入面）。
  **三次机制不同但同主题「提交集超出意图」**；防法从「路径限定」改为「清空暂存区 + add 精确路径 + 核对暂存区 + 普通 commit」。
- **Promotion (2026-12-19 结构性修复, commit 85979e4)**: RC=3 达阈 → 三层防线一次到位：① AGENTS.md 新增「🔴 Git 提交集纪律」（禁用清单：`git commit -- <paths>` / `-a` / `add -A` / `amend`，正确流程五步）；② 门禁 `scripts/commit_intent_guard.py`（静态扫描危险提交写法，棘轮模式，selftest exit 0）；③ 接入周流水线步骤 0e8（weekly_full_pipeline.py:432）。

## ERR-20261219-CommitPathsBypassesIndex（`git commit -- <paths>` 绕过暂存区卷入同文件他人 hunk——家族第 3 实证专用条）
- **日期**: 2026-12-19 00:39
- **模式**: git.targeted-commit-swept-prestaged 第 3 实证的独立机制面（stub 条，主计数在 ERR-20261105-CommitSweptStagedIndex，RC 共享 =3）
- **经过**: 12-19 凌晨提交 model-perf 注释 hunk 时用 `git commit -- analysis/portfolio_core.py`（旧规约推荐的「路径限定」写法）→ git 语义 = 提交该路径**工作区当前内容、绕过暂存区** → 误卷同文件他人未暂存的 T-1 容忍度功能改动 28 行（0582611）。自查发现后 `reset --soft` → 清暂存区 → `git apply --cached` 只暂存自己 hunk → 普通 commit 重提（最终提交仅 13 行注释）。
- **根因**: 旧防法「定向提交用路径限定」本身就是有害写法——路径参数快照的是工作区而非暂存区，多会话并行下必然卷入他人 hunk。第 3 次实证直接推翻原防法。
- **修复/晋升**: 见 ERR-20261105-CommitSweptStagedIndex 的 Promotion 行（85979e4，三层防线）。
- **Pattern-Key**: git.targeted-commit-swept-prestaged（共享计数，不单独 bump）| **状态**: promoted（随家族 2026-12-19 → AGENTS.md「Git 提交集纪律」+ commit_intent_guard）

## ERR-20261105-RuntimeMigrationSplitBrain
- **日期**: 2026-11-05
- **模式**: refactor.path-migration-multiarg-join-puncture（批量路径迁移第 5 变体：字符串 sed 漏掉多参 os.path.join 与 DATA_DIR 派生路径）
- **经过**: 下午执行「执行态数据统一迁移 data/runtime/」：mv 18 类目录 + 字符串替换 23 个脚本。
  验证用「字符串含 data/xxx」扫描自判通过，但实际漏掉两类形态：①`os.path.join(WORKSPACE, "data", "xxx")`
  多参常量（字符串里没有 `data/xxx` 连写）；②`DATA_DIR = os.path.join(WORKSPACE, "data")` 后用
  f-string 拼文件名的脚本（20+ 处，无法字符串级枚举）。结果 14:13 迁移后，15:40/16:15/17:00/18:30
  各 cron 仍写旧路径 → data/ 下 8+ 文件被重建，与 data/runtime/ 形成双写分叉（portfolio_sim_state /
  equity_mirror / zhonglian_state 等实时状态双侧并存）。
- **根因**: ①迁移验证 = 字符串 grep 自判，不是「全量写点枚举」（应按写点审计：所有 open('w')/json.dump
  的最终路径集合）；②在活跃 cron 持续写入的白天做目录迁移，无写入冻结窗口；③10-31 教训
  「文本正则定位=必被击穿」第 5 次实证（本次换皮为「路径替换」而非「代码插入」）。
- **修复**: ①rsync --ignore-existing 把 runtime 独有文件合并回 data/（冲突保留 data/ 较新版本）；
  ②data/runtime 原目录移入 backups/rollback_runtime_20261105/（可恢复，未 rm）；
  ③建符号链接 `data/runtime → .`（兼容层：新路径 data/runtime/xxx 与旧路径 data/xxx 解析到同一文件，
  23 个已改脚本零回改即恢复一致）；④snapshot_guard include 恢复 'data/' 原口径；⑤gitignore 加 data/runtime。
- **规约**: ①目录级路径迁移禁止字符串 sed——正确姿势 = 先枚举全仓写点（AST 扫 open('w')/json.dump/os.path.join
  聚合），产出「迁移清单→逐点确认→冻结窗口内一次切换→写点核对」；②多参 os.path.join 与 DATA_DIR 派生
  路径是字符串扫描的必然盲区，只能 AST/运行时 trace 兜住；③路径统一问题应在 SQLite 状态层落地时以
  单一路径模块（analysis/paths.py SSOT）收口，不再散点迁移；④符号链接兼容层是廉价可靠的过渡手段
  （新旧拼写同 inode），可在冻结窗口不可得时先行止血。
- **计数**: 批量文本 codemod 家族 RC=5（10-31 四例 + 本例）；目录迁移在活跃写入期执行 = 首例。
- **Promotion (2026-12-01 每日维护)**: 家族 RC=5（跨 ≥2 任务、首次 10-31 在 30 天窗口外但持续同型复发，10-31→11-05 连续两案实证规则必要）→ AGENTS.md「🔴 批量代码改写禁止文本正则定位」（AST 语义定位 + 写点枚举 + import 冒烟/行数算术自检，2026-12-01 grep 验证在位）。**Status: promoted**。

## ERR-20261206-SymlinkAliasDupMisjudge（自指符号链接被误判为双写分叉，清理险毁唯一实体）
- **日期**: 2026-12-06
- **模式**: ops.symlink-alias-misjudged-as-duplicate
- **经过**: 升级后深究轮发现 data/plan_conflicts/ 与代码引用的 data/runtime/plan_conflicts/ 并存，
  且 git 只追踪前者、代码全部指向后者 → 判「旧路径镜像/双写分叉」，`trash data/plan_conflicts`。
  随后 audit 脚本 FileNotFoundError 才发现 data/runtime/plan_conflicts 也消失。
- **根因**: ①`data/runtime -> .` 是 11-05 迁移回滚留下的**自指符号链接**（data/runtime/xxx 与
  data/xxx 解析到同一 inode，ERR-20261105 修复③）——判「双目录」前未做 `os.path.realpath()` 对比，
  只看了 git 追踪差异；②「git 未追踪某路径」被误读为「该路径是过时镜像」，实际 gitignore 里有
  data/runtime（11-05 修复⑤），git 差异是设计使然而非分叉证据；③清理动作走在定性证据之前
  （先 trash 后考古，顺序颠倒）。
- **修复**: 从 ~/.Trash 完整恢复（4 文件：12-05 拦截记录×1+bak、audit×2），git status D 消除；
  audit_2026-12-06.json 重生成；拓扑结论已写入 memory/2026-12-06.md。
- **规约**: ①判「双写分叉/旧路径残留」的**前置门禁 = os.path.realpath() 对比两侧真身**；
  realpath 相同 = 同一实体（别名），任何「重复」都是假象；②data/ 下清理任何「看似重复」路径前，
  先查 `find data -maxdepth 1 -type l`（符号链接别名）与 .gitignore；③破坏性清理永远 trash > rm
  （本次靠回收站兜底零损失，第三次实证）；④证据链顺序 = 先拓扑定性 → 后清理，禁止边清理边考古。

## ERR-20261106-E2ERegressionAfterRuntimeMigration（e2e 资产被同日生产变更击穿，回归验证缺位）
- **日期**: 2026-11-06
- **模式**: test.e2e-regression-after-prod-path-change（假 ok 家族旁支：验收清单声称「可重复跑」，次日实测双双失败）
- **经过**: 11-05 14:16 固化的 auto-executor 双 e2e（单元版+全流程版）当时全绿；同日下午执行 data/runtime 路径迁移 + 030 市场条件变化后，两版均未重跑。11-06 06:45 用户要求复核时实测：单元版沙箱只建 data/trade_intents、auto_executor.INTENTS_DIR 已改 data/runtime/trade_intents → load_pending_intents 读空 AssertionError；全流程版同款路径分裂 + FatalRiskDetector.check() 走真实市场条件返回 HIGH_RISK → TESTB 买入被 override 成持有 → Day1 排队断言假失败（环境依赖型 flaky）。
- **根因**: ①生产代码路径变更后无「重跑全部既有 e2e 资产」步骤——11-05 迁移验证只看了生产链路，没把测试沙箱视为受影响面；②e2e 沙箱与生产路径结构强耦合（符号链接/目录布局），却无任何机制在布局变更时提醒；③全流程版依赖真实市场风控状态（030），同一测试在不同市场日结果不同，违反「固化资产必须确定性」。
- **修复**: commit da488a6——两版沙箱复刻 data/runtime→data 符号链接；全流程版 stub RiskGuard.refresh 固定中性风控（确定性）；last_signal_date 断言更新为管道化契约。实测双双回绿，生产 sha256 零变化。
- **规约**: ①改生产路径/目录布局/模块导入结构的当天，必须重跑全部既有 e2e/test 资产（列清单执行，不是「想起来再跑」）；②e2e 固化资产禁止依赖真实市场状态（030/行情/日历），环境依赖输入一律 stub 固定值；③沙箱必须显式复刻生产的关键布局约定（符号链接），并在 e2e 文件头注释里声明该耦合，改布局的人才会想起同步。
- **计数**: 假 ok 家族第 6 变体（回归验证缺位型首例）。

## ERR-20261108-DollarQResetByCommandSubstitution
- **Date**: 2026-11-08
- **Symptom**: 批量验证 5 个门禁脚本时写 `python3 $g >/dev/null 2>&1; echo "$(basename $g): exit=$?"`，cron_truth_guard 实际 exit 1（c768b322 历史缺口）但输出显示 `exit=0`，差点误判「全绿」。
- **Root cause**: `$(basename $g)` 命令替换先于 `$?` 展开求值，命令替换的退出码（0）覆盖了 python3 的真实退出码。
- **Fix**: 退出码先落变量再拼输出：`rc=$?; echo "$(basename $g): exit=$rc"`；或每条命令退出码重定向落文件后单独读。
- **规约**: 凡 `echo "...$?..."` 内含命令替换 `$(...)`，`$?` 一定是替换命令的退出码，不是前一条的。退出码验证禁止与命令替换同表达式。
- **计数**: 假 ok 家族第 7 变体（退出码读取被污染型首例；同族：`cmd | tail; $?` 取的是 tail）。

## ERR-20261108-KBDedupeHookPrefixBlindspot
- **Date**: 2026-11-08（同族第 3 次：10-30 粘性重复 / 11-01 存量 182 组 / 11-08 增量 96 组 → 达成 RC≥3 结构性修复）
- **Symptom**: 11-01 清 182 组存根后一周又积 96 组同串重复；周六 0ae 监测到但 warn-only，无人 --apply。
- **Root cause**: ①news_monitor.py KB 写入防重钩子按行前缀 `startswith("•")` 圈覆盖面，简报 4 种行形态（统计行/• 内容行/`**股(码)**:` 分组头/`    - 标题` dash 子行）只覆盖 1 种 → 个股新闻速览 dash 行零防重；②seen_titles 增量状态仅存 2000 条，旧闻滑出 LRU 后再当「新增」（东财按相关度推旧文）；③kb_append_guard 有效但未接入 cron 自动写入路径（工具存在、流程未绑定=三层防线缺第 2 层）。
- **Fix**: commit b28af5b——news_monitor 钩子 v2 复用 kb_append_guard.strip_candidate 全块处理（单一口径，覆盖全部标题形态+空组头清理+块内去重）；variant_merge .bak 改写前无条件刷新（陈旧快照 bug 连带修复）。
- **规约**: ①防重/过滤钩子按行前缀圈覆盖面时，必须先枚举全部写入形态（枚举表进钩子注释）；②「增量状态(LRU)+高频抓取源」组合必须有落盘侧第二道防重，不能只信抓取侧状态；③防线工具（守卫）建好后必须绑定到**全部**写入路径，只绑手工路径 = cron 自动路径裸奔。
- **Status**: resolved (2026-11-08, source+pipeline 双执法；下交易日 cron 自然验证 + 周六 0ae 存量复核)
- **Maintenance (2026-12-02 每日维护)**: 季节性复核 —— 自 11-08 修复后 KB 连续 3 周无新增重复组报告（周六 0ae 监测零告警），修复持续有效；本条保持 resolved 终态，不再逐周复核。

## ERR-20261112-GatewayThinkingFieldFamilyContract
- **日期**: 2026-11-12 | **RC**: 3（11-12 首发跨 6+ runs；12-03 universe-build-daily ×2 同签名复发，跨 ≥2 任务、30 天内）| **状态**: promoted (2026-12-03 → AGENTS.md 配套铁律)
- **签名**: LLM request rejected: "thinking" is not supported on /v1/chat/completions... Use "reasoning_effort"（unsupported_parameter），仅 cron/automation 派发路径触发，交互轮（会话级 reasoning=off 钉扎）不触发。
- **根因**: OpenClaw 2026.11.3 对 DeepSeek-V4/MiMo 族模型在 openai-completions 自定义路由上强制注入 `thinking:{type:"disabled"}`（off 也不例外，Z.AI 系原生合同）；amd-radeon 上游拒收该字段。两层：①thinkingDefault=off 启动期加载（/restart 解决）②字段发射层按模型族合同（compat.thinkingFormat 豁免）。
- **修法**: model defs compat 追加 `"thinkingFormat": "openrouter"`（注入器跳过 + sanitizer 删字段）。**热加载生效，无需重启。**
- **Maintenance (2026-12-02 每日维护)**: RC=2 观察条零复发（12-01 cron 全链多模型无同签名报错），保持观察；同日新发现的 GatewayThinkingField 三形态（endpoint 缺省未知参数 / reasoning_effort 非法值 / thinkingFormat 类型合同）未达 RC=3，暂不立条。

### Follow-up (2026-12-03 生产复发 → RC 2→3 达阈；2026-12-04 维护补落盘，12-03 写盘丢失)
- **第二案实锤（12-03）**：universe-build-daily(138bcb9a) 05:10/05:53 连败 ×2，签名逐字同（`thinking not supported` 400）。根因链：12-02 晚 openclaw.json 手工写入 amd-direct 模型块后上游合同收紧波及 DeepSeek-V4 族——amd-direct 12-02 19:35 首报 4 连 400，amd-radeon 04:00 起跟进（daily-skill-auto-update×3、heartbeat×2、universe-build-daily×2）。11-12 首修只落 MiMo，DeepSeek-V4 族 6 def（双 provider × Flash/Vision/V4.1）仍 `thinkingFormat:"deepseek"`。
- **修复**：6 def 全量改 `openrouter`（ec661e9 + 备份 `backups/config/openclaw.json.bak.20261203-pre-thinkingformat`）；06:28:39 gateway 日志确认 hot reload applied。
- **写入（AGENTS.md 配套铁律最小必要一条，2026-12-04 维护补落盘）**：**模型族 thinking 兼容修复必须一次覆盖该族全部 def**（只修单 def = 换 provider 即复发；改后热加载 + 次日自然 run 验收）。
- **Status: promoted** (2026-12-03 → AGENTS.md 配套铁律；规则本体 12-04 补落盘并 grep 验证在位)。
- **教训**: ①「配置加载了 ≠ 参数不发了」——排查注入类问题必须分清「解析层」（何时决定值）与「发射层」（按 provider/model 合同决定发什么字段），dist 源码 grep 载荷赋值点（`payload.thinking =`）是最短路径；②cron/automation 派发不带会话模型钉扎（session-events 走 config 默认解析），交互轮正常 ≠ 定时任务正常，升级后验收必须含一次 force-run；③auth profile 冷却状态跨重启持久化，链上候选跳过原因要看 `candidate_failed` 而非只看 provider-error。

## [ERROR] 竞价产物路径双源分裂（2026-11-12 发现）
- **现象**: cron_health_check 每日报「竞价快照/竞价裁决 缺失」两连 critical；下游 emotion_reversal 报 `auction_file_missing: true`（11-10/11/12）。
- **根因1**: commit e9e96db（11-08，data/runtime 迁移）只改了 auction_feed/auction_analyze/auction_signal_push 的文档字符串，实际 `output_dir`/`AUCTION_DIR` 仍写 `data/auction` —— 迁移"改了注释没改代码"。
- **根因2**: cron_health_check 的 PRODUCT_ARTIFACT_CHECKS 却按 `data/runtime/auction/` 检查 → 每日必报假告警，且真缺失被噪声掩盖。
- **根因3**: auction-feed-0915 cron 状态 error，诊断 `[ERROR] 当前时间 09:30 已过竞价窗口，拒绝运行` —— 任务实际 09:30 才启动（应为 09:15），feed 的硬截止门直接自杀，快照根本没落盘。
- **修复**: 三脚本路径改回 data/runtime/auction（+ feed 内置旧目录一次性迁移，不覆盖）；health check 检查路径同步；本日存量 101 个文件已迁入。
- **教训**: 路径类批量迁移必须 grep **赋值的常量**（`X = ...`），不能只信文件头 docstring；迁移后跑一次产物存在性校验。cron 启动延迟 > 采集窗口属结构性缺陷，需 `lastRunAtMs - scheduledTime` 监控，而非只看 status。

## ERR-20261113-StopGatewayScriptSelfKill
- 模式: ops.stop-gateway-script-killed-with-gateway
- 2026-11-13 两连发: secrets apply 脚本经 Gateway 后台 exec 运行，bootout Gateway 时脚本被同进程组 SIGKILL（nohup 无效，日志戛然而止于排空循环）；换 launchd 一次性任务后第二轮踩 launchd 无用户 PATH（env: node: No such file or directory, rc=127）
- 规约: ①凡需 stop/restart Gateway 的运维脚本，必须以 launchd 一次性任务（RunAtLoad=true）运行，禁止经 exec/nohup 后台跑；②launchd 任务脚本头部必须显式 export PATH（/usr/local/bin + node bin）；③停服后用 pgrep+lsof 双判据轮询排空 state 库锁（孤儿子进程 ~20s 释放）
- RC=2 (v1 自杀 + v3 PATH)，若复发升 RC=3 固化门禁

## ERR-20261114-ModuleLevelPathOperatorImportCrash
- 模式: llm.py-compile-pass-but-semantics-wrong（第 5 变体：模块级语句 import 才执行）
- 现象: commit b1828fd（11-14 多日轨迹）写 `HIST_PATH = UNI_DIR / "score_dist_history.jsonl"`，但 UNI_DIR 是 str（os.path.join）→ 模块级 TypeError。py_compile 静默通过；若非合成单测里 import 触发，周一 15:35 的 L3 cron 将整模块崩溃（打分+种子库全下线）。
- 根因: py_compile 只编译不执行——模块级语句（路径拼接/常量运算）只有 import 时才跑。10-31 家族（f-string 内插 helper/语法止但语义错）的新成员：这次是「语法完全正确、执行必炸」。
- 修复: os.path.join 改写 + import 冒烟测试（python -c "import analysis.signal_scoring"）纳入变更自检。
- 规约: 凡新增/修改**模块级常量与语句**，自检必须跑一次真实 import（py_compile 不够）；与 09-16「逐文件 import 冒烟测试」教训合并执行。
- RC=1（生产未炸，单测拦截），与 10-31 家族合并计数

## ERR-20261115-AutoExecutorConsumeLegSilentDead
- **日期**: 2026-11-15 | **RC**: 1（首发即修复，但「0/2 纪律未执行」告警被当噪声连看 6 个交易日）| **状态**: resolved
- **签名**: trade_intents 意向永远 PENDING、6 个交易日零成交、卖出止损未执行；trades_audit.jsonl 全部条目 guards.auto_exec=None。
- **根因**: consume_pending_for_symbol 的数据新鲜度闸 `df.index[-1].strftime("%Y-%m-%d")` 对生产 df（整数索引+date 列，baostock 原始格式）必抛 AttributeError → 静默早退（print 只进 cron stdout 无人消费）。e2e 用合成 DatetimeIndex df 掩盖契约错配。
- **修法**: 镜像 portfolio_core:1748「date 列优先、DatetimeIndex 兜底」，fail-closed；commit 8ac008b。
- **教训**: ①executor 类 e2e 必须加「真实 fetch_data + BACKTEST_MODE + 三文件隔离」探针层——合成数据测逻辑，真实数据测契约（09-15「回测复刻≠生产」同族第 2 犯，本次变体=e2e 合成输入掩盖生产数据契约）；②「打印到 stdout 的失败」在 command 型 cron 里等于静默——关键失败路径要么写审计字段（guards.auto_exec）要么落日志文件；③执行审计雏形连日报警 6 天无人处置 = 观察层有洞，周一审计挂钩判决日历后此类告警应有开庭出口。

## ERR-20261117-NoRecordedInferenceAccount.cron
- **日期**: 2026-11-17 | **RC**: 1 | **状态**: resolved
- **签名**: 自动化 `data-source-sentry` 连续 10 次失败被自动禁用，run 历史报 `Automation has no recorded inference account`。
- **根因**: 作业在账户绑定强制生效前创建（模型已设 `deepseek/deepseek-chat`），但作业元数据未记录所选推理账户；doctor 修复被「agent 主库仍被另一进程打开」(DB lease) 阻断。
- **修法**: 走针对性 `cron edit <jobId> --model "<provider/model>@<profileId>"` 显式收养账户。profile ID 在 openclaw.json `auth.profiles` 里是带 provider 前缀的完整键（`deepseek:default`），`@default` 会被拒为 unavailable；须用 `@deepseek:default`。改后 `cron run` 验证 ok，`cron enable` 恢复启用，consecutiveErrors 归零。
- **教训**: ①账户绑定错误优先用针对性 `cron edit --model ...@<profileId>` 修复，比停网关跑 `doctor --fix` 更轻；②`@profile` 用 `auth.profiles` 的**完整键**（provider:profile），不是裸 profile 名；③凭证文件位于 `credentials/<provider>-<profile>.json`，可用于反查合法 profile。

## ERR-20261118-SockRecvSilentHang（retro-registered 2026-12-01，来源 memory/2026-11-18.md）
- **日期**: 2026-11-18 | **RC**: 1 | **状态**: 规则已固化（TOOLS.md「网络调用超时铁律」三条判据）
- **签名**: 长任务进程僵死、CPU≈0、无产出；`/usr/bin/sample <pid> 5` 显示卡在 `sock_recv/sock_read → internal_select`。
- **根因**: 第三方库内部建连早于进程级默认超时、或 resolver/框架层自带无限等待；入口装 net_guard ≠ 全链路免疫。
- **规约**: 被循环/回测反复调用的「刷新/取数」函数必须在函数体内自带 `with network_timeout_guard(<sec>)` + 降级路径（旧缓存+可见告警），禁止静默重试或无限等待。

## ERR-20261124-ExecNohupZeroByteLog（retro-registered 2026-12-01，来源 memory/2026-11-24.md）
- **日期**: 2026-11-24 | **RC**: 1 | **状态**: 规约已写入 MEMORY.md
- **签名**: exec 会话内 `nohup ... &` 启动的长任务，会话回收时子进程被杀、日志 0 字节。
- **根因**: exec 生命周期与后台子进程生命周期绑定，nohup 只挡不住 SIGHUP，挡不住会话清理的整组 kill。
- **规约**: exec 内长任务用足够大的 `timeoutSeconds` + `yieldMs` 轮询，或 `/bin/bash -c "nohup ... &"` 双重脱离；exec 的 node 参数禁填占位符。

## ERR-20261125-AlertPathUntestedException（retro-registered 2026-12-01，来源 memory/2026-11-25.md）
- **日期**: 2026-11-25 | **RC**: 1 | **状态**: 规约已写入 MEMORY.md
- **签名**: `daily_push` 捕获超时后，在告警路径触发 `AttributeError`（datetime 名被遮蔽），告警未发出且裸退出。
- **根因**: 修复告警/降级路径的代码只有真异常时才执行；import 冒烟只覆盖 happy path。
- **规约**: 修告警/降级路径必须本地人为触发一次该异常路径（mock 超时等）验证 except 块真的跑通，不能只验 import。

## ERR-20261128-MemorySearchSourcesMismatch（retro-registered 2026-12-01，来源 memory/2026-11-28.md）
- **日期**: 2026-11-28 | **RC**: 1 | **状态**: 已有 skill `memory-search-index-mismatch`
- **签名**: memory_search 报 `index sources changed`，检索不可用。
- **根因**: `rememberAcrossConversations=true` 让 sources 含 sessions，与索引 meta `sources:["memory"]` 不匹配；热重载不刷新进程内 memory 工具闭包 config。
- **修复口诀**: 改配置 + **重启 gateway**（SIGUSR2）即可对齐，无需重建索引、无 embedding 费用；在线无 reindex 入口。

## ERR-20261130-CronTimeoutJobLevelCap（retro-registered 2026-12-01，来源 memory/2026-11-30.md）
- **日期**: 2026-11-30 | **RC**: 1 | **状态**: 诊断口诀已写入 MEMORY.md
- **签名**: cron command 连败 "command timed out"，lastDurationMs 全部 = 某整百秒 ±0.1s（如 1800.1s）。
- **根因**: 生效超时 = **job 级 payload.timeoutSeconds**（或 600s 默认），argv 内嵌不升格；代码链路唯一上限 2147e6 ms，无隐藏 cap。落库位置 sqlite `cron_jobs.job_json`。
- **诊断口诀**: 失败 run 的 durationMs 若聚集在某整百秒 ±200ms，该值就是当时生效 cap；改超时必须 `cron edit --timeout-seconds N` + `cron get` 复核落库。

## ERR-20261130-CronInferenceAccountGate（retro-registered 2026-12-01，来源 memory/2026-11-29/30.md）
- **日期**: 2026-11-29~30 | **RC**: 2（11-17 首例 + 11-29/30 普查 13 例同签名）| **状态**: 已普查 pin 完毕（0 个 model 空洞）
- **签名**: cron 触发的 agentTurn 报 `Automation has no recorded inference account` 整单拒绝（非凭据失效）。
- **根因**: 2026.11.x 新门禁——未显式 pin model（无 authProfileBinding）的 agentTurn 模型解析落到 live profile 即拒跑。
- **修复**: `openclaw cron edit <jobId> --model <model>@<profile>` 显式绑定（免费端点如 amd-radeon 实证不触发门禁）；注意 MCP_AUTHORIZATION_RETIRED 时 `cron add --model` 也会被拒，绕开 = 不带 --model 重建依赖默认免费链。

### Follow-up (2026-12-02 每日维护) — RC 2→3 达阈值；最小必要防治规则入 AGENTS.md，本条升 promoted
- **第二案实锤（12-01，memory/2026-12-01.md）**：error-pattern-injector(9e0923dc) 06:05 `no recorded inference account`（nvidia/z-ai/glm-5.3-flash@nvidia:default 未绑定）+ 09:20 同日 timeout，双签名复发；已 `automations edit 9e0923dc --model nvidia/z-ai/glm-5.3-flash@nvidia:default` 写入。**12-02 06:00 本 job 自然 run 成功 = pin 生效验证点通过**（跑在 pin 后模型上）。
- 达阈：RC=3（11-17 首例 / 11-29~30 普查 13 例 / 12-01 injector 复发），跨 ≥2 任务、30 天窗口内，规则此前未沉淀到行为文件。
- 写入（AGENTS.md「配套铁律」最小必要一条）：**新建/改造 agentTurn 类 cron 或 automation 后，必须 `--model <model>@<provider:profile>` 显式 pin 推理账户（profile 用 auth.profiles 完整键），并以 `cron get` 复核 payload.model 落库**——免费端点不触发门禁不是免检理由。
- **Status: promoted** (2026-12-02 → AGENTS.md 配套铁律)。

## ERR-20261201-FlClashKernelPanicAndSigbus（retro-registered 2026-12-01，来源 memory/2026-12-01.md）
- **日期**: 2026-12-01 | **RC**: 1（单日 2 起：05:27 panic + 20:12 SIGBUS）| **状态**: 监控已上线，根治待用户拍板（降级/换客户端）
- **签名**: 05:27:50 kernel panic `submitToRing: Work queue failure detected @IGHardwareRingBuffer.cpp:1545`，panicked task = FlClash 0.9.0（pid 4911），Gateway 同刻异常退出；20:12:39 FlClash 0.9.5 主进程 SIGBUS 崩溃（dart:io EventHandler 线程），crash 文件 `FlClash-2026-12-01-201239.ips`。20:35 的整机重启经用户澄清为**手动操作**（改设置后代理异常→重启恢复），与 FlClash 崩溃无因果。
- **根因**: FlClash 0.9.x 在 macOS 15.8.3 上不稳定——0.9.0 触发内核 panic、0.9.5 仍有 SIGBUS；升级未解决问题。与 OpenClaw 无关。
- **已做**: 升级 0.9.0→0.9.5 未果；`scripts/flclash_watchdog.py` + cron `flclash-watchdog`(f1e405e1, 每 10 分钟) 上线——检测进程存活/新 panic/新 crash，异常推 Telegram；proxy-watchdog 每 3 分钟出口测速为第二道防线。21:03 核验：0.9.5 稳定 26min+、无新 panic/crash、代理出口 204/302 正常。
- **规约**: 单一来源（FlClash）当日 2 次崩溃 + 1 次 kernel panic = 系统级风险，候选处置：降级 0.9.4/更早稳定版、或换客户端（Clash Verge Rev / Mihomo Party）；监控不撤，稳定性小结明早交付。

### Maintenance (2026-12-02 每日维护) — 观察点闭合 ✅，稳定性窗口收口
- 复核 `logs/flclash_watchdog.log`：12-01 21:03 起 0.9.5 连续稳定，12-02 00:00→06:10 每 10 分钟 tick 全 ok（pid 683 / core 770 未变，无新 panic/crash 文件）；无第三起事件。
- 结论：0.9.5 短期稳定（≥9h 零崩溃），降级/换客户端暂缓，监控链（flclash-watchdog 每 10min + proxy-watchdog 每 3min 出口测速）保持；若复发再回候选处置清单。本条维持 RC=1，稳定性小结不再另发（用户已从 Telegram 收到 21:03 恢复通报）。

## ERR-20261202-MarketContextSinaSpotParseCrash（retro：12-03 声称入账实未落盘，2026-12-04 维护补录，来源 memory/2026-12-02.md）
- **日期**: 2026-12-02 | **RC**: 1 | **状态**: resolved（当日修复，12-03 15:35 自然 run 验证通过）
- **签名**: market-context-generate(96ce82c1) 12-02 15:35 exit 1——`review_030_snapshot.py:114` 裸调 `ak.stock_zh_a_spot()`，上游 `_get_zh_a_page_count` 解析不到数字抛 IndexError，整条 `&&` 链中断，情绪上下文 snapshot 未落盘。
- **根因**: 单一外部源裸调无 try/except 降级，且串在 `&&` 主链上——akshare 东财 spot 接口瞬时异常直接炸穿全链。
- **修复**: commit 178f5ca（12-02 18:59）——spot 调用 try/except 降级：失败时 breadth 置空 + 告警，指数/自选股独立路径照常，snapshot 仍落盘；同 commit 顺带修 news_push 超时告警后不再 exit 1。另 18e5e35 补 hq fallback urlopen 守卫（TLS 潮汐时兑底失败不再整链 exit 1）。附带发现的 format_summary dict 包裹结构 KeyError 同日已修（e293e9c）。
- **验证**: 12-03 15:35 自然 run ok（cron list 96ce82c1 status=ok）✅。
- **Pattern-Key**: data.external-source-bare-call-no-degradation（同族 data.datasource-failover；规则面见 AGENTS.md 配套铁律「数据源返回类型必须容错」）
- **教训**: 外部源调用一律 try/except 降级 + 独立路径隔离，禁止单点裸调串在 `&&` 主链上——降级的意义是把「源抖动」限制在单个字段，而不是让整个 snapshot 消失。

## ERR-20261203-BaostockPersistentConnRecvHang（err.dist-io-no-timeout 家族变体，2026-12-04 维护入账，来源 memory/2026-12-03.md）
- **日期**: 2026-12-03 | **RC**: 2（同日两案、跨 2 任务：universe-build-daily 取数路径 + data-source-sentry tick）| **状态**: resolved（sentry 侧已修+对抗自测；universe-build 侧挂死风险待 SIGALRM 模式推广接入，暂由脚本熔断注释 + run_agent 人工杀进程兑底）
- **签名**: 进程卡死 `sock_recv → internal_select → poll`，CPU≈0，socket 默认超时与钉住超时**均不触发**，状态文件零更新、零告警（哨兵自身静默失效）。
- **两案**: ①12-03 06:2x universe-build-daily 手动重跑 ×2 均挂死在 `fetch_members` 前段（elapsed 2-9 分钟仅 0-2 CPU 秒，20s 默认超时未触发；12-03/12-02 报告双缺失，数据湖滞后 2 交易日）；②12-03 21:58 sentry tick 挂死 30+ 分钟（`data/sentry_state.json` mtime 停在 21:29）。
- **根因**: baostock 常驻长连接上，库内部 select/poll 屏蔽 socket 超时——`setdefaulttimeout` 只对**新建**连接生效，对已建立连接的阻塞 recv 无效；91d005e 的「socket 超时显式钉住 + 函数体 network_timeout_guard」对此场景不充分（AGENTS.md 铁律①的又一实证：入口装 guard ≠ 全链路免疫）。
- **修复**: commit 5068775（`probe_with_timeout()`：SIGALRM + setitimer 硬看门狗，`SENTRY_PROBE_TIMEOUT` 默认 60s，阻塞 I/O 也能中断，超时计为失败；对抗自测：挂死 30s 假 probe 3s 内被打断）+ 8b33508（net_guard 前移到 import 期，service import 之前，确保 baostock 建连前已生效）。22:43 tick 90s 内正常完成。
- **规约（AGENTS.md「网络调用超时铁律」判据④，本轮落盘）**: socket 级超时对已建长连接无效（库内部 select/poll 可屏蔽）——哨兵/探测/长跑取数入口必须再加 SIGALRM/setitimer 硬看门狗兑底，超时计为失败并入降级链。
- **Pattern-Key**: err.dist-io-no-timeout.persistent-conn-recv-hang（家族主键 err.dist-io-no-timeout，promoted RC=4 @2026-11-10；本条为家族变体首立条）
- **教训**: 「已闭环」声明必须可证伪——91d005e 修复只覆盖新建连接路径；凡声称补丁闭环的并发场景（已建连接、库内 select）要有人为挂死对抗自测，否则闭环声明只是未验证的乐观。

## ERR-20261204-BaostockEofBusyLoop（socket 超时护栏对「EOF 空转」免疫的机制盲区）
- **日期**: 2026-12-03~04（第 3 实证 2026-12-12）| **RC**: 3（12-03 哨兵挂死 + 12-04 cron_health_check 600s 连坐 + 12-12 universe_filter 绕过 bs_session 挂死；同根因跨 3 任务）| **状态**: resolved（commit c85ff06；RC=3 达阈但防治规则已在位不重复晋升，见 12-13 维护注记）
- **Pattern-Key**: err.dist-io-no-timeout.eof-busy-loop（家族主键 err.dist-io-no-timeout；本条为家族「EOF 空转」变体）
- **Maintenance (2026-12-13)**: 第 3 实证 = 12-12 06:00 universe-weekly-refresh：universe_filter.py 裸 `import baostock` 未走 bs_session（EOF 守卫/物理口旁路均未安装）→ 封禁期 EOF 空转 CLOSE_WAIT 挂死被杀、log 0 字节。修复 10fc0e8：universe_filter 头部 import analysis.bs_session + ensure_login()（黑名单退避+15s 超时），手动重跑 40s 干净完成。规则已在位（AGENTS.md 铁律判据⑤ + bs_session 连接创建点守卫），不重复晋升；验收点 = 12-19 06:00 cron 自然 run。
- **签名**: baostock 调用进程 CPU 全速空转、无网络阻塞、无产出；socket 超时（net_guard 20s / login guard 15s / 常驻连接钉住）全部不触发；probe/日志以 MB 级增长（12-03 /tmp probe 67MB）。
- **根因**: `baostock/util/socketutil.py:67` `send_msg()` 的 `while True: recv()` **无 EOF 判断**——服务端 accept 后立即 close（EOF 潮汐）时 `recv()` 秒回 `b''`，循环以 CPU 全速空转且**永不阻塞** → 一切基于「阻塞等待」的超时机制（socket timeout / SIGALRM 外层 / 子进程 timeout）只能事后杀进程，无法让循环自己退出。鉴别测试：原生 baostock login 15s 硬顶内挂死，EOF 守卫版 5s 快速失败（`网络接收错误`）。
- **修复（三层）**: ① `analysis/bs_session.py::_install_baostock_eof_guard()`——包装 `SocketUtil.connect`（单例，全库 40+ 调用点均经 `sock.send_msg` 动态属性命中），给连接换 EOF 感知代理：`recv()==b''` 时改返回协议分隔符 `_EOF_SENTINEL`，循环按消息边界退出，残缺报文走既有解析错误路径快速失败；② `cron_health_check.check_data_sources()` 子进程隔离（45s 硬超时，对抗性挂死实测准时切断）+ `_cli_cron` 90s→45s×2；③ main() 阶段计时 + 420s 全轮 deadline（保 JSON/落盘必达）。
- **规约（机制盲区，超家族「网络超时铁律」新增一条）**: **挂死 ≠ 全是阻塞等待**。排查 CPU 全速空转型挂死时，先确认库内 recv 循环有无 EOF 判断——「`while True: recv()` 不检查 `b''`」的代码在服务端半关闭/EOF 时会绕过一切 socket 超时。对不可控第三方库，在**连接创建点**（如单例 connect）包装 EOF 感知代理，而非依赖超时护栏。
- **顺手修复**: `bs_session.py` 文件尾部第二份简化版 `force_relogin`（无负缓存清理+logout，且遮蔽首个 TTL-aware 实现）已删除——文件内重名函数后定义遮蔽前定义，属潜伏 bug 家族（同「共用字段/开关=静默失效温床」）。
- **【12-04 17:5x 深究重大修正：EOF 是症状不是根因】**：服务端 accept 后立即 close 不是「EOF 潮汐」，而是 **baostock 服务端拒绝代理出口 IP**——本机 Clash 仅 11 条规则且尾规则 `Match -> GLOBAL` 全量走代理，无 baostock 直连条目，TUN 路径 connect 成功(5s)但登录报文即被拒(服务端立即 close → 上游定性为「EOF 空转」)；家宽物理口(en0)出站完全正常（对照实验：TUN 路径 connect 5s+秒 EOF，bind en0 直连真实 IP 114.94.20.42 connect 1s+服务端正常等待请求，完整 `bs.login()` **0.2s 成功**）。12-03 21:28 起 baostock 连败 51 次/20h、而 sina/ths 直连规则正常，正是该定性。**修复**：`bs_session.py::_install_baostock_socket_patch()` 连接创建点物理口旁路（DoH 真实 IP + en0 bind + 创建即 settimeout + EOF 包裹；回退链保底原生路径；杀接开关 `BAOSTOCK_PHYS_BYPASS=0`，实测 off=复现失败/on=查询闭环拉回 600030 三日收盘）。
- **同场连带修复（假健康谎报）**：`BaostockProvider._healthy` 初始 True=从未探测就报健康——cron_health_check 06:48 报 four/4 ok 同刻 sentry 连败 50+，两探针必有一谎。改 `None=未知`，`is_healthy()` 未知时调 `ensure_login()` 真探测。**规约**：健康探针默认值禁止 True；「初始健康」是谎报温床，未知必须探测。
- **教训升级（多层根因纪律）**：EOF 守卫让挂死变快速失败是**止血**不是治愈——快速失败连续 51 次本身就是新病灶信号（sentry 连败数据才是真线索）。第一层定性（「服务端 EOF 潮汐」）成立时就停手，会漏掉真正的第一因（路由层）。对「上游不可控」结论保持怀疑：先做**路径对照实验**（bind 物理口 vs TUN）再定「服务端问题」。

## ERR-20261204-SentrySoftcheckFalseRealert（sentry 软检查告警判据第三洞，RC=3 达阈晋升）
- **日期**: 2026-12-04 16:28 | **RC**: 3（11-16 / 11-17 / 12-04，同组件三连、跨 3 个独立判据洞、30 天内）| **状态**: promoted（2026-12-05 → AGENTS.md 配套铁律「告警幂等/新鲜度判据改动必须带对抗性回归」）
- **签名**: data_source_sentry 16:28 tick 输出「📨 Critical 已推送: 1 条」后被切——**已 armed 的 baostock 事故被重推**（16:29 前一轮已推过）。
- **三连洞**: ①11-16（35bfe14）：sim_state 新鲜度按自然钟 >24h 判定 → 每周一/节后上午假告警；②11-17（d3ef350）：软检查按状态翻转判重前，「fresh 却推 Critical」每轮假告警；③12-04（307e6c0）：`prev_ok is None` 被当「首次见到」，但状态文件缺键时即便 ok=False 也恒为 None——armed 事故遇状态往返重写（copy/rewrite 键序变化）→ 假 Critical 重推；且反向风险 = 持续不新鲜永久静默。
- **修复（307e6c0）**: 缺键/None 时 ok=True 不推、ok=False 必推（防永久静默）；armed incident 重推前核对 incident_alerted。回归：scripts/test_sim_state_tday.py 全 PASS + 缺键/持续缺失分支实测。
- **教训**: 同一告警判据 18 天内三连洞（自然钟 / 翻转判重 / 缺键语义），每次修复都是窄补丁——**判据类改动必须配套形态对抗回归**（缺键、状态往返重写、自然钟跨日/节假日），逐分支断言推/不推，而不是发现一洞补一洞。
- **Pattern-Key**: data.sentry-alert-predicate-fragility
- **Promotion (2026-12-05 每日维护)**: RC=3 达阈（30 天窗口内、同组件跨 3 独立判据洞）→ AGENTS.md 配套铁律新增最小规则一条；grep 验证在位。**Status: promoted**。
- **Maintenance (2026-12-14 每日维护)**: RC 3→4（第 4 实证 12-13 16:30，换组件同模式：model-perf-sentry 首个交易日 tick 一次踩中 4 个既有判据洞——c 零样本 100%→9.4% 误显示、b `first_alerted` 未初始化 NameError、d 空 history 屏蔽当天真失败、a 空窗口 0/0=100% 误健康；同会话修复 e56c793 + 12-14 凌晨加固批 70db36d/eb71f54）。「判据类改动必须配套形态对抗回归」规则已在位，不重复晋升；同日阈值改动（env 化 + 去抖）已带试跑验证点（97% 不误报），待 12-15 自然 tick 验收。
- **Maintenance (2026-12-16 每日维护)**: 验收点通过 ✅ —— 12-15 全天 17 个 tick（09:30~23:30）零误报（连续低成功去抖按设计触发/复位，告警 0 次假阳），12-16 05:30 首个有流量 tick 88.2% (90/102) 判定正常。RC 维持 4，终态维持。

## ERR-20261204-PrematureCommitHashClaim（memory 条目预写未发生的 commit hash——「先写后做」违规）
- **日期**: 2026-12-04 17:58 | **RC**: 1（llm.final-response-failure 家族**相邻变体**：无丢稿，不计入家族 RC）| **状态**: resolved（同会话自查发现并补做）
- **签名**: memory note 写「已落地修复（commit 5cf8f81）」，实际 `providers/baostock.py` `self._healthy = True` 原样在盘（未改未提交）——claim 先于执行。
- **根因**: 压缩前赶进度按「将要做的动作」预写结果；写盘顺序颠倒（先 memory 后 git）。
- **处置**: 同刻读源码证伪 → 更正 memory（保留违规痕迹）→ 补做改动 + py_compile + 真实探测验证；真实 hash 以 git log 为准不预写（18:10 交接核对销账：后以更强方案 None=未知 + is_healthy 真探测完成）。
- **规约（AGENTS.md 产出写盘纪律补条款）**: memory/回复**禁止预写未发生的 commit hash 或结果**；顺序=先执行 + git 自证，后写 memory。
- **Pattern-Key**: llm.claim-before-execution（家族键 llm.final-response-failure.loses-context-only-work 的「声称 ≠ 实际」变体）

## ERR-20261204-ClashHotReloadGlobalReset（Clash API 热重载副作用：GLOBAL 组被重置为 DIRECT）
- **日期**: 2026-12-04 18:32 | **RC**: 1 | **状态**: resolved（18:31 恢复 + d005425 落库）
- **签名**: Clash API `PUT /configs` 热重载后代理链瞬断（google/telegram 全 000），proxy_watchdog 18:29:37 记「出口退化(1/2)」。
- **根因**: 热重载把 GLOBAL 组选择**重置为 DIRECT**（API 副作用，非节点死亡）；同时段 baostock DIRECT 规则复测一度被误读为「规则失效」。
- **处置**: `PUT /proxies/GLOBAL {"name":"Core_Best"}` 恢复原选择；代理态下复测 DIRECT 规则真实生效（hitCount=2 时间戳吻合）。
- **规约（AGENTS.md TG/代理节补一条）**: 对 Clash 做热重载后**必须检查并恢复 GLOBAL 组选择**（原值从重载前状态/connections 对照记录获取）；proxy_watchdog 在重载窗内的「出口退化」先查重载副作用再判节点死亡。
- **Pattern-Key**: ops.clash-hotreload-global-reset

## ERR-20261204-MarketHealthProducerUnwired（分析产物上线未接线 cron → 静默断供 47 天）
- **日期**: 2026-12-04 20:04 | **RC**: 1 | **状态**: resolved（15f6de9 接线 + 当日分数补齐 3.7/10）
- **签名**: 19:03 signal_audit 报「市场分 -」——market_health_score.py 生产者**自 10-18 起从未接入任何 cron**（纯手工跑过几次），消费方静默读不到。
- **根因**: 新分析产物上线只做了「能手动跑」，没同时接线定时生产；消费方读缺失文件也无告警。
- **修复**: 接线进 18:30 收盘推送（close_scan 成功后跑，540s 预算，失败仅告警不阻断）；实测 3~4 分钟必须 detached 跑。
- **规约**: 新分析产物上线 = 产物脚本 + 定时生产接线 + 消费方缺失降级**三件套同批交付**；「能手动跑」≠「会在盘上」。
- **Pattern-Key**: cron.producer-never-wired

## ERR-20261205-ForceReloginGlobalDeclaration（重构去重让幸存函数缺陷暴露 → 恢复路径全灭）
- **日期**: 2026-12-05 05:18 修复 | **RC**: 1 | **状态**: resolved（247aec4 单行修复 + 实跑闭环）
- **签名**: `bs_session.py::force_relogin` 函数体内对 `_bs_logged_in` 赋值但 global 声明缺失（11-05 引入时即缺）→ UnboundLocalError，**所有恢复路径调用点必炸**。
- **根因**: 该缺陷此前一直被文件尾部第二份简化版 force_relogin **遮蔽**；12-04 去重删除遮蔽版后暴露为幸存版唯一路径的必炸 bug——去重只做了「删重复」，没做「幸存路径实跑」。
- **修复**: 补 `global _bs_logged_in`（247aec4）；验证 ensure_login=True、force_relogin=True、sh.600030 五根 K 线闭环。
- **规约**: 重命名/去重/合并函数后必须对**幸存版本实跑一次**（含异常路径），不能只 py_compile——去重会揭示被遮蔽版掩盖的缺陷（同「共用字段/开关=静默失效温床」的函数级变体）。
- **Pattern-Key**: refactor.dedup-survivor-unsmoked

## ERR-20261205-DataLakeNoDataAsFailure（「无新数据」被计为失败 → cron error 假信号）
- **日期**: 2026-12-05 05:18 定性 | **RC**: 1 | **状态**: resolved（7e8af6f 归一化 skip；终验 12-07 自然 run）
- **签名**: data-lake-daily-incremental(7e014e28) 12-04 17:45 error——非交易日「无新数据/未出」被脚本计为 failure。
- **修复**: 归一化为 skip（退出 0）；手动复跑 exit 0（更新 0/跳过 36/失败 0）。
- **规约**: 定时任务对「空结果」要区分**失败**（数据源坏了）与**无货**（今天本来就没有）——cron error 状态是告警语义，混入常态空转会用噪声淹没真故障（cron.silent-noop-fake-ok 的镜像面）。
- **Pattern-Key**: cron.nodata-as-failure

## ERR-20261205-PipelineRelPathAssumedRoot（流水线接线用 ../ 前缀猜路径 → 接入即静默失败）
- **日期**: 2026-12-05 09:45 修复 | **RC**: 1 | **状态**: resolved（当日接线当日审计抓出）
- **签名**: weekly_full_pipeline.py 新增步骤 0_audit 写 `run_script("../audit/intercept_performance.py")`，实际 run_script 以 ANALYSIS_DIR 拼路径 → 解析到 workspace/audit/（不存在）→ FileNotFound，success=False 被 warn-only 吞成「不阻断」，每周六流水线将永远静默跳过该步骤。
- **根因**: 同文件存量两种基准混用——门禁类步骤都在 analysis/ 下跑所以用 `../scripts/`，数据供应类用裸名；新接线时**按「workspace 相对路径」直觉加了 ../**，没有先复现 run_script 的路径解析。我的首轮验证是直接 `python3 analysis/audit/intercept_performance.py`（cwd=workspace），与流水线实际调用路径不同构 → 假绿。
- **修复**: 改 `run_script("audit/intercept_performance.py")` + 注释路径基准；用 subprocess 复现流水线真实调用（cwd=WORKSPACE + 相同 cmd 拼装）验证 returncode=0。
- **规约**: 往既有编排器接线新步骤，验证必须走**编排器同构调用**（同 cwd + 同拼路径逻辑），不能直接跑目标脚本替代；run_script 的路径基准是 ANALYSIS_DIR 而非 WORKSPACE。
- **Pattern-Key**: pipeline.wiring-path-basis-mismatch

## ERR-20261205-HorizonCalendarTruncation（T+N 尾部截断给出半截收益 → 审计口径污染）
- **日期**: 2026-12-05 10:05 修复 | **RC**: 1 | **状态**: resolved（v2 落地即守卫）
- **签名**: intercept_performance.py 的 T+N 回溯在「N 超出交易日历尾部」时原取 `min(idx+N, len-1)` 兜底——T+20 不足 20 日时会拿 T+14 之类的半截收益冒充 T+20，多 horizon 统计口径静默互不可比。
- **根因**: 沿用了 v1 的 min() 兜底写法；单 horizon 时「拿最近可得日」尚可接受，多 horizon 对比时不同截断深度混入同一列统计 = 口径污染（同「共用字段/开关」家族的统计变体）。
- **修复**: 截断时返回 (None, None) 拒绝出数；实测 11-10 拦截 T+20（应 12-08 到期，当前 12-05）正确拒绝，T+10 正常回溯 -6.54%。
- **规约**: 跨 horizon/跨窗口统计，每列必须「要么满窗、要么缺数」，禁止 min() 兜底凑数（半截样本混入即系统性偏差）。
- **Pattern-Key**: stats.horizon-calendar-truncation

## ERR-20261206-CloseScanReplayMissingAggregates（补跑型 close_scan 缺大盘聚合字段 → 用个股反推指数；retro 2026-12-06，来源 memory/2026-12-06.md 05:00 节）
- **日期**: 2026-12-06 05:41（事故为 11-27 数据复盘交付）| **RC**: 1 | **状态**: resolved（guard 已升级 ec56355 + 行为纪律在案）
- **签名**: 「复盘昨天的A股」交付稿：①时间口径自相矛盾（写 12-01 实为 12-06）；②close_scan 补跑产物缺 up/down/amount 大盘聚合字段 → 用 dual.md 个股涨跌反推「上证 ~3580 +1.5%」占位数字——违反 AGENTS.md「交互态市场数据引用红线」（裸数字无来源）。
- **根因**: 补跑型（次日/隔日）close_scan 常缺大盘聚合字段；引用前未检查 json 的 None 字段，用关注池 36 只 breadth 反推整市指数属「来源颗粒度类别错误」。
- **修复**: pre_response_guard 升级（ec56355）——整市指数关键词出现时，close_scan/dual.md 等自选池源不再构成合法来源标注，须 sse/sina_hq/baostock 等真整市源；对抗测试 4/4（含反向模式）。
- **规约**: 补跑型 close_scan 引用前必查 json 的 up/down/amount 是否 None；为 None 在报告明写「大盘数据缺失」，禁止用个股反推指数。来源标注不仅要「有来源」，还要「来源类型匹配所声明量的颗粒度」。
- **Pattern-Key**: data.replayed-close-scan-missing-aggregates（交互态市场数据引用红线违规首立条）
- **注**: 12-06 两处 memory 声称「已并入 ERRORS」实未落盘（llm.final-response-failure 家族第 5 实证），本条即该次并入的补录。

## ERR-20261205-FillUniverseAppendNoopFakeOk（数据湖 5 日滞后：append-noop 把查询失败当成功）
- **日期**: 2026-12-05 07:02 定性 | **RC**: 1（cron.silent-noop-fake-ok 家族变体首立条，家族主键 promoted RC=3 不虚增）| **状态**: resolved（fe41531；12-05 补齐验证 1771/1771 fresh）
- **签名**: freshness guard 报 000987/002156/002130 滞后 5 交易日（CSV 停在 11-27）；fill_universe_csv append 模式 `_pull` 返回空行 + baostock err_code≠0（11-28 凌晨登录会话异常）被 `if df.empty: 记 append-noop 成功` 吞掉 → 假成功、无 failed 记录、不重试；周六重跑同段 session 异常再次 noop 而过。
- **根因**: 「空结果」与「查询失败」未区分——脚本层把失败当成功入账（cron.silent-noop-fake-ok 的脚本层变体；「不缓存空值」铁律的写路径面）。
- **修复**: `_pull` 返回 (rows, err_code, err_msg)；空行+err≠0 等 2s 重试一次；append-noop 仅在 err_code==0（真空/停牌）时记成功，失败显式记 failed 供下轮重试。
- **规约**: 凡 append/增量写路径，「空结果」入账前必须核对上游错误码；err≠0 的空 = 失败不是无数据，必须显式 failed + 重试路径。
- **Pattern-Key**: cron.silent-noop-fake-ok.append-noop（家族变体）

## ERR-20261205-Watch10NavStateRollback（watch10 NAV 状态被未知写者清空，cron 全绿无痕）
- **日期**: 2026-12-04 发现（12-01~03 逐日 NAV 行与建行减仓被清）| **RC**: 1 | **状态**: resolved（防线 3bcbc22；写者未定罪→观察轨）
- **签名**: 12-01~03 逐日 NAV 行与建行 3900 股减仓记录 12-04 消失；.bak mtime 12-04 05:23 但内容更早已重置；全仓仅 watch10_nav_eod.py 引用 nav_state、无 snapshot restore 痕迹，写入者未定罪。NAV 数学本身逐名 CSV 核对无误（12-04 NAV 修正 1,120,575）。
- **根因**: 状态文件单份无审计，任何外部进程回滚/覆盖无痕可查（「关键状态必须落文件日志 + 追加式审计」缺口首例）。
- **修复**: ①data/watch10/nav_audit.jsonl 每存必记完整快照（追加式）；②load_state 对账——state 落后于 audit → 以快照自愈 + 🔴 告警；③真实状态已从逐名 CSV 重建。
- **规约**: 单文件状态 + 多潜在写者 = 必须配追加式审计 + load 时对账自愈；「状态回滚」不可接受为静默事件。
- **Pattern-Key**: data.state-external-rollback-unconvicted
- **观察轨**: 写者未定罪；nav_audit 对账防线已上线，若再触发即升级 RC 并追凶。

## ERR-20261206-CronDbRelicMisdiagnosis（0 字节遗物文件被误判为活动 cron 存储——误报纠正，非故障入账）
- **日期**: 2026-12-06 03:xx 定性 → 06:1x 维护纠正 | **RC**: 1 | **状态**: resolved（误报，memory 就地纠正，有害动作未执行）
- **签名**: 12-06 会话在 memory/2026-12-06.md 写「CRITICAL: Cron Storage Failure——cron.db/jobs.db/gateway.db 全 0 字节，重启即丢全部 ~90 jobs」，并规划「自动重注册全部 job」。
- **核实（本维护轮四证）**: ①`openclaw cron list` 实跑 85+ jobs 全在册且 next-run 正常——0 字节文件存不下 85 jobs；②真身 = state/openclaw.sqlite 141MB（当日 06:02 活跃写入；cron_jobs 落库先例见 ERR-20261130）；③0 字节文件均为 8 月遗物（cron.db mtime 08-15、gateway.db mtime 08-01、jobs.db 不存在）；④「重启即失」被反证：11.3→11.10→11.11 三次升级重启后 jobs 完好。
- **根因**: 只看文件大小未看 mtime/替代存储，把遗物当现役（「文件考古：异常 ≠ 结论」家族，同 lrn.log-archaeology-absence-fallacy）；定性 CRITICAL 前未做最小核验。
- **处置**: memory/2026-12-06.md 就地纠正（保留原诊断痕迹）；memory dump 备份（backups/cron_memory_backup_2026-12-06.txt）无害保留；0 字节遗物文件不动（删除需 /approve）。
- **规约**: 判定「存储损坏/数据将失」级 CRITICAL 前三步最小核验：文件 mtime（8 月老文件≠现役）→ 权威读路径实跑（cron list 能否列出全部 jobs）→ 活跃写入证据（主库 mtime/大小）；三者矛盾即降级为遗物误报，禁止触发重注册/迁移类动作。
- **后续（同日 08:3x，跨会话未传递）**: 同一 0 字节遗物混淆在升级快照会话再次生效——86 job 全量重建制造 35 个重复任务，事后逐一 `cron rm` 清理、86/86 零缺失（修正本条 06:1x「有害动作未执行」的时点真值：纠正只防住了当时一手，跨会话未传递）。ERR-20261206-CronStorePathMisdiagnosis 已并为本条第二阶段。
- **Pattern-Key**: ops.stale-relic-misread-as-live-storage（ERR-20261206-CronStorePathMisdiagnosis 并入共享，RC=1）

## ERR-20261206-TestSandboxHitsProduction — 测试沙箱隔离不全，测试数据写进生产账本

**日期**：2026-12-06
**签名**：test.sandbox-incomplete-isolation
**级别**：HIGH（污染生产数据 + 误导审计结论）

### 现象
`scripts/force_stop_e2e_test.py` 的 T5~T8 运行时，"只重定向三 FILE" 之外的四类路径仍指向生产：
- `ae.INTENTS_DIR`（import 时定值的模块常量）→ 测试意向写进 `data/runtime/trade_intents/2026-11-20_intents.json`
- `ae.PLAN_CONFLICTS_DIR` / `ae.REGIME_T1_PATH` → 写入 `data/plan_conflicts/2099-01-01.json`、`data/regime_t1_config.json`
- `pc.WORKSPACE` 决定 `signal_archive` 与 `trade_plan` 路径 → 测试股 600001 被塞进
  `data/signal_archive/2026-11-20_signals.json` 与 `2026-12-04_signals.json`（生产归档污染）
- 另有一层：`tempfile.mkdtemp()` 默认落在 `/var/folders`（与工作区跨设备），沙箱写入在跨设备
  msync 场景下被打回生产路径（macOS 实测），使"看起来隔离了"的沙箱实际未隔离。

### 判定方法
跑完任何"沙箱"测试后执行：`find data -newermt "-5 minutes" -type f`。非空 = 隔离破了。

### 修复（三层防线）
1. **模板**：AGENTS.md「直接调 execute_trade 的测试脚本必须隔离三个 FILE」升级为
   **必须隔离全部 9 个落点**：pc.{STATE_FILE,TRADES_FILE,EQUITY_FILE,WORKSPACE} +
   ae.{INTENTS_DIR,PLAN_CONFLICTS_DIR,REGIME_T1_PATH,WORKSPACE}，且 `mkdtemp(dir=工作区内)`。
2. **门禁**：`scripts/test_isolation_guard.py`（棘轮基线 `data/test_isolation_baseline.json`），
   缺任一重定向或沙箱不在工作区内 → exit 1。
3. **接入**：weekly_full_pipeline 步骤 0s2（失败仅告警）。

### 附带清理
- `data/trade_intents/2026-12-03_intents.json`（测试写入，已清空为 `{}`，原文件留 `.bak-pollution-*`）
- `data/signal_archive/2026-11-20/2026-08-04/2026-12-04_signals.json`（剔除测试股 600001）
- `data/plan_conflicts/2099-01-01.json`（移出）

**教训**：模块级常量（`X_DIR = os.path.join(WORKSPACE, ...)`）在 import 时就定值，
改 `WORKSPACE` 不改常量 = 白改。任何"沙箱"必须按"符号清单"逐项重定向，并为清单本身写门禁。

## ERR-20261206-ShadowTablePKMergesTrades — 影子库 trades 主键吞掉同日同票多笔

- **Pattern-Key**: data.sqlite-shadow-pk-merge | **RC**: 1 | **状态**: resolved（PK 改超集键自动迁移 + 幽灵笔清除，双向对账 49↔49 零分叉）

**日期**：2026-12-06
**签名**：data.sqlite-shadow-pk-merge
**级别**：MED

### 现象
`data/sim_state.db` 的 `verify_all` 报「零分叉」，但 `trades` 只有 47 行，源 `portfolio_sim_trades.json` 有 49 笔。
根因：影子表 `PRIMARY KEY (date, symbol, action)` + `INSERT OR REPLACE` —— 同票同日同向多笔
（斐波分批卖出，如实证 10-10 中信证券 3 笔 SELL @30.5/26.0/23.0）互相覆盖，只剩最后一笔。
另外表中还有 1 行源里不存在的幽灵笔（600000 "A" 200@101，2026-11-15 写入的早期测试数据）。

### 为什么校验没抓到
`verify_all` 是「源 → 影子」方向比较（影子里的每条都能在源里找到），
**不检反向**（源里有的影子可能缺）。丢笔恰恰是反向缺失。

### 修复
- PK 改为 `(date, symbol, action, price, shares)`；`_ensure_trades_pk` 自动迁移旧表（RENAME+重建+INSERT OR IGNORE）。
- 清除 1 行幽灵笔（备份 `backups/sim_state.db.bak-20261206-pre-purge`），现 49↔49 双向零分叉。

### 教训
1. **影子表 PK 必须是源的超集唯一键**，否则 INSERT OR REPLACE 静默丢数据。
2. **对账必须双向**：只做 A⊆B 会掩盖 B 的漏项；追加「源行数 == 影子行数 + 逐键差集」。

## ERR-20261206-CronStorePathMisdiagnosis — [2026-12-08 维护合并 → ERR-20261206-CronDbRelicMisdiagnosis]
**[2026-12-08 维护合并]** 本条与 CronDbRelicMisdiagnosis 为同日同事故两阶段（03:xx 0 字节遗物误判定性 → 06:1x 维护纠正「有害动作未执行」→ 08:3x 升级会话（commit 9392d52 快照）86 job 全量重建制造 35 个重复任务 → 逐一 `cron rm` 清理、86/86 零缺失），统一 Pattern-Key `ops.stale-relic-misread-as-live-storage`，RC 共享 =1（同事故不重复计数）。独有事实已并入主条「后续」节；「存储丢失三步铁律」（WAL/mtime 定真实存储 / 行数交叉验证 / 绝不信文件名字面量与 store_key 字符串）与主条「CRITICAL 前三步最小核验」同义，以主条为准。

## ERR-20261207-TradePlanOverwrite — 12-04 交易计划被覆盖丢失

- **日期**: 2026-12-07 05:0x
- **现象**: 生成 12-07 计划时先用 `write` 把新内容写进了 `analysis/daily/2026-12-04_trade_plan.md`（旧稿），再 `mv` 改成 12-07 文件名 → 12-04 计划原文永久丢失（该文件未被 git 跟踪，无 .bak）。
- **根因**: ①生成新日期产物前没有先确认文件名；②`write` 覆盖前没有检查目标是否已存在且属不可再生类别；③`mv` 前没有 `cp` 备份。
- **正确做法**:
  1. 写 `analysis/daily/<date>_*.md` 前先 `ls` 该日期是否已有文件；
  2. 覆盖型写入前一律 `cp <file> <file>.bak.<date>`；
  3. 改名前先确认原文件已在 git 中或被备份。
- **影响**: 12-04 计划的成文结论丢失；价位与理由仍可从 dual/brief/next_day_sim 重建，但改判叙事只能从 12-07 §1.5 查到。
- **Pattern-Key**: llm.file-overwrite-no-bak-precheck | **RC**: 1 | **状态**: resolved（「正确做法」三条纪律已入条）。相邻家族：backup_guard「重写型写入必 .bak」管脚本产物，本条为交互式 write 误覆盖，RC=1 暂不晋升。

## ERR-20261206-StalePendingMetadata（完成动作后未回写触发源元数据 → 待办标注腐化；retro 2026-12-06 22:31-22:4x，来源 memory/2026-12-06.md 深究节）
- **日期**: 2026-12-06（发现）；2026-12-07（维护晋升）| **RC**: 3 | **状态**: promoted (2026-12-07 → AGENTS.md 配套铁律「完成动作后必须回写触发源/清单的元数据」)
- **签名**: ops.completion-metadata-not-written-back
- **实例（3，同日跨 3 任务面）**: ① zsh 外发草稿头部「待 /approve 后提交」标注过时——原信 zsh-workers 55234 与 issue #189332 评论 6660103120 实际 11-05 已发出；② proactivity-review 告警源已修但监控口径未更新；③ 周一审计待批清单含上述已失效项。
- **根因**: 完成动作（发送/修复/处理）只落在新文档或 memory，不回写触发源（草稿头/监控口径/清单）的旧标注 → 清单腐化、重复劳动、误判「仍有待办」。
- **防治**: AGENTS.md 配套铁律「完成动作后必须回写触发源/清单的元数据」（2026-12-07 晋升，一条最少必要规则）。既有 skill `stale-pending-reconciliation` 为事后清理路径，本规则为事前预防，互补。
- **注**: 12-06 note 称该细则「已加入 SOUL 契约⑤执行细则（memory 层面）」，SOUL.md 本体 grep 0 命中；本轮以 AGENTS.md 为操作规范落点补齐（SOUL ⑤「杜绝敷衍套路」相邻语义已覆盖态度面，不重复落）。

## ERR-20261207-EodSmokePollutedDaily — 盘前冒烟测试产出真实日期产物

- **日期**: 2026-12-07 05:32–05:37
- **现象**: 05:30 为验证收盘总结脚本流程，隔离运行（`python3 -c "import eod_summary_1207; main()"`）时脚本发现当日 close_scan 缺失 → 自动补跑 `close_scan_v2.py`（耗时 3m33s）→ 盘前跑出的「当日」扫描其实是昨收价，回写 `analysis/daily/2026-12-07_close_scan.json`，并产出测试性质的 execution_audit / eod_brief（1422/406 字节）。
- **根因**: ①收盘总结脚本无时段守卫，任何时刻都能补跑 close_scan；②冒烟测试直接调用生产 main()，未重定向 daily 目录；③测试完只清理了自己构造的 smoke 文件，没意识到隔离运行另有残留。
- **正确做法**:
  1. 会写 `analysis/daily/<today>_*` 的脚本必须自带交易时段守卫（`eod_summary_1207.py` 已加，返回 2）；
  2. 冒烟测试必须把 DAILY 路径重定向到 temp 目录，或改由 `--dry-run` 分支只打印不落盘；
  3. 清理测试产物要 `ls analysis/daily/ | grep <today>` 全量核对，不只删自己记得的那几个。
- **影响**: 已全部清理（移入 /tmp 备份）；`intraday_watch_20261207.jsonl` 冒烟行已删；交易计划未受影响。
- **Pattern-Key**: test.sandbox-incomplete-isolation（家族变体第 2 例，共享计数）| **RC**: 2（12-06 portfolio 落点 + 12-07 DAILY 路径/时段守卫，跨 2 任务）| **状态**: resolved（时段守卫已加 cee91a7 + 残留已清）。防复发缺口注记：test_isolation_guard 只覆盖 portfolio_core 直调类，eod/smoke 类「调生产 main()」脚本不在清单——再复发即晋升触发点。

## ERR-20261207-PlanNotWiredToEngine（人工计划与引擎信号两套体系混写）

- **Pattern-Key**: ops.intent-execution-chain-gap（家族主条：12-06 首证 / 12-07 复发定性；与 ERR-20261208-TodayIntentsNeverConsumed、ERR-20261208-IntentsConsumeAtCloseNotOpen、ERR-20261208-Arb030BuyNoIntentChannel 共享计数）| **RC**: 5（12-10 维护 bump：12-09 全天第 5 实证——ARB030_BUY 不在 load_pending_intents 白名单，当日文件 3 笔 PENDING 无人消费；详见 Arb030 条家族注记）| **状态**: promoted (2026-12-08 → AGENTS.md 配套铁律「意向/计划动作按四点链路验收」)

**现象**：12-06、12-07 连续两日「计划里的无条件减仓全部零成交」，被当成执行率空转。

**根因（源码+实测坐实）**：
1. `analysis/portfolio_core.py` 的引擎**没有任何读取 `{date}_trade_plan.md` 动作段的通道**——
   `auto_executor._plan_blocks_signal` 只读「禁买/禁卖」做**拦截**，不读「减 200 / 滞涨才减」做**执行**。
   全仓 grep：唯一读 plan 的地方就是这两个拦截函数。
2. 模拟盘 `portfolio_sim_state.json` 无人工执行方，持仓由策略信号驱动（日频 15:45 落账）。
3. **12-07 真正的零成交原因**：当日引擎扫描出的可执行信号为 0（头部 9 只代码均 `hold`），
   12-03/04/06 的 intents 文件为 `{}` 同理——信号没触发，不是意向没消费。
   12-07 唯一的 600570 买入意向排队时间 15:47，晚于 15:45 的扫描读取点，属正常 T+1 等待。
4. 另一层噪声源：持仓带 `fib_targets` 且价格高于某档位时，引擎卖出会**先被斐波分批止盈截胡**
   （如回测中长电 58.5 > 1.272=58.16 → 卖 100 股记 `斐波止盈 1.272 (50%)`，剩余 400）。
   即「计划里的减 200」即使被翻译成意向，也可能被执行成 100。
   买入侧同理：`apply_buy_streak_dampening` 是**信号层**钝化，意向绕过它（待评估）。
5. 12-07 计划 §251 已在 10:49 自行记下此事（「不是超期未执行，而是计划文本与自动执行引擎两套体系混写」），
   但未升级为门禁，次日仍按「执行率」验收 → 复发。

**教训**：① 验收指标必须与被验收对象的真实能力对齐——引擎不会读计划，就别拿计划动作的成交率当引擎 KPI；
② 「信号未触发」与「意向未消费」必须在报告里分开统计（前者是策略问题，后者是管道问题）；
③ 计划文件的动作段要标注「引擎托管 / 人工清单」，禁止混写「无条件立即执行」。

## ERR-20261207-BoardClobberedBySingleWriter

- **Pattern-Key**: ops.board-multi-writer-clobber | **RC**: 1 | **状态**: resolved（logic_audit_board_render.py 单点全量渲染，--check OK、11 条 SFT 不再互擦）
- 日期: 2026-12-07
- 现象: `analysis/audit/structural_fix_tickets.md` 工单看板在 EA 跑完后只剩 5 条 SFT（EA 段），跑一次 `scripts/logic_audit_guard.py` 后又只剩 6 条 rc_signature。两个生产者各自**整文件覆盖**，每次运行互相擦掉对方一段；共享 JSON 里 11 条一直完整，只有看板在丢。
- 根因: 工单已统一到 `data/failure_cases/structural_fix_tickets.json`（unified_v2），但看板仍是「各自渲染自己那半边」的老设计（EA write_tickets_board 按 pattern_class 过滤、guard render_board 按 rc_signature 过滤）。
- 修复: 新增 `scripts/logic_audit_board_render.py` —— 单次读共享 JSON、分两段（§1 EA / §2 审计）全量渲染，幂等；`logic_audit_guard.render_board` 调用处改为调用该渲染器（失败才回退单源）。EA 侧后跑也会自然收敛（渲染器读的是完整 JSON）。
- 校验: `logic_audit_board_render.py --check` 返回 OK；guard 跑完后看板仍 11 条 SFT。
- 反思: 同一产物多写者 + 各自过滤 = 静默互相擦除。统一 schema 只解决了 JSON，没解决视图。以后任何「共享数据 + 多生产者」的产物，渲染必须单点全量。

## ERR-20261208-TodayIntentsNeverConsumed

- **Pattern-Key**: ops.intent-execution-chain-gap（家族第 2 查，12-08）| **状态**: resolved（83d62f4：include_today 三态 + 合并落盘 + e2e 7 场景全绿）
- 日期: 2026-12-08
- 现象: 12-07 夜 `plan_intents.py` 生成 `2026-12-08_intents.json` 两条 `PLAN_UNCONDITIONAL` 卖出（600584 减 200 / 002335 减 400，force_stop=true），跑到 12-08 收盘仍是 `PENDING`，0 成交。e2e 直接传真实文件也是 `CONSUME 600584 None`。
- 根因（两层）:
  1. `load_pending_intents(today_str)` 按设计跳过 `d >= today_dt`（当日文件归 `run_portfolio_scan` 的内存 `intents_buf` 管）。但 `intents_buf` 只装**当日新触发信号**——计划动作/强制止损若当天信号不再触发，就永远不会进 index → 意向文件躺着 PENDING 无人消费。实测 `load("2026-12-08")→{}`，`load("2026-12-09")→{600584,002335}`，但这些是「执行日=T+1」意向，12-09 再加载已过期于当日开盘窗口。
  2. 修 include_today 后出现第二层：index 在消费时改写状态，但落盘走 `intents_buf` 整体覆盖文件 → 已成交/已取消的意向被预载的旧 PENDING 盖回（当日重跑必现）。flush 段同样会用内存旧 `_PENDING_INDEX` 覆盖同一路径文件。
- 修复（83d62f4）:
  - `load_pending_intents(today_str, include_today=False)` + `_is_human_action_intent()`：只对今日文件纳入 plan_action/force_stop/STOP_LOSS/PLAN_UNCONDITIONAL/TAKE_PROFIT，普通当日后排信号不动。
  - `_PENDING_INDEX` 走 `include_today=True`。
  - 落盘前合并 index 中 `_mutated` 的当日条目回 `intents_buf`；flush 剔除 `path == intents_path` 条目。
- 校验: `test_auto_executor_e2e.py` 7 场景全绿（生产文件 sha256 零变化）；include_today 三态单测（历史/含今日/次日）符合预期；合并+flush 链路单测 merged=2 且 flush 后仍 FILLED_UNVERIFIED；真实意向文件 e2e 两腿成交（500→300 / 1200→800，成本保留）。
- 教训: ① 「按设计跳过」与「有人消费」是两件事——任何 skip 分支都要能回答「谁接手」；② 内存 index 改写 + 另一个 buffer 整文件落盘 = 状态回档温床，消费腿与落盘腿必须共享同一份真值或显式合并；③ 同一路径被两条 flush 路径写（主流程落盘 + 历史回写）必须显式分工。

## ERR-20261208-IntentsConsumeAtCloseNotOpen

- **Pattern-Key**: ops.intent-execution-chain-gap（家族第 3 查，12-08 同一事故链第二层根因，不单独计 RC）| **状态**: resolved（cron b954c808 改 15 点起 4 次 + 窗口守卫；夜跑污染产物已改名隔离）
- 日期: 2026-12-08
- 现象: 修好 `include_today` 后仍不成交——`portfolio-sim-daily` 一天只在 15:45 跑一次扫描，意向「T+1 开盘执行」实际消费时点是 T+1 15:45（收盘后，取当日收盘价），名不副实。
- 尝试与放弃: 加 `--intent-sweep` 盘中模式（09:45-14:55，跳过补录腿、不落 regime），代码写完跑通但**回滚**：盘中跑 `prepare_regime_t1` 会把 `data/regime_t1_config.json` 的 signal_date 提前、污染次日仓位上限口径；补录腿在盘中会把实时价当日线写进缓存，污染当日收盘口径；且 10 分钟一次全池扫描成本高。判定风险 > 收益。
- 采用方案: cron `b954c808` 改为 `0,15,30,45 15 * * 1-5`（15 点起 4 次），脚本内 15:00-16:00 窗口守卫收敛，首次执行落 15:00-15:15 —— 消费仍在收盘后、口径不变，但不再依赖单次 15:45 触发的运气（该 job 若失败一次，意向要多等一天）。
- 校验: `cron get` 复核 expr/delivery.mode=none/enabled=true/next 12-08 15:00；门禁 4 项 RC=0；`test_auto_executor_e2e.py` 7 场景全绿。
- 副作用处理: 夜间 FORCE_RUN 测试生成的 `2026-12-08_portfolio_sim.md` / `_plan_execution.md` 已改名为 `*.tmpnight-polluted` 隔离；`data/regime_t1_config.json` 已 `git checkout` 复原（该文件实际路径 `data/runtime/` 与 `data/` 双写，本次只污染了 `data/`）。
- 教训: ① 「意向有加载」≠「意向被执行」——要一路追到**谁在什么时刻调 consume**，链路终点是调度；② 盘中补扫不是收盘扫描的廉价替身（数据口径 + 派生配置都会被污染），宁可用窗口收敛改调度时刻；③ 夜里用 FORCE_RUN 跑生产入口等于写真账本，必须先 md5 基线 + 事后核对 + 产物改名隔离。

## ERR-20261208-Arb030BuyNoIntentChannel — 030 仲裁买入裁决从未生成意向（家族第 4 实证）

- **Pattern-Key**: ops.intent-execution-chain-gap（家族第 4 查：12-08 20:57 深究，共享计数）| **状态**: resolved（arb_intents.py 接线 b931279/878aab2 + 审计三分法 8050d3b，12 场景自测全过）
- 日期: 2026-12-08（用户转发执行率审计 0/3 → 21:2x 结论）
- 现象: 越秀资本/通富微电/恒力石化 3 笔 030 买入裁决（data/arbitration_2026-12-08.json，mult 0.1/0.1/0.21）**从未生成 PENDING 意向** → 执行器从未收到；execution_audit 还把这三笔计入「纪律未执行」分母，双重失真。
- 根因: ① 030 仲裁买入裁决**没有 intent 创建腿**——plan_intents 只接人工计划（且 allow_buy=False），portfolio_core 15:xx 扫描只用自己的策略信号，与 030 仲裁无关（决策系统有动作、链路缺一腿）；② 审计口径混淆——「无执行通道」与「纪律未执行」混在一个执行率里。
- 修复: ① 新模块 `analysis/arb_intents.py`：mult>0 买入 → T+1 PENDING 意向（type=ARB030_BUY，幂等，卖出侧不接防双写打架），接线 adaptive_dual.py 仲裁落盘后自动跑（:1558）；排队只补通道不跳门（消费端 auto_executor 自带 TTL/禁买/政权缩放/上限执法）。② execution_audit 三分法：未执行买侧拆「无执行通道」/「意向被取消」（剔出分母）与「纪律未执行」（真纪律问题），12 场景自测全过。
- 家族注记: 与 12-06/07/08 前三查同类（决策体系有动作、四点链路缺一腿）；验收终点=成交账本（次日 15:0x consume 腿，12-09 验证点：3 笔 PENDING 应 FILLED 且 execution_audit 显 3/3）。规则已在位（AGENTS.md「意向/计划动作按四点链路验收」），不重复晋升。
- **家族第 5 实证（12-09 全天，12-10 维护入账）**: 仲裁→意向腿已通（本条修复生效，3 笔 PENDING 落盘），但**意向→消费腿又断**——`load_pending_intents(include_today=True)` 的人类动作白名单不含 ARB030_BUY → 当日文件条目进不了 pending_index，15:45 消费腿 0 触达。根因=「同一语义两处定义迟早分叉」的清单变体：leg 1 新增 intent type 时 leg 2 的类型白名单未同步（arb_intents.py 与 auto_executor._is_human_action_intent 两处硬编码）。修复 a7de0c3：白名单纳入 ARB030_BUY + 4 例单测；存量 3 笔回填昨收价。验收终点仍是成交账本：12-10 15:0x 消费 4 笔（3 旧 + 002318）。家族 RC 4→5。

## ERR-20261208-WrapParamNotForwarded — 类包装漏透传新增参数 → 晚间简报降级半口径

- **Pattern-Key**: api.wrapper-param-drift | **RC**: 2（12-10 维护 bump：12-09 18:30 同签名 TypeError 复发——修复在盘且探针通过，机制未定论，最疑似 stale pyc 按 (mtime,size) 误匹配；缓解 e8d11e8：daily_push 全池扫描前预跑探针断言签名，源/缓存漂移即时显性化）| **状态**: resolved（19:12 类包装透传 asof_floor；编译+探针冒烟：12-05 floor 709 条 / 12-08 floor 正确拒旧湖拉 91 条新K线；12-09 复发后加 pre-run probe 守门）
- 日期: 2026-12-08 19:08（用户转发）；复发 2026-12-09 18:30
- 现象: 晚 18:30「每日A股收盘推送」发的是降级半口径简报（15:35 数据）；daily_push 日志 ❌ close_scan_v2 执行失败。
- 根因: `close_scan_v2.py:1391 main()` 探针调 `fetcher.get_daily_hist(..., asof_floor=_floor)`——模块级函数（:210）支持该参数（数据湖末根K线 ≥ spot pre_close 才可信），但 `FinancialDataFetcher.get_daily_hist` 类包装（:301）**没透传新增参数** → TypeError → returncode!=0 → 按设计走降级分支。降级推送链路本身按设计工作；asof_floor 判据也正确拒了停在 12-07 的数据湖 000157.csv——断点只有包装层这一处。
- 教训: **模块级函数加参数 ≠ 类包装同名方法自动可用**。给取数函数新增任何参数时，必须 grep 同名包装全仓同步透传；双层签名（module func / class wrapper）必漂移，与「硬编码清单漂离单一来源」同族（同一语义两处定义迟早分叉）。

## ERR-20261209-BaostockIPBlacklist — baostock 服务端按 IP 封禁（10001011 黑名单用户）

- **Pattern-Key**: baostock.ip-blacklist-server-side | **RC**: 1 | **状态**: mitigated（0228ce5：2h 长退避 + data/runtime/baostock_blacklist.json 状态文件 + cron_health_check 短路；自愈观察中）
- 日期: 2026-12-09 04:39 告警 → 04:5x 定性
- 现象: baostock 登录报 10001011「黑名单用户」；三出口全中（家宽 en0 物理口旁路 0.2s 即回黑名单 / TUN 美国出口 / TUN 新加坡出口），raw TCP 对照确认服务端可达、应答真实——**服务端按 IP 封禁**，非 12-04 定性的「代理出口被拒」同款，也非挂死。
- 定性: 社区实证（掘金 Baostock IP 限流教训 / zxygithub/baostock blacklist.py；Prismfy query used: "baostock 黑名单用户 10001011 登录失败" ×2 均 empty → 转内置 web_search(tavily) 命中）：匿名登录按 IP 限流，高频批量拉数触发；封数小时~24h 自愈，**封禁期继续请求可能延长**。最后成功拉数 data/stock_data/*.csv 停在 12-05 07:19 → 封禁大概率始于 12-05。
- 止血: ① bs_session 命中 10001011 → 2h 长退避（env BAOSTOCK_BLACKLIST_COOLDOWN 可调），退避期内 ensure_login 零网络请求，判据=落盘状态文件 last_seen（不依赖进程内变量，跨 job 感知）；② cron_health_check 退避期内跳过 baostock 探测（显式 baostock_blacklist 字段 + note，不重试不误报挂死）。
- 影响边界: 日K链路 DataRouter 顺序 sina→pytdx→baostock→akshare，前两者正常 → 15:00 扫描/18:30 推送不受影响（12-08 已实证）；受影响的是 fill_missing_stock_csv 等以 baostock 为主的补数任务，恢复前继续降级。恢复自愈：2h 后自然探测成功即自动清除；24h 仍黑名单需换出口 IP。
- 教训: **服务端封禁必须「长退避 + 探测短路」**，高频重试会延长封禁；退避判据用落盘状态文件（跨进程/跨 cron job 生效）。与 err.dist-io-no-timeout 家族（12-03 recv 挂死 / 12-04 EOF 空转）机制不同——那两案防「挂死」，本条防「服务端拒绝」，交叉引用不共享计数。
- **缓解升级（12-10 维护补记）**: 短路从 cron_health_check 探测层推进到 **provider 取数层**（a58e713：`providers/baostock.py::_query_with_session` 入口接 `get_blacklist_status()`，退避期内零网络请求，每票省 ~2s 登录重试，router 自然落兜底）——黑名单持续期连 18:30 收盘扫描每票的重试成本也一并消除。

## ERR-20261210-CronEnvProxyPoisonsDomesticFetch — cron/exec 环境继承代理变量毒化国内站直连

- **Pattern-Key**: cron.exec-env-inherits-proxy-domestic-poison | **RC**: 2（10-23 quant-backtest akshare ProxyError【当时误归因「瞬态代理窗口」】+ 12-09 close_scan >1500s 超时【根因坐实】；跨 backtest/close_scan 两任务、30 天内）| **状态**: resolved（a58e713；验证点=下个交易日 18:30 自然 run）
- 日期: 2026-12-09 21:17 取证定性（12-10 维护入账）
- **签名**: cron 里跑的取数 subprocess 继承 `http_proxy/https_proxy=7890` → akshare 对东财（国内站）的直连被路由进代理 → ProxyError RemoteDisconnected ~200s/票才落新浪兑底；全池 × 200s = close_scan 必超 1500s 预算 →「今日收盘扫描未完成，请人工补跑」，晚间简报降级。
- **根因**: exec/cron 环境固定自带代理变量（本机 DNS/路由全经 Clash 的已知架构），而 close_scan 数据源（东财/新浪/腾讯/baostock）**全是国内站**，直连即可且更快——代理对它们是纯负资产。10-23 首实例（backtest 36/36 回退新浪不复权）被归因为「瞬态上游+代理窗口」，未归因到环境继承的系统性 → 同型复发。
- **修复（a58e713）**: daily_push 起 close_scan_v2 子进程时剔除 `http_proxy/https_proxy/all_proxy` + `no_proxy=*`（TG 推送在父进程不受影响）；同步 a58e713 的 baostock provider 短路消除另一腿每票 ~2s 重试成本。
- **关联**: TOOLS.md「诊断本机服务 curl 必加 --noproxy '*'」= 诊断面同族规则；本条为**取数 subprocess 面**。ERR-20261023-BacktestCaliberDegradedSilentPush 的 akshare ProxyError 根因层由本条补归因（口径标注教训独立成立）。
- **教训**: ①国内站取数 subprocess 显式清代理 env（或 no_proxy 精确列国内域名），不能依赖「代理一般能过」；②首遇「代理被拒」若归因为「瞬态窗口」而不查环境继承，同型第二杀必然准时到——「瞬态」结论必须排除掉**每次都成立的机制**后才可写；③长跑预算按「最坏腿 × 票数」估时，要把代理失败惩罚算进去。

## [2026-12-09 每日维护 · 自查（家族 RC bump 1 + 新入账 2 条）]
① **RC bump**：`ops.intent-execution-chain-gap` RC 3→4（12-08 晚 20:57 第 4 实证：030 仲裁买入裁决从未生成 PENDING 意向、execution_audit 又将其计入纪律未执行分母；同日双修 arb_intents 接线 + 审计三分法；规则已在位不重复晋升）→ 详见 ERR-20261208-Arb030BuyNoIntentChannel。
② **新入账 2 条**（均 RC=1）：ERR-20261208-WrapParamNotForwarded（api.wrapper-param-drift：类包装漏透传 asof_floor → 12-08 晚简报降级半口径，resolved）；ERR-20261209-BaostockIPBlacklist（baostock.ip-blacklist-server-side：服务端 IP 封禁 10001011，2h 退避+探测短路，mitigated 自愈观察中）。
③ RC≥3 存量 12 家族 grep 复核防治规则全部在位（含 12-08 新晋升「意向/计划动作按四点链路验收」与「回测结果可信三铁律」AGENTS.md 落盘 12fba53 复核在位）；RC=2 观察条零新复发维持观察；Pattern-Key 查重：本轮 2 个新 key（api.wrapper-param-drift / baostock.ip-blacklist-server-side）全库无重复，baostock 与 12-03/12-04 两变体机制不同不合并。
④ 全库 pending 残留 0。
⑤ 红线核对：cron list 实跑 86 jobs——除本 job 与「每日盘前深度分析报告」06:00 running 外全部 ok/suppressed(ok)，无新增「Cron: X failed」未核事件；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。

## [2026-12-10 每日维护 · 自查（家族 RC bump 2 + 新入账 1 条）]
① **RC bump 2 处**：`ops.intent-execution-chain-gap` RC 4→5（12-09 全天第 5 实证：仲裁→意向腿已通但 ARB030_BUY 不在 load_pending_intents 白名单，当日 3 笔 PENDING 无人消费，修复 a7de0c3 白名单+单测；同族「同一语义两处定义迟早分叉」清单变体，规则已在位不重复晋升）；`api.wrapper-param-drift` RC 1→2（12-09 18:30 同签名 TypeError 复发，机制未定论最疑似 stale pyc，缓解 e8d11e8 daily_push 预跑签名探针）。BaostockIPBlacklist 缓解升级补记（provider 取数层短路 a58e713）。
② **新入账 1 条**：ERR-20261210-CronEnvProxyPoisonsDomesticFetch（cron.exec-env-inherits-proxy-domestic-poison，RC=2：10-23 backtest akshare ProxyError 误归因瞬态 + 12-09 close_scan >1500s 超时根因坐实=环境继承代理毒化国内站；修复 a58e713 子进程清代理 env）。
③ Pattern-Key 查重：新 key `cron.exec-env-inherits-proxy-domestic-poison` 全库无重复（与 TOOLS.md localhost 诊断规则同族不同面；与 ERR-20261023 口径标注条根因层交叉引用、不合并）；RC=2 观察条（data.sentry-alert-predicate-fragility 已 promoted、ops.stale-relic-misread-as-live-storage、test.sandbox-incomplete-isolation、cron.silent-noop-fake-ok.append-noop、data.state-external-rollback-unconvicted 等）零新复发维持观察。
④ 全库 pending 残留 0（grep Status 字段无 pending/待审）。
⑤ 红线核对：cron list 实跑 86 jobs 零 error 行（仅本 job 与「每日盘前深度分析报告」06:00 running 属预期）；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。
⑥ 12-09 恢复清单核对销账：②DataRouter baostock 腿短路 ✅（a58e713 provider 层）、③close_scan/daily_push 子进程代理隔离 ✅（a58e713 清 env + no_proxy=*）、⑤error-scan 覆盖 close_scan 段 ✅（e8d11e8 artifact gate 纳入 close_scan md 19:30）——memory/2026-12-09.md 同步回写终态。

## [2026-12-11 每日维护 · 自查（零 bump / 零新入账，验证点通过日）]
① **零 RC bump**：三个在观察家族的验证点全部通过——`ops.intent-execution-chain-gap`（RC=5）12-09 排队的 4 笔 ARB030_BUY 于 12-10 15:00–15:45 全部 FILLED 且带 verified 价格/股数（a7de0c3 白名单修复实证生效，家族零新复发）；`api.wrapper-param-drift`（RC=2）12-10 18:30 close_scan 干净跑完（logs/daily_push_cron.log 尾段「已落盘 2026-12-10_close_scan.md + market_health 5.9 + TG True」），e8d11e8 签名探针生效，无第 3 次同签名复发；`cron.exec-env-inherits-proxy-domestic-poison`（RC=2, resolved a58e713）12-10 18:44 扫描按时完成、无 >1500s 超时，代理隔离修复实证生效。
② **零新入账**：blogwatcher-health-check（dbaf7fb3，在列 job 非误报）12-11 04:05 全 feed EOF/404 + 05:05 12/13（仅财新 RSSHub 超时）→ 属 04:05 代理断流窗瞬态 + RSSHub 慢；RSSHub 本机复测 root/caixin 均 200，06:05 复跑 13/13 全 OK 自愈 → 瞬态降级不入 ERRORS（与 ERR-20261027-BlogwatcherFeedUrlTruncated 结构性根因不同面），仅 warn 记录。
③ Pattern-Key 查重：5 组双键（runtime.failure / ops.silent-orchestrator / exec.timeout-orphan-child / data.datasource-failover / ops.intent-execution-chain-gap）逐一核对，全部为已注记共享计数或家族成员条（10-10/12-04 维护注记 + 「家族第 N 查，不单独计 RC」），无未登记重复。
④ 全库 pending 残留 0。
⑤ 红线核对：cron list 实跑 86 jobs——唯一 error 行为 blogwatcher-health-check（在列真 job，②已定性瞬态自愈）；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。

## [2026-12-12 每日维护 · 自查（零 bump / 零新入账，新告警全部瞬态定性）]
① **零 RC bump**：观察家族继续验证点通过——`api.wrapper-param-drift`（RC=2 维持）：12-11 18:30 close_scan 干净跑完（daily_push_cron.log 尾段「已落盘 2026-12-11_close_scan + market_health 6.1 + TG True」）；且当前源码核验 `FinancialDataFetcher.get_daily_hist`（close_scan_v2.py:301）已接受并透传 asof_floor（:304 注释记 12-08 修复），日志中的 TypeError 块系 12-09 旧复发（早于 12-10/12-11 成功块），非新发，修复在位。`cron.exec-env-inherits-proxy-domestic-poison`（RC=2, resolved）12-11 18:44 按时完成无超时，二次验证通过。`ops.intent-execution-chain-gap`（RC=5）12-11 消费腿（15:00-15:45）正常。
② **watch10-intraday-push error 定性瞬态（在列真 job，非家族复发）**：cron list 唯一 error 为 watch10-intraday-push（1d88d51b）12-11 14:50 单轮 `if not quotes: return 1`（fetch_quotes 对 hq.sinajs.cn 三腿全 SSLEOF）。旁证独立：proxy-watchdog 14:51–14:54 断流窗（gstatic/cloudflare 均 EOF、节点 🇺🇸 240ms 存活、「断流在别处 DNS/订阅/上游」、14:53 恢复；15:03–15:05 二次窗）。**egress 实证**：本机 `--noproxy '*'` 与走 7890 对 myip.ipip.net 均 162.158.89.141（美 LA）→ 无真直连，env 排毒救不了该类单轮瞬态；与 blogwatcher 12-11 04:05 同类别（断流窗瞬态）。脚本 fail-safe 设计正确（不用空数据触发推送）。**不入 ERRORS 新条目、不 bump env-poison 家族 RC**；仅 warn。AGENTS.md「本机不存在真正「直连」」条目已补传输层 egress 实证 + 「假路径多样性」警示（防后续误归因/错误修复方向）。
③ **baostock 黑名单缓解观察中**：data/runtime/baostock_blacklist.json last_seen 12-11 17:30（10001011 仍在退避周期内），provider 层短路生效（a58e713），RC=1 mitigated 维持。
④ Pattern-Key 查重：无新增 Pattern-Key；env-poison 家族与「本机不存在真直连」为证据链互补非重复条目。
⑤ 全库 pending 残留 0；data_source_sentry 12-11 哨兵 EXIT_CODE=0、heartbeat 数据源 4/4 OK；12-11 20:00 起至 12-12 无新失败入账。红线：`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。

## [2026-12-13 每日维护 · 自查（RC bump 2 + 补录 12-12 白日事故 2 条）]
① **RC bump 2 处（12-12 白日事故，均晚于 12-12 06:00 维护窗）**：`err.dist-io-no-timeout.eof-busy-loop`（ERR-20261204）RC 2→3（第 3 实证：12-12 06:00 universe-weekly-refresh 的 universe_filter.py 裸 import baostock 未走 bs_session → EOF 空转挂死；修复 10fc0e8 纳入 bs_session import + ensure_login；达阈但防治规则已在位不重复晋升，维持 resolved）；`err.dist-io-no-timeout`（家族主键）RC 4→5（同 job 步骤1 akshare index_stock_cons_csindex 拉 zz1000 间歇挂死 >120s 无超时；修复 SIGALRM fetch_index 60s + 4b8b6df 分段预算+串行；规则已在位不重复晋升；两处验收点均 12-19 06:00 cron 自然 run）。
② **补录 2 条**（12-12 19:0x 用户在场的深究轮，来源 memory/2026-12-12.md）：ERR-20261212-BaostockCrossProcKickLivelock（RC=1，87f994e 跨进程 flock）+ ERR-20261212-LiqSilentRateLimitOverwrite（RC=1，「空值覆盖好值」变体；遗留 TODO 进观察轨）。baostock 封禁 ~63h 后 12-12 07:28 实证解封、湖增量管道恢复，ip-blacklist 条维持 mitigated 观察（黑名单机制保留作常备保险）。
③ **瞬态 warn（不入账）×2**：特高压出海-周复盘报告(6cd3fcb4，在列真 job) 12-12 09:00 新浪行情 SSL UNEXPECTED_EOF → 拒绝生成空模板 exit 1（5.4s）——与 watch10 12-11 14:50 同类 TLS 断流窗瞬态，fail-safe 设计正确（拒绝空模板），下周六自然 run 自愈；model-perf-sentry 12-13 00:30~05:30 ticks amd-direct 97~100%、00-04 socket reset tide 12 次级错误全部被重试吸收、consecutive_low=0 零告警。watch10-intraday-push(1d88d51b) 状态 error 系 12-11 旧残留已定性，非新失败。
④ RC≥3 存量 12 家族 grep 复核防治规则全部在位；Pattern-Key 查重：本轮 2 个新 key 全库无重复（baostock 家族内三 key 机制不同已注记互斥）；RC=2 观察条（api.wrapper-param-drift / cron.exec-env-inherits-proxy-domestic-poison）零新复发维持观察。
⑤ 全库 pending 残留 0。红线核对：cron list 实跑 87 jobs——error 行 3 job（watch10-intraday-push / universe-weekly-refresh / 特高压出海-周复盘报告）全部在列=真 job 非历史误报（定性见①③）；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。
⑥ 观察轨（不立条）：model-perf-sentry 归因口径待改（requestedProvider=nvidia 的失败被按 requestedModel 记到 amd-direct 账上，12-12 22:30 发现，现数据不可直接当 amd-direct 健康度，待评估另开改动）；liq stale 判据 TODO（None 但 as_of==end 需重拉）；universe-weekly-refresh 12-19 验收；data/baostock_batch.lock 根目录遗留锁文件（代码实际用 data/runtime/，无害待清理）。
⑦ **本周总结（12-07~12-13）**：新晋升 1 条（ops.intent-execution-chain-gap RC=3→5，AGENTS.md「意向/计划动作按四点链路验收」）；达阈但规则已在位的 bump 3 处（eof-busy-loop 2→3、err.dist-io-no-timeout 4→5、api.wrapper-param-drift 1→2）；新入账 9 条（RC=1 为主）、瞬态不入账 4 起、pending 恒 0。

## ERR-20261212-BaostockCrossProcKickLivelock（baostock 跨进程互踢 livelock——进程内锁防不了跨进程）
- **日期**: 2026-12-12 18:47~19:0x | **RC**: 1（首证）| **状态**: resolved（87f994e fcntl.flock）
- **签名**: 并行两个 baostock 脚本（18:47 csv 补拉 + 18:52 refresh-liq）→ csv 写入 80/min 崩到 2/min、failed 涨到 203（全「用户未登录」）、30s 零写入停滞。
- **根因**: baostock 单账号/出口仅保一个活跃会话，后 login 者踢掉先 login 者；`bs_session._bs_lock` 是 threading.RLock（进程内），两个进程无约束 → A 踢 B → B force_relogin 又踢 A（livelock）。
- **修复**: `bs_session.baostock_batch_lock()`（fcntl.flock 非阻塞，data/runtime/baostock_batch.lock），fill_universe_csv 主循环与 fetch_liquidity 整段包裹，抢不到=BlockingIOError 快速失败；multiprocessing 双进程冒烟验证并发第二个进程正确快速失败。
- **规约**: 手动并行跑两个 baostock 脚本 = 自造事故；进程内锁（RLock）不防跨进程竞争，跨进程互斥用 flock；周更链 cron 本身串行是安全的。
- **Pattern-Key**: baostock.cross-process-session-kick-livelock（与 baostock.session-death.fake-login-flag.retry-spin / err.dist-io-no-timeout.eof-busy-loop 同属 baostock 会话层家族但机制不同，不合并计数）

## ERR-20261212-LiqSilentRateLimitOverwrite（静默限流空返回覆盖有效均值——「空值覆盖好值」变体）
- **日期**: 2026-12-12 19:43 | **RC**: 1（首证）| **状态**: resolved（修复 a+ 一次性重拉 rebuild_liq_20261212.py 恢复 1805/1805；遗留 TODO 进观察轨）
- **签名**: refresh-liq 遇 baostock 静默限流（~200 次后空返回、Broken pipe），`amounts[sym] = {..., None}` 把 1186 只原本有效的 20 日均量覆盖成 None，且 as_of 已标 12-11 → stale 判据永不再重拉，L1 下次错杀 1186 只 no_liq_data。
- **根因**: 空返回当数据写（「禁止缓存空值」铁律的覆盖变体——不是缓存空值，而是用空值覆盖好值）+ as_of 新鲜度标记与值质量脱钩（时间戳新 ≠ 值有效）。
- **修复**: ① fetch_liquidity 空返回/异常不覆盖既有有效值（n_kept 计数）；② 空返回重试前先 force_relogin（盲重试原样空没意义）；③ 存量 1186 只一次性重拉。
- **遗留 TODO（观察轨）**: stale 判据需再加「avg_amount_20d 为 None 但 as_of==end」的重拉条件，防同类损伤固化。
- **Pattern-Key**: data.empty-return-overwrites-valid-cache（根因层与 LEARNINGS data.source-rate-limit-intermittent 交叉引用——限流是上游因，损伤在本地覆盖逻辑，不合并计数）

## ERR-20261213-NvidiaV41Flash410Gone（端点 410 Gone 退役后仍留在链/误 pin job——死端点持续供噪声）
- **日期**: 2026-12-13 首证（16:30 tick 首现 410 读数，同日另一 tick 一度误读为无 410；12-14 05:58 法证定谳）| **RC**: 1（首证）| **状态**: resolved（12-13 20:16 移出 fallbacks 链 + 12-14 05:46 re-pin 18 个误 pin job，备份 cron-store-20261214-054642.sqlite）
- **签名**: `nvidia/deepseek-ai/deepseek-v4.1-flash` 两天失败 status/code 全 410 Gone（例外 4×408），UTC 00:00→08:31 每小时都有，累计 1389+ 次被管线标成 reason=timeout——410=端点永久下线，非繁忙/超时，timeout 标注是误导。
- **根因**: 端点退役后未同步清理两处引用：① fallbacks 链（12-13 20:16 才清）；② 18 个 cron job 的 payload.model 仍 pin 该死端点（12-14 05:50 深究 isPrimary:true 铁证坐实）——每次 run 先吃一次 410/timeout 再被链首兜住，lastStatus ok 但纯浪费一次超时预算。18/18 已 re-pin 到 amd-radeon/GLM-5.3-Flash。
- **教训**: ① 410 Gone ≠ 瞬态失败，「永久移除」是唯一正确处置（保留=每天白烧 timeout 预算）；② provider 退役必须同步审计 cron payload.model 的 pin——链清了 ≠ job 里的 pin 清了（同一语义两处定义迟早分叉，ops.intent-execution-chain-gap 同族教训）。
- **Pattern-Key**: model.endpoint-retired-410-keeps-failing（与 ERR-20261112-GatewayThinkingFieldFamilyContract 同属「上游合同变更→配置未跟上」族但机制不同，不合并计数）

## ERR-20261213-GlmConfigSurgeryOutputStorm（config 手术自伤：备份窗内 output-rejected 风暴被误读为模型劣化）
- **日期**: 2026-12-13 05:27~10:11 首证 | **RC**: 1（首证）| **状态**: resolved（10:55 config 定型后 12-14 GLM-5.3-Flash 恢复 100% 41/0；保留该模型不下线）
- **签名**: GLM-5.3-Flash 12-13 当日成功率 17%（output-rejected 183 条集中 05:27–10:11），model_stats 跨天混合口径把它记成整日劣化，一度触发「下线该模型」讨论。
- **根因**: 风暴与当晨 config 备份窗（06:18→10:55 密集手术：移 idnormalizer/nvidia2-mirror/chain-reorder）时间完全重合——手术中途的半成品 config 导致模型输出格式被拒，属**配置自伤**非模型劣化；跨天混合统计掩盖「上午坏、下午好」的日内结构。
- **教训**: ① 定性模型健康必须看**逐日（必要时逐时段）候选级成功率**，model_stats 跨天混合会骗人（与 ERR-20261204-SentrySoftcheckFalseRealert 判据洞同族：统计口径先行、逐分支验证）；② 「下线救场主力」类决策前先核对同期 config/部署变更时间线——变更窗内的失败优先归因变更（与 12-04 Clash 热重载副作用条「先查重载副作用再定性」同法）。
- **Pattern-Key**: model.config-surgery-output-storm（与 model.free-quick-garbled-longtask 输出质量坑机制不同，不合并计数）

## ERR-20261215-AnalyticsShadowTablesNoWriter — analytics.db 4 张派生表一次性迁移后无人写（「影子库」同域第 2 例）
- **日期**: 12-15 发现（15:30 收盘推送读到 11-04~11-06 六周前旧库存）| **RC**: 1（首证）| **状态**: resolved（同日 16:40-18:45 四连修：da436c2 / e86abea / bc607d1 / 8d22e09 / ee1c7d5，各表带契约门禁进周流水线 0t3/0t4/0t5）
- **签名**: analytics.db（11-08 上线）的 failure_cases 停 11 条 vs ledger 226 条；daily_failure_summary / execution_audit / trade_intents 同样停在 11-08 一次性迁移后无人写；sentry_state 漏同步（同日补上）。
- **根因**: 11-08 统一存储层落地时只做了一次性全量迁移，**没接任何持续写入方**；唯一消费方（15:30 收盘 analytics-api 推送）一直读 11 月旧库存，推送内容静默失真 5 周。
- **教训**: 与 ERR-20261206-ShadowTablePKMergesTrades 同域（影子存储），与「派生缓存铁律」同机制——**新落一张派生表必须同时回答「谁持续刷新？怎么判过期？」**，缺一 = 定时炸弹；且影子读路径（推送/API）上线前必须先验证数据新鲜度。
- **修复要点**: sqlite_analytics.sync_* 增量同步（INSERT OR IGNORE 幂等；NULL≠NULL 去 key 归一空串）+ error_attribution/启动路径挂同步 + 3 个契约测试门禁；execution_audit kind 硬编码 sell→按源落库 + 按 date 先删旧再重灌（幂等成立）；trade_intents 加孤儿对账（磁盘 json 为权威）。生产库 11→226 行，复跑 +0。
- **Pattern-Key**: data.analytics-shadow-tables-no-writer（与 data.sqlite-shadow-pk-merge 同域不同面：PK 吞笔 vs 无人写，不共享计数）

## ERR-20261216-HeartbeatTimeoutQuietPeriod（heartbeat-main 连败 16 次全 timeout——夜间静默期与降级链缺数据双因）
- **日期**: 12-15 15:28 起（30/60 条 runs 中 error 30 次全 "job execution timed out (model-call-started/tool-execution-started)"；14:54 前 ok）| **RC**: 1（首证，active-observation）| **状态**: resolved（2026-12-17 06:00 维护窗判据回写：白天恢复 → 按自设判据降级注记，不 bump）
- **签名**: 30 分钟粒度 job 每 run 吃满 600s 预算超时（12-16 00:40→05:20 夜间全灭）；白天 14:54 有成功穿插。cron 管线标 error(16x) 为计数上限假象，实际连败更多。
- **双因假说（证据各半，未定谳）**: ① 23:00 后无人值守 + heartbeat 任务面被扩宽（自 12-14 维护以来多轮加塞检查），单 run 工作量逼近 600s 预算；② 夜间降级链端点（amd-radeon/GLM-5.3-Flash 等）零流量窗响应慢/排队，model-call-started 阶段即超时。
- **教训**: ① cron 超时预算必须按「任务面最坏腿」估，加塞检查项前先看总预算余量（配套铁律已有，本条为其 agentTurn 面 agent-run 级实证）；② error(16x) 是环形上限计数，判「连败多深」必须拉 runs 列表看真实跨度，别拿 16 当事实。
- **观察判据（防误 bump）**: 12-17 06:00 维护窗核对——若 12-16 白天（09:00-18:00）仍全 timeout 且夜间持续 → bump RC→2 并提议预算/任务面缩容（需 /approve）；若白天恢复 ok → 降级为「夜间静默期正常现象」注记，不 bump。
- **判据结果（2026-12-17 06:0x 回写）**: cron runs 实拉 60 条——12-16 白天 07:30 起全部 tick ok（46 ok / 14 err；error 全部集中于 12-15 16:20 → 12-16 06:20 夜间窗 12 连 + 12-16 22:18 单次，22:29 即恢复），符合「白天恢复」分支。双因假说采信 ②（夜间零流量窗端点慢/排队）为主因、①（任务面逼近 600s）为辅（日间 tick 60~113s 正常耗时佐证任务面未超载）。定性 = 夜间静默期正常现象，零预算/任务面变更。
- **Pattern-Key**: ops.cron-agentturn-timeout-quiet-period（与 llm.final-response-failure / model.free-quick-garbled-longtask 机制不同，不合并）

## [2026-12-14 每日维护 · 自查（RC bump 1 + 新入账 2 条 + 1 处冲突回写）]
① **RC bump**：`data.sentry-alert-predicate-fragility` RC 3→4（第 4 实证：12-13 16:30 model-perf-sentry 首个交易日 tick 一次踩中 4 个既有判据洞——c 零样本 100%→9.4% 误显示、b `first_alerted` 未初始化 NameError、d 空 history `.get('history',[]) or []` 屏蔽当天真失败、a 空窗口 0/0=100% 误健康；修复 e56c793 同会话 + 12-14 凌晨加固批 70db36d/eb71f54/eb71f54 别名修复；「判据类改动必须配套形态对抗回归」规则已在位不重复晋升）→ 详见 ERR-20261204-SentrySoftcheckFalseRealert 维护行。
② **新入账 2 条**（12-13 深究轮，来源 memory/2026-12-13.md + 2026-12-14.md）：ERR-20261213-NvidiaV41Flash410Gone（RC=1，resolved）+ ERR-20261213-GlmConfigSurgeryOutputStorm（RC=1，resolved）——均单事件闭环，未达阈。
③ **回写（ERR-20261206-StalePendingMetadata 规则执行）**：12-13 note「与上一 tick 结论的冲突（需人工复核）」已就地补终态——05:58 法证坐实失败 status/code 全 410（管线 reason=timeout 标注误导），nvidia v4.1-flash 死亡定性成立，复核人=本维护轮。
④ RC≥3 存量 12 家族 grep 复核防治规则全部在位；Pattern-Key 查重：本轮 2 个新 key 全库无重复（model.free-quick-garbled-longtask 为输出质量坑，与本轮 GLM 风暴机制不同不合并）；观察条零新复发：`api.wrapper-param-drift`（RC=2）daily_push_cron.log 的 TypeError 块系 12-09 旧复发（文件 mtime 12-11 18:48 无新行，12-10/11 成功块在后）、`ops.intent-execution-chain-gap`（RC=5）12-12（周五）消费腿正常、`cron.exec-env-inherits-proxy-domestic-poison`（RC=2）无新超时。
⑤ 全库 pending 残留 0（Triage Outcome 3/3 已闭环）。红线核对：cron list 实跑——error 行 3 job（watch10-intraday-push 1d88d51b / universe-weekly-refresh 10244d4d error(4x) / 特高压出海-周复盘报告 6cd3fcb4）全部在列=真 job 非历史误报，均为已定性瞬态或挂 12-19 验收观察、无新签名；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。

## [2026-12-16 每日维护 · 自查（新入账 2 条 + 1 处验收回写 + E2 验证轮）]
① **新入账 2 条**（均 RC=1）：ERR-20261215-AnalyticsShadowTablesNoWriter（12-15 用户在场深究轮已修四连 commit，本维护轮补归档；「影子库」同域第 2 例，与 PK 吞笔不同面不合并）+ ERR-20261216-HeartbeatTimeoutQuietPeriod（首证 active-observation，双因假说挂 12-17 白天恢复性判据，防误 bump 已写明）。
② **验收回写 1 处**：`data.sentry-alert-predicate-fragility` RC=4 的 12-14 阈值改动验收点通过——12-15 全天 17 tick 零误报（详见该条 Maintenance 行）。
③ **E1b 验证轮（E2 摘要挂观察非候选实证）**：12-14 auto-executor e2e 实测隔离完备（WORKSPACE 沙箱重定向 + 生产 4 文件 sha256 前后零变化值级防线，test_isolation_guard 现扫 185 脚本 exit 0）→ 不构成 test.sandbox-incomplete-isolation 的 RC bump 实证；门禁清单缺口（「调生产 main() 的 eod/smoke 类」不在扫描范围）维持既有注记。12-15 analytics 派生表四连修已另立新条（data.analytics-shadow-tables-no-writer RC=1），判定为「影子存储」域新首证而非既有 key 复发（重灌幂等性经源码核对成立：按 date 先删后灌 + UNIQUE 约束）。
④ **RC=2 观察条零新复发**：`api.wrapper-param-drift`（daily_push_cron.log mtime 12-11 18:48 无新 TypeError 行）、`cron.exec-env-inherits-proxy-domestic-poison`（12-15 无 >1500s 取数超时）、`test.sandbox-incomplete-isolation`（③ 已证）。RC≥3 存量 13 家族防治规则 grep 复核全部在位，零 bump。
⑤ **红线核对**：cron list 实跑 87 jobs——error 行 3 job（heartbeat-main 7db65e07 连败→本日新条观察中 / universe-weekly-refresh 10244d4d 挂 12-19 验收（12-12 后无新 run，周六 job） / 特高压出海-周复盘报告 6cd3fcb4 最后 run 12-05 SSL EOF 瞬态）全部在列=真 job 非历史误报；`openclaw_session_sweep` 仍不存在 → 历史误报维持仅 warn，未新增条目。
⑥ **全库 pending 残留 0**（grep Status/待审字段无未闭环项；本轮新入账 2 条均带显式状态）。
⑥ 观察轨（不立条）：universe-build-daily 05:10 running 属预期（06:00 窗重叠）；主链 #2/#5 重复 amd-radeon/DeepSeek-V4.1-Flash（12-13 成功率仅 5%、35×429，建议 #5 换 DeepSeek-V4-Flash 待 /approve）；告警阈值 env 化（ALERT_MIN_SAMPLE=10 / ALERT_CONSEC=2）已改待验收；liq stale 判据 TODO 未动；baostock 黑名单 last_seen 12-11 17:30 未新增、短路在位；12-14 05:58 建议四项（eof 空转外层兜底 / GLM output-rejected 计数器 / 多任务引擎超时 / 中联重科 token 转数字）挂待 /approve。
⑦ **本周总结（12-08~12-14）**：新晋升 1 条（ops.intent-execution-chain-gap 12-08 → AGENTS.md「意向/计划动作按四点链路验收」）；RC bump 5 处（intent-gap 3→5、eof-busy-loop 2→3、dist-io-no-timeout 4→5、wrapper-param-drift 1→2、sentry-predicate 3→4——后四者规则均在位不重复晋升）；新入账 11 条（RC=1 为主）、瞬态不入账 6 起、pending 恒 0。本周唯一新增防治规则 = 12-08「四点链路验收」，其余均为既有规则在位验证。

## [2026-12-17 每日维护 · 自查（验证点回写 1 + 零晋升 / 零 bump / 零新入账）]
① **验证点回写 1 处**：ERR-20261216-HeartbeatTimeoutQuietPeriod 12-17 06:00 判据核销——cron runs 实拉 60 条：12-16 白天 07:30 起全 ok（46 ok / 14 err，error 全部集中 12-15 16:20→12-16 06:20 夜间窗 + 12-16 22:18 单次即时恢复），按条目自设判据走「白天恢复」分支 → 降级「夜间静默期正常现象」注记，状态改 resolved，RC 维持 1 不 bump（判据行已回写实拉数据）。
② **零新晋升**：RC≥3 且 30 天内跨 ≥2 任务的候选逐一复核——intent-execution-chain-gap(RC=5) / dist-io-no-timeout(RC=5) / llm.final-response-failure(RC=5) / sentry-predicate(RC=4) / timeout-orphan-child(RC=5) / silent-orchestrator(RC=3) / silent-noop-fake-ok / none-valued-key / final-response / 立项盘点 / stale-pending / inference-gate / completion-metadata 全部 promoted 终态，近 7 天（12-10~12-16）零新复发，防治规则 AGENTS.md 锚点 grep 11/11 在位。
③ **Pattern-Key 查重**：全库 Key 清单 uniq 复核，除 5 组已注记共享计数（runtime.failure / ops.silent-orchestrator / exec.timeout-orphan-child / data.datasource-failover / ops.intent-execution-chain-gap）外无未登记重复，无需合并、无需 bump。
④ **pending 检查**：grep Status/待审字段全库 pending 残留 0。
⑤ **红线核对**：cron list 实跑 87 jobs——error 行 2 job（universe-weekly-refresh 10244d4d error(4x) 挂 12-19 验收（周六 job，12-12 后无新 run 属正常） / 特高压出海-周复盘报告 6cd3fcb4 12-05 SSL EOF 瞬态）全部在列 = 真 job 非历史误报；heartbeat-main 7db65e07 已恢复 ok（①销案）。`openclaw_session_sweep` 仍不存在于 87 job 列表 → 历史误报维持仅 warn，未新增条目、未转发。
⑥ **零新入账**：12-16 22:18 heartbeat 单次 timeout（22:29 即恢复）并入 ① 已销案条目观察数据，不独立立条；model-perf-sentry 12-17 00:30~05:30 零样本 tick 全 ok；无其他未核失败事件。
⑦ **周总结滚动（12-11~12-17）**：本周零新晋升（唯一晋升为上周 12-08 四点链路验收）；RC bump 0；新入账 2 条（12-15 影子表 + 12-16 heartbeat 观察条）+ 1 处判据回写销案；pending 恒 0。全库 RC≥3 家族 13 个防治规则维持 promoted 在位。

## ERR-20261217-ExecutionAuditIntentCaliberMismatch（execution_audit 按文件名读意向 → signal_date 口径错位误判）
- **日期**: 2026-12-17 23:05（用户在场指出，commit 8aa51fe 修复）
- **模式**: ops.audit-caliber-mismatch（审计验收读数与产出方写入口径不同键 → 假阴性误判「未执行」）
- **经过**: 用户指出 execution_audit 读意向按文件名（{date}_intents.json）口径错位。根因：arb_intents 把 D 日裁决写入 {D+1}_intents.json（signal_date=D），旧 _load_intent_status 只读 {date}_intents.json → 12-16 审计把 300124/000708 误标「未执行-无执行通道」（实为意向在 12-17 文件、signal_date=12-16，且已成交）。
- **修复**: 8aa51fe 新增 _iter_intents_files() 跨全部 *_intents.json 扫描 + _intent_signal_date()（signal_date 优先、created_at 回退），_load_intent_status / seen_today 全改按 signal_date 匹配；selftest 18/18 过；重算 12-16 两笔改判（300124 纪律未执行、000708 已执行）。
- **防治**: 审计读数键必须与产出方写入键同源（意向以 signal_date 为准，文件名只是载体）；验收 KPI 延伸 AGENTS.md「意向/计划动作按四点链路验收」的成交账本终点，本条为其审计腿的口径补丁，不重复晋升。
- **Pattern-Key**: ops.audit-caliber-mismatch | **RC**: 1（首证）| **状态**: resolved（同日修复+selftest）

## ERR-20261217-GitSubprocessNoTimeoutHang（非 tty 环境 git 子进程无超时挂死 29min）
- **日期**: 2026-12-17（skill_effectiveness_tracker 漏用检测深究轮，来源 memory/2026-12-17.md）
- **模式**: exec.subprocess-no-timeout-hang（subprocess.run 未传 timeout=无限等待；非 tty 下 git log --follow 挂 29min）
- **经过**: 漏用检测启发式① git 子进程（subprocess.run git log --follow）实测挂死 29min（非 tty 环境，git 等待凭据/锁类交互无出口）；启发式② mtime 又被 skill-card 批量刷新污染（45 处误报）。三个启发式全失败后该路线弃用，改为只追踪「有判定标记的产物」。
- **防治**: subprocess.run 一律显式 timeout=（尤其 git/网络旁路类外部命令，非 tty 环境必挂风险）；本条为 TOOLS.md「网络调用超时铁律」与 exec.timeout-orphan-child.cron-longrunning（均 promoted）适用面延展注记——超时铁律不只网络 IO，任何外部子进程同判，规则已在位不重复晋升。
- **Pattern-Key**: exec.subprocess-no-timeout-hang（exec.timeout-orphan-child 家族变体面，机制不同不共享计数）| **RC**: 1（首证）| **状态**: resolved（路线弃用+探测法沉淀进 skill）

## [2026-12-18 每日维护 · 自查（RC bump 1 + 新入账 2 条 + 红线核对 3 error 全在列）]
① **RC bump 1 处**：git.targeted-commit-swept-prestaged RC 1→2（第 2 实证 12-18 00:30：model-perf sentry 提交 fe7f811 误卷 28 个无关文件，自查 reset --soft 后重提 6150c28 仅 3 文件；机制变体=symlink 别名双路径+`git add -f` 混入面，同主题「提交集超出意图」合并计数，源条 ERR-20261105-CommitSweptStagedIndex 已回写。RC=2 观察轨，再犯达 promote 阈值，候选规则=定向提交 `git commit -- <paths>` 路径限定）。
② **新入账 2 条**（均 RC=1、同日闭环）：ERR-20261217-ExecutionAuditIntentCaliberMismatch（审计按文件名读意向口径错位，8aa51fe 修复）+ ERR-20261217-GitSubprocessNoTimeoutHang（非 tty git 子进程挂 29min，超时铁律适用面注记）。
③ **零新晋升**：RC≥3 且 30 天内跨 ≥2 任务候选逐一复核——13 个家族全部 promoted 终态，近 24h（12-17 全天 + 12-18 note）零同签名新复发；sentry-predicate 12-17 验收通过（17 tick 零误报）维持终态。
④ **Pattern-Key 查重**：本轮 2 个新 key（ops.audit-caliber-mismatch / exec.subprocess-no-timeout-hang）全库无重复；既有 5 组共享计数注记不变。
⑤ **pending 检查**：grep Status/待审字段全库 pending 残留 0。
⑥ **红线核对**：cron list 实跑——error 行 2 job（universe-weekly-refresh 10244d4d error(4x) / 特高压出海-周复盘报告 6cd3fcb4）全部在列 = 真 job 非历史误报，均挂 12-19（周六）自然 run 验收，无新签名不入账；watch10-intraday-push 已恢复 ok；`openclaw_session_sweep` 仍不存在于 job 列表 → 历史误报维持仅 warn，未新增条目、未转发。
⑦ **本周总结滚动（12-12~12-18）**：零新晋升（最近一次晋升 12-08 四点链路验收）；RC bump 2 处（12-17 dist-io-no-timeout 4→5 / 12-18 targeted-commit-swept-prestaged 1→2）；新入账 2 条（本条目②）；pending 恒 0。

## ERR-20261218-BaostockLogoutClosesFdWithoutSyncingLoginFlag（外部裸 logout 关 fd 但登录标记不同步 → 后续查询全 Bad file descriptor）
- **日期**: 2026-12-18（12-12 universe-weekly-refresh SIGTERM 事故第三层根因，commit 591cb4f 修复）
- **模式**: baostock.session-flag-desync（会话存活标记与底层资源真实状态不同步）
- **签名**: `analysis/universe_filter.py --refresh-liq` 在 `🔄 会话重登 @ 300` 之后刷屏 `[Errno 9] Bad file descriptor` + `接收数据异常`；旧代码实测 817 次（liq_verify_a.log），进度仍推进（100→700/1741）但每票查询都失败。
- **根因（源码坐实）**: `baostock/login/loginout.py::logout()` 内部会 `context.default_socket.close()`（**关 fd**），但 `bs_session._bs_logged_in` 标记**不随之同步** → 下轮 `ensure_login()` 看到标记=True → **误判「已登录」→ 不重建连接** → 后续查询全部用已关 fd。我先前加的 `_bs_logged_out` 幂等标记**只保护「重复登出」**，保护不了「外部裸 logout」（裸调不经过 bs_session，标记不同步）——这正是 `universe_filter.py` 周期重登裸调 `bs.logout()` 触发的路径。
- **修复（3 处）**: ① `universe_filter.py` 周期重登裸 `bs.logout()` → `_bs_session.force_relogin()`，finally 裸 `bs.logout()` 整体移除（会话生命周期交 bs_session 管）；② 空返回限流重试路径 `_bs_login_with_retry()` → `force_relogin()`（同款标记不同步风险）；③ `bs_session.py` 新增 `_session_socket_alive()` 活性探针（`default_socket.fileno()` + `os.fstat(fd)` 真实 fd 有效性检查）接入 `ensure_login()`——标记有效但底层 socket 已死 → **强制重建连接**（通用防线，不再依赖调用方自律）；`logout()`/`force_relogin()` 前置活性检查，fd 已死则**跳过 logout 报文**（避免对已关 fd 再走网络 I/O），只清标记。
- **实证**: 新代码 liq 重跑 Bad fd = **0**（旧代码同期已 800+ 次），1879 条目 / 1850 只有效均值 / **0 错误条目**，socket `ESTABLISHED 192.168.1.78->114.94.20.42:10030`；已跨过「重登 @ 300」「重登 @ 600」两个节点无报错。契约测试 3 项全绿：无 socket→False / fd 已关→False / fd 有效→True；连续两次 logout 不抛异常。
- **防治（通用规则）**: **任何「我方维护的会话存活标记」必须以底层资源真实状态为准，不能只信自己设的 bool**。第三方库若在 logout 内部关资源（如 baostock 的 `default_socket.close()`），则在登录路径加**活性探针**（fd 有效性 / socket 可用性），标记有效但探针失败 → 强制重建会话。凡「裸调第三方会话 API」的地方，一律改走统一 session 管理模块。
- **Pattern-Key**: baostock.session-flag-desync（与 baostock.cross-process-session-kick-livelock / baostock.session-death.fake-login-flag.retry-spin 同属 baostock 会话层家族但机制不同——本条是**标记与资源不同步**，那两条是**并发互踢**，不合并计数）| **RC**: 1（首证）| **状态**: resolved（591cb4f 修复 + 契约测试 + 实跑验证）

## ERR-20261218-LockBeforeLoginOrdering（抢不到锁的进程先踢掉干活进程的会话——锁与登录顺序反了）
- **日期**: 2026-12-18（12-12 事故第二层根因，commit 591cb4f 修复）
- **模式**: concurrency.lock-order-vs-session-acquire（资源互斥检查晚于副作用获取）
- **签名**: 手动并行跑两个 baostock 脚本时，**抢不到锁的那一方反而把正在干活的另一方踢下线**（失败者自己制造冲突）。
- **根因**: 原 `refresh_stock_data.py` = `ensure_login()` → 抢锁；`universe_filter.fetch_all_market_basic` = `_bs_login_with_retry()` → 抢锁；`fetch_liquidity` = `_bs_login_with_retry()` → 抢锁。baostock 单账号，后登录者踢先登录者 → **登录动作本身就是破坏性副作用**，必须在互斥判定之后。
- **修复**: 顺序统一为 **flock 排他 → 登录 → 拉数**；抢不到锁直接退出，**绝不碰会话**。`refresh_stock_data.py` 新增跨进程锁，抢不到锁 → 打印 `❌ baostock 会话被其他进程占用，未刷新基准池` 并 **return 2**。
- **实证**: 双验收点 A——测试进程占锁 → `scripts/refresh_stock_data.py` 子进程 exit 2，关键断言 `login success! in output == False` / `登录成功 in output == False` → **抢不到锁绝不登录、绝不踢会话**（12-12 根因闭环）。
- **防治（通用规则）**: **获取任何「后登录者会踢先登录者」的单例资源时，副作用获取必须在互斥判定之后**。通式：**先拿锁 → 再登录 → 再干活**；锁失败=零副作用退出。反模式：先登录（可能有副作用）→ 再检查锁。
- **Pattern-Key**: concurrency.lock-order-vs-session-acquire | **RC**: 1（首证）| **状态**: resolved（591cb4f 修复 + 双验收点 A 实证）

## ERR-20261218-RatchetGuardFirstRunWritesBaselineSecondRunFalseGreen（棘轮守卫首跑自动写基线 → 二跑假绿）
- **日期**: 2026-12-18（silent_except_guard 审查中踩到）
- **模式**: guard.ratchet-baseline-self-poison（棘轮式守卫的基线自污染）
- **签名**: `scripts/silent_except_guard.py` 首跑报「新增 5 处」exit 1，**第二跑即 exit 0 假绿**；`git diff` 看不到任何基线变化。
- **根因**: 守卫是**棘轮模式**——首跑自动把新债写进基线 `data/silent_except_baseline.json`；该文件被 `.gitignore:111` 忽略，**未被 git 跟踪** → git diff 天然看不到变化 → 误以为「首跑后代码已被修」，实际基线已被守卫自己改写。
- **定性方法（可复用）**: ① 用守卫自身的 `handler_verdict` 判定每个命中点是否真静默（**坑：返回 `None` 表示非静默**，按「tuple 解包」写会抛 TypeError 后误判成「守卫宽」）；② 与 HEAD 版本**逐文件对比**定位真新增 vs 存量漂移（守卫基线 key = `文件路径#说明`，改文件后行号漂移会导致误判）。
- **本轮结论**: 真新增仅 **2 处**——`analysis/universe_weekly_refresh.py:83`（临时文件清理 `except: pass`）、`scripts/refresh_stock_data.py:189`（锁释放 `except: pass`）；另 3 处（`analysis/bs_session.py` 7、`scripts/sync_local_data_lake.py` 1、`scripts/model_perf_sentry.py` 1）为**存量不变**（行号漂移误判）。两处均已改为可见告警 → HIGH 从 **165 → 163**，守卫 exit 0。
- **防治（通用规则）**: **棘轮守卫的首跑 exit 1 不等于「基线已更新」——基线可能已被守卫自己改写**。判定新增违规必须做「HEAD 版本逐文件 diff + 守卫自身判定函数」双证，禁止只看守卫输出或 git diff（基线常在 .gitignore 内）。新增静默 except 时**立刻改为可见告警**，别依赖基线豁免。
- **Pattern-Key**: guard.ratchet-baseline-self-poison | **RC**: 1（首证）| **状态**: resolved（本轮 2 处修复 + 守卫 exit 0）

## ERR-20261218-ScriptWithoutArgparseHelpTriggersProductionWrite（脚本无 argparse → `--help` 被忽略 → 真跑生产任务并改写生产数据）
- **日期**: 2026-12-18（部署点①收尾时的意外副作用，族群根因）
- **模式**: cli.help-ignored.side-effect-trigger（探参数即触发生产写盘）
- **签名**: 对 `scripts/refresh_stock_data.py` 执行 `--help` 想看参数用法 → **参数被完全忽略** → 脚本真跑生产刷新并**真实改写了基准池 CSV**：16 只更新到 2026-12-18、37 只到 2026-12-17、900925 到 2026-07-17。探参数这个「零风险动作」实际执行了全量数据刷新。
- **根因**: 脚本**没有任何 argparse**（`--help` 无处理分支 → 直接落回 `main()` 的生产路径）。凡「无参数解析 + 顶层有副作用」的脚本，`--help` = 生产执行。
- **族群面（实测量化）**: 同批排查 5 个消费方脚本**全部同病**：`scripts/fill_missing_stock_csv.py`（写生产 CSV）、`scripts/chip_distribution_study.py`（写 chip 缓存）、`run_analysis.py`（写 output CSV）、`analyze_all_stocks.py`（重写 `analysis_summary_all.md`）、`analysis/market_breadth_scan.py`（联网 + 落盘）。全仓另有 30+ 个无 argparse 的 `analysis/*.py` / `scripts/*.py`（未逐个评估副作用面）。
- **修复（5 个 + 1 个源头）**: ① `refresh_stock_data.py` 加 argparse（`main(argv=None)`，支持 `--help` / `--dry-run`），并把 `from analysis import bs_session` 下移到 dry-run 早返回**之后**（该模块在 `analysis/bs_session.py:227` 模块级安装 socket patch，import 即装属设计，但 help/dry-run 路径不应触发任何 baostock 副作用）；② 其余 5 个脚本采用**最小侵入早返回**（不动既有参数语义）：在任何副作用之前 `if "--help" in sys.argv or "-h" in sys.argv: print(...); return 0`。
- **实证**: 6 个脚本 `--help` 全部 exit=0、耗时 0.1~1.3s（修复前同批冒烟 **1m55s 超时真跑**）；**1910 个生产文件指纹（两湖全部 CSV + `analysis_summary_all.md` + universe 日志）零变化**。
- **防治（通用规则）**: **凡「顶层有副作用」的脚本，必须在副作用之前提供 `--help` 早返回**——`--help` / `-h` 是最容易被无意识触发的探参数动作，把它变成生产执行是隐蔽的数据损坏通道。批量改造时**优先读源码判定副作用面**（写文件 / 联网 / 改状态），再决定用 argparse（改调用契约）还是早返回（不动语义）。
- **Pattern-Key**: cli.help-ignored.side-effect-trigger | **RC**: 1（首证，族群面 6 脚本）| **状态**: resolved（6 脚本修复 + 1910 文件零副作用实证 + `help_smoke_guard.py` 门禁接入流水线步骤 0e4）

## ERR-20261218-NonAtomicCsvWriteLeavesTruncatedFile（非原子写盘 → 崩溃/中断留半截 CSV，静默数据损坏温床）
- **日期**: 2026-12-18（部署点①收尾时发现）
- **模式**: io.non-atomic-write.truncated-corrupt-output（非原子写生产文件）
- **签名**: `scripts/refresh_stock_data.py` 两处写盘点直接 `df.to_csv(path)` 覆盖**生产基准池 CSV**（`/Users/duguke/stock_data/*.csv`）。写盘中途进程被杀（SIGTERM/超时/OOM）→ 目标文件**半截**，而下次读取方拿到的是「存在但行数异常少」的 CSV——**不像缺失那样报错**，而是静默进入下游计算。
- **根因**: `pandas.DataFrame.to_csv(path)` 是「打开 → truncate → 逐行写」的非原子序列。**没有**「写临时文件 → fsync → `os.replace`」的原子替换步骤 → 中断点即损坏点。
- **修复**: 新增 `_atomic_to_csv(df, path)`：同目录 `tempfile.mkstemp(prefix=".refresh_tmp_", suffix=".csv")` → `to_csv` → `flush` + `os.fsync` → `os.replace` 原子替换；`finally` 清理临时文件且**清理失败走 `log.warning`（不静默）**。两处写盘点（增量追加 line 216、全量重建 line 231）均切换。
- **实证**: ① **4 项契约全通过**——正常写+回读、原子覆盖、无 `.refresh_tmp_` 残留、**写盘异常时目标文件保持旧版完整且临时文件被清理**；② 与原 `df.to_csv(index=True, index_label="")` **字节级等价**（含用生产文件 `000070_特发信息.csv`（359 行）比对）→ 不改变生产数据格式；③ 冒烟复验 `--help` exit=0 用时 0.8s、`--dry-run` exit=0 用时 0.9s（输出 `[dry-run] 关注池 37 只: 有 CSV 37 只 / 需补建 0 只`）、**54 个生产文件 mtime+size 指纹全部未变（零写盘）**。
- **顺带修正的断言错误（自查发现）**: 测试里唯一「失败」是**我自己断言写错**——`index=True` 会写 `Unnamed: 0` 索引列，与原写法一致，**非 bug**。教训：契约测试的失败断言要先自问「是代码错还是断言错」。
- **防治（通用规则）**: **写生产文件必须原子**（同目录临时文件 + fsync + `os.replace`），禁止直接 `df.to_csv(path)` 覆盖生产 CSV。写前还需做**行数防倒退检查**（`if old_n >= 30 and len(new) < old_n: 拒绝写盘`）——原子写只保证「要么旧版要么新版」，不保证新版不是空/残缺版。
- **Pattern-Key**: io.non-atomic-write.truncated-corrupt-output | **RC**: 1（首证）| **状态**: resolved（原子写 + 4 项契约 + 字节级等价 + 零副作用实证）

## ERR-20261219-DataLakeIncrementalBypassesSessionSelfHeal（增量拉取查询失败直返 → 绕过 bs_session 死会话自愈 → 700+ 只连环失败）
- **日期**: 2026-12-19
- **模式**: baostock.query-bypasses-session-relogin（直调 query_history_k_data_plus 而非 retry 包装）
- **签名**: `scripts/update_data_lake_incremental.py::_update_one_stock_inner` 调 `bs_session.query_history_k_data_plus`，失败即 `return False, f"查询失败: ..."`，**不经过** `bs_session._is_session_dead_error → force_relogin` 自愈路径。12-17 18:38 重试与 12-18 两次手动跑（19:52/20:14）实证：第 144/886 只起连接死亡，`网络接收错误。/timed out/[Errno 32] Broken pipe` 刷屏，剩余 700+ 只连环失败全灭（1952 日志 21 次/164 只，2014 日志 110 次）。
- **根因**: `bs_session.query_history_k_data_plus()` 本身无重试无自愈（只 ensure_login+_harden_socket）；自愈逻辑只在 `query_history_k_data_plus_retry` 包装内（3 次重试 + `_is_session_dead_error(error_msg)` 命中 → force_relogin）。同仓同类脚本（fill_missing_stock_csv/fill_universe_csv/refresh_stock_data/backtest_strategies 等 13 处）都已用 retry 包装，唯独本脚本直调裸函数。
- **修复**: ① 查询改走 `bs_session.query_history_k_data_plus_retry`（自带重试 + 死会话强登）；② 重试耗尽仍失败 → 若 `_is_session_dead_error(err)` 再 force_relogin 一次，让下一只从新会话开始；③ 45s→60s alarm（retry 最坏 3×(20s超时+2s sleep)+15s登录≈79s，原 45s 会中途打断）；④ retry 调用段包 `except (TimeoutError, OSError)` → 返回单只超时失败 + force_relogin，**不冒泡到 main 崩整轮**（main 主循环无 try 捕获，原异常会整轮崩）。
- **验证**: ① `py_compile` OK + import 冒烟；② 全链路 mock 三条路径：alarm 打断→"查询超时" + force_relogin=1；会话死亡文案→"查询失败" + force_relogin=1；成功→True；③ `_is_session_dead_error("网络接收错误。")`/`"接收数据异常，请稍后再试。"` 均 True（Broken pipe 是库内 print 后返回 "网络接收错误。" 的中转形态，不在关键词表也能命中）；④ retry 模拟：网络接收错误×3 → force_relogin 调 2 次后返回 error_code=0。
- **防治（通用规则）**: **调 baostock 一律不再直调 `query_history_k_data_plus`**——批量拉取必须走 `query_history_k_data_plus_retry`（或自带死会话自愈的等价包装），否则一次连接死亡后剩余全部连环失败。批量脚本的每只错误分支必须含 `_is_session_dead_error → force_relogin` 回退。
- **Pattern-Key**: baostock.query-bypasses-session-relogin | **RC**: 1 | **状态**: resolved

## [2026-12-19 每日维护 · 自查（验证点回写 2 + 补 stub 1 + 零晋升 / 零新入账）]
① **验证点回写 2 处**：`baostock.ip-blacklist-server-side`（RC=1, mitigated）——12-19 06:00 特发信息 CSV 已到 12-18（前值 12-11 恢复期），日K链路正常；黑名单机制保留常备，观察期可结。`data.sentry-alert-predicate-fragility` 维持 12-15 验收后终态（12-18 ticks 全 ok）。
② **补 stub 1 条**：12-19 00:39 `git commit -- <paths>` 绕过暂存区卷入同文件他人 hunk（家族第 3 实证）——主条 ERR-20261105-CommitSweptStagedIndex 计数行已回写但专用条缺失，本轮补 ERR-20261219-CommitPathsBypassesIndex（stub，RC 共享 =3）。**该家族已随 12-19 凌晨深究轮完成晋升**（commit 85979e4）：AGENTS.md「🔴 Git 提交集纪律」+ `scripts/commit_intent_guard.py`（selftest exit 0）+ 周流水线 0e8 接线，grep 复核在位——计入本周新晋升 1 条。
③ **零新晋升 / 零 bump**：RC≥3 家族 14 个（13 存量 + 新晋升提交集）防治规则 grep 逐一复核全在位；30 天窗口内无同签名新复发；`err.dist-io-no-timeout`（RC=5）12-12 验收点**提前闭环**（见④）；`data.sentry-alert-predicate-fragility`（RC=4）12-14 阈值改动 12-15 验收通过；`api.wrapper-param-drift`（RC=2）daily_push_cron.log 的 TypeError 块系 12-09 旧复发、12-18 close_scan 成功块在后零新发；`ops.intent-execution-chain-gap`（RC=5）无新证据。
④ **universe-weekly-refresh（10244d4d）12-19 06:00 自然 run 验收 ✅**：logs/universe_weekly.log 全绿——indices 4/4 / basic rc=0 / liq rc=0 / l1l2 rc=0 / csv_fill rc=0，补拉 1880 成功 0 失败（537s），「会话重登 @300/@600/@1200/@1500」节点后零 Bad fd/网络接收错误（计数 0），WEEKLY_REFRESH_DONE 1142s。cron list 状态已回 ok。挂账的 `err.dist-io-no-timeout` 4→5 第 5 实证验收点、eof-busy-loop 第 3 实证验收点**提前闭环**（本该 12-19 06:00，实际 04:00 已跑完）；status=error 残留系 12-12/12-18 旧失败计数，非新失败。
⑤ **data-lake-daily-incremental（7e014e28）12-18 error(2x) 定性**：17:45 与 18:35 重试两腿全败，logs/data_lake_incremental.log 显示 `[BS] 物理口旁路连接失败 Connection refused` ×6 段 + `网络接收错误` 登录失败 → baostock 服务端整窗拒绝（与 12-09 IP 封禁、12-12 限流同域的会话层拒止，非本仓代码缺陷；12-19 05:26 增量修复 commit 2b4d951 已接 retry 自愈，或属同窗服务端波动）——**瞬态/上游拒止定性，不入新条、不 bump**，挂 12-21（周一）17:45 自然 run 验收；若同签名再犯（物理口旁路 refused + 登录全败）→ 按服务端封禁路径升级（长退避/换出口），并复核与 ip-blacklist 条的机制边界。特高压出海-周复盘报告（6cd3fcb4）为 12-12 已定性瞬态（SSL EOF，fail-safe 正确），下周六自然 run 观察维持。
⑥ **Pattern-Key 查重**：本轮新增 0 个新 key（仅补 stub 引用既有家族 key）；全库 5 组已注记共享计数（runtime.failure / ops.silent-orchestrator / exec.timeout-orphan-child / data.datasource-failover / ops.intent-execution-chain-gap）+ 提交集家族（git.targeted-commit-swept-prestaged）复核无未登记重复。
⑦ **pending 检查**：grep Status/待审字段全库 pending 残留 0。
⑧ **红线核对**：cron list 实跑（06:00 窗，本 job running 属预期）——error 行 3 job（universe-weekly-refresh 10244d4d ④已验收回 ok / data-lake-daily-incremental 7e014e28 ⑤已定性 / 特高压出海-周复盘报告 6cd3fcb4 ⑤瞬态维持）全部在列 = 真 job 非历史误报；`openclaw_session_sweep` 仍不存在于 job 列表 → 历史误报维持仅 warn，未新增条目、未转发。
⑨ **本周总结滚动（12-13~12-19）**：新晋升 1 条（git.targeted-commit-swept-prestaged RC=3，12-19 → AGENTS.md「Git 提交集纪律」+ commit_intent_guard 门禁 + 0e8 接线）；RC bump 1 处（12-18 targeted-commit 1→2）；新入账 5 条（12-18 批 4 + 本轮 stub 1）；验证点闭环 2 处（heartbeat 白天恢复销案 12-17 / dist-io-no-timeout 验收提前闭环 12-19）；pending 恒 0。12-18 晚五项修复（登录顺序/标记活性探针/原子写/--help 早返回/增量自愈）均带契约与验收证据在盘，验收自然 run 待下周对照。

## [2026-12-20 每日维护 · 自查（零晋升 / 零 bump / 零新入账，周日零事件维护日）]
① **零 RC bump / 零新晋升**：RC≥3 家族 14 个防治规则 grep 逐一复核全在位（AGENTS.md/TOOLS.md 锚点 14/14 命中，含 12-19 新晋升「Git 提交集纪律」）；30 天窗口无同签名新复发；观察条（api.wrapper-param-drift RC=2 / cron.exec-env-inherits-proxy-domestic-poison RC=2 等）零新证据。
② **data-lake-daily-incremental（7e014e28，error 2x 维持）验收未到期**：logs/data_lake_incremental.log mtime 12-18 18:38 零新 run（周日非交易日，job cron 45 17 * * 1-5 不排程）→ 12-19 维护轮「baostock 服务端整窗拒止」定性维持，挂 12-21（周一）17:45 自然 run 验收；无再犯不入账。
③ **baostock 会话层零新事件**：data_source_sentry 12-20 04:29 tick「login success!」；data/runtime/baostock_blacklist.json last_seen 仍 12-11 17:30，无新封禁。
④ **Pattern-Key 查重**：全库无未登记重复（12-19 查重后零新增条目；5 组共享计数注记 + 提交集家族维持）。
⑤ **pending 检查**：grep Status/待审字段全库 pending 残留 0。
⑥ **红线核对**：cron list 实跑（06:00 窗，本 job running 属预期）——error 行仅 data-lake-daily-incremental（7e014e28，②已定性挂验收）全部在列 = 真 job 非历史误报；`openclaw_session_sweep` 仍不存在于 job 列表 → 历史误报维持仅 warn，未新增条目、未转发。
⑦ **本周总结滚动（12-14~12-20）**：新晋升 1 条（git.targeted-commit-swept-prestaged RC=3，12-19 → AGENTS.md「Git 提交集纪律」+ commit_intent_guard + 周流水线 0e8，85979e4）；RC bump 3 处（12-14 sentry-predicate 3→4 / 12-17 dist-io-no-timeout 4→5 / 12-18 targeted-commit 1→2）；新入账 7 条（12-14×2 / 12-16×2 / 12-18×2 / 12-19 stub×1）；验证点闭环 3 处（heartbeat 静默期销案 12-17 / universe-weekly 全绿提前闭环 dist-io + eof-busy 12-19 / ip-blacklist 观察结 12-19）；pending 恒 0。
