# 视频方案《6分钟搭出能自己干活的AI知识库》× 本工作区落地匹配 — 五步对抗式评审

日期：2026-12-06 | 请求：独孤客 | 触发：视频详细总结（YouTube Y-27R4qPnYE）
方法：skill `five-step-adversarial-review`（过程落盘，回复只给终态）

## 1. 多维拆解（预注册证伪条件）

### 维度A：采集自动化（视频的"采购员"——定时抓取/去重/归档）
- 证伪条件：若本工作区「新闻抓取→KB 入库」链路已全自动且 Detailed 覆盖率持续上升，则"入库断点"判断被推翻。

### 维度B：调取速度与精准（视频关键洞察——"10秒精准调出"）
- 证伪条件：若 memory_search 语义检索已能召回 KB 内容（或 grep 已足够满足真实提问场景），则 extraPaths 增强无价值。

### 维度C：多端闭环（手机随时存取——入库+提问双向）
- 证伪条件：若 Telegram 已实现双向（手机转发入库 + 手机提问返回）且用户实际在用，则手机闭环无缺口。

### 现状基线（证据，2026-12-06 实测）
- KB 规模：8638 行 / 3808 条目，正文覆盖率 31.51%（Stub 654 / Summary 246 / Detailed 300）[来源: scripts/kb_content_audit.py]
- 灌溉进度：backfill_progress.json 已完成 276 条 [来源: data/news/backfill_progress.json]
- KB 最近 3 次 commit 均为快照类（pre-upgrade/clash snapshot/sentiment fix），非灌溉批次 [来源: git log -- data/news/knowledge_base.md]
- memorySearch 配置为空（默认只索引 MEMORY.md/USER.md/memory/，不含 data/news）[来源: ~/.openclaw/openclaw.json]
- 官方确认 memory.search.extraPaths 支持文件级索引 + evergreen 标志 [来源: docs/reference/memory-config.md:622]
- Telegram 通道 enabled=true，cron announce 均已投递成功 [来源: openclaw.json + cron state]
- news-monitor-afternoon 与 knowledge_base.md 存在"static 追加型产物"关联 [来源: scripts/cron_truth_guard.py:69]

## 2. 正反推演

### 维度A
- 乐观臂（已具备）：blogwatcher-daily-scan 每日 06:30 全自动 13 源扫描+去重+噪声清理+关注池摘要 [来源: MEMORY.md RSSHub 管线条目]；kb_append_guard.py 提供脚本级收口去重门禁 [来源: skills/news-kb-irrigation/SKILL.md 步骤0]。视频的"定时任务里写清筛选去重标准"只是提示词层面，我们是脚本门禁——强度更高。
- 悲观臂（入库断点分两层）：①追加型收口入库有自动通道（news-monitor-afternoon 关联 KB 写入）；但 ②Detailed 级深度灌溉（plan→queue→synthesize→write→gate）仍是 agent 手动批量行为，覆盖证据：覆盖率仅 31.5%、Detailed 300 条、近月 KB 无灌溉类 commit。视频方案的"自我生长"在我们这里=入库自动、深水区半自动。
- 死因预注册：若"深水区半自动"判断错，最可能是某 cron 已含完整灌溉链（未查 cron payload 全文）。

### 维度B
- 乐观臂：agent 可 grep/read KB 毫秒级返回；kb_* 工具链 9 个脚本成熟。
- 悲观臂：语义提问（"XX公司 Q3 毛利率变化"）grep 关键词不全即调不出；memory_search 完全不覆盖 KB → 违背"10秒精准调出"。extraPaths 是官方低成本解法。
- 死因预注册：若 extraPaths 上线后召回质量差，最可能是单文件 3800 条混合主题+长条目（最大 5054 字）稀释嵌入 → 即视频避坑一"串台"。

### 维度C
- 乐观臂：Telegram 推送侧已全自动（blogwatcher/cron announce 均投递成功）；OpenClaw Telegram 天然双向，手机提问→bot 已零成本可用。
- 悲观臂：手机→库方向（转发文章/PDF 入库）无既定流程与使用习惯；提问质量依赖维度B，而维度B 当前缺。
- 死因预注册：若"零开发打通"错，最可能是 bot 端文件类型/大小限制或链接解析失败（未实测）。

### 3. 深度质疑（换位挑剔第三方）

质疑1（指向A）：「覆盖率 31.5% 说明半人工，但也许用户根本不需要 Detailed——stub+summary 已够回答问题。你们在优化一个没人消费的库。」→ 若此质疑成立，最可能的死因是：为灌溉而灌溉，烧 agent 时间做无消费产出。

质疑2（指向B）：「extraPaths 索引 3800 条单文件，嵌入会互相稀释；且 KB 条目是结构化 bullet，不是叙述文——bge-m3 类嵌入对这种格式的召回未验证。『把索引开关打开就 10 秒调出』是把工程量外包给一行配置。」→ 若错，死因最可能是：低估了 KB 内容质量（Data/Insight 标签行其实是强语义信号）。

质疑3（指向C）：「手机闭环是视频的卖点，但该用户是量化交易者，主战场是 iMac 前的复盘，手机端真实使用频率存疑。给不用的功能做闭环=玩具。」→ 若错，死因：用户通勤/出差场景真实存在（他配置了 Telegram 推送就是证据）。

质疑4（系统性）：「视频是 To-C 轻量教程（云端知识库+通用 Agent），本工作区是重度量化系统（36 只关注池/回测流水线/零损失门禁）。照搬『按主题分库』会破坏现有 kb_* 工具链的单文件假设——9 个脚本全硬编码 knowledge_base.md 路径 [来源: grep knowledge_base scripts/]。」→ 若错，死因：分库成本被低估。

## 4. 全局复盘（逐条回应）

质疑1 → 采纳并修正：入库策略不应追求 100% 覆盖，而应「查询驱动灌溉」——先用 extraPaths+memory_search 让 KB 可查，根据真实 query miss 记录反向决定灌溉优先级（把 kb_expansion_planner 的 Top-100 价值分与真实检索 miss 对齐）。这修正了维度A的行动优先级：先通调取，再谈灌溉。

质疑2 → 部分采纳并修正：不直接索引整个 8638 行文件赌一把，先做小规模召回实测（10 个典型问题测召回率），若 Top-3 命中率 <60% 再考虑分主题视图（只读分层文件，不动主库，不破坏 9 脚本单文件假设）。采纳质疑4的保护性约束。

质疑3 → 驳回：Telegram 双向的提问侧是零开发成本的（现有通道已通），「不用」的代价≈0，而「用时没有」的代价高。只做提问侧打通+使用习惯引导，不做转发入库的重开发。

质疑4 → 采纳为核心约束：禁止物理分库。如需主题隔离，用「视图文件/索引层」实现，主库结构不动。这也符合 AGENTS.md「先盘点存量再立项」红线。

## 5. 终态结论（约500字）

**结论：视频方案与本工作区高度重合但起点更高——采集端已超前（自动化+去重门禁均为脚本级而非提示词级），真正的缺口恰好是视频说的那个关键洞察：「10秒精准调出」。当前 KB（3808 条/31.5% 覆盖率）对 memory_search 完全不可见，语义提问调不出来。**

**若执行（按优先级，全部零新依赖）**：
1. **调取侧（最高优先，一行配置+验证）**：openclaw.json 加 `memory.search.extraPaths: [{path: "data/news/knowledge_base.md", evergreen: true}]`，然后 `openclaw memory status` 确认索引、用 5~10 个典型问题（个股 Q3 业绩/机构动向/政策）实测 Top-3 召回；若召回 <60%，建只读主题视图文件再索引（主库结构不动——9 个 kb_* 脚本硬编码单文件路径，物理分库是红线）。
2. **灌溉侧（第二优先，改优先级来源）**：灌溉不追求覆盖率，改为「查询驱动」：记录真实检索 miss → 反向排序灌溉队列（与 kb_expansion_planner 价值分合并）。现有 276 条队列继续消化即可，无需新 cron。
3. **手机侧（第三优先，零开发）**：Telegram 提问侧已天然可用（通道 enabled，推送均 delivered），仅需使用习惯建立；转发入库暂不做（低频+有 append_guard 门禁成本）。
4. **避坑两条全部已内建**：「分主题防串台」→ 靠视图层实现而非分库；「筛选去重写进定时任务」→ kb_append_guard.py + blogwatcher 噪声清理已是脚本门禁，强度高于视频的提示词方案。

**触发器**：先做第 1 步（半小时内可完成），召回实测数据决定第 2 步走向。若实测召回 ≥80%，此项收尾；若 <60%，立项视图层方案再评审。

**错了怎么办（失效条件）**：若 extraPaths 索引导致 memory_search 全局查询质量下降（其他记忆查询被 KB 噪声淹没），立即移除该配置——这是纯配置变更，回滚成本≈0。

过程文件：analysis/research/2026-12-06_ai_kb_video_match_review.md
