# model-perf-sentry 2026-12-13 严重告警分析

哨兵脚本口径：amd-direct 116 决策 / 98 成功 / 84.5%（每 tick 冻结不变）。
**实际健康度远差于此数字**，下面为逐级核账（日志 ~/.openclaw/logs/openclaw-2026-12-13.log）。

## 1. 主模型 amd-direct/DeepSeek-V4.1-Flash 已无有效样本
- agents.defaults.model.primary = `amd-direct/DeepSeek-V4.1-Flash`
- 今日任何 provider 的 `DeepSeek-V4.1-Flash` 决策：失败 3 / 成功 4，最后一次 **UTC 03:49**（北京 11:49）
- 该模型自 12-11 起无 `model-fetch` 记录（日志中最后一次 amd-direct 网络响应：UTC 02:20）

## 2. 直接原因：主力备用 nvidia 端点 410 全灭
- `provider=nvidia model=deepseek-ai/deepseek-v4.1-flash status=410`（application/problem+json）**1516+ 次**，覆盖 UTC 00:00 至 08:31 **每一小时**（50/50/41/51/37/44/36/42/27）
- 410 Gone = 该端点已永久下线/退役，不是限流或超时；candidate 冷却探测（probe_cooldown_candidate）也全失败
- 旁证：nvidia mistral-large / nemotron 系列（nvidia-2）今日同样 0 成功（40/40、1/1 全失败）

## 3. 链尾兜底也不健康
- `amd-radeon/GLM-5.3-Flash`：275 次候选 **仅 26 成功（9.4%）**，失败 251；最后一次失败 UTC 08:26（北京 16:26，仍在发生）
- 今日 429 共 294 次；`[compaction-diag] ... reason=timeout` 多起（heartbeat 会话 context-overflow + timeout）

## 4. 数据缺口 ≠ 停机
- amd-direct 的 DeepSeek-V4-Flash 今日 94/106 成功（末次 UTC 03:11 北京 11:11）后无新尝试 → 哨兵「84.5% 冻结」是旧样本，不代表现在可用
- 11:00 后 amd 系日志骤降（UTC 03 后每小时个位数），正对应当日主流量全转头像失败的 nvidia 410 链

## 5. 待确认
- `config.patch write` 今日 3 次集中于 UTC 02:24-02:25（北京 10:24-10:25，Control UI 操作），与跌变时间吻合；无法确认是否为主动改路由，需人工核对 openclaw.json 变更历史

## 结论（给用户）
1. 哨兵 84.5% 是失真值，真实状态：**主模型无可用端点，备用端点 410 全灭，链尾 GLM-5.3-Flash 仅 9.4% 成功**
2. 修复建议（需 /approve）：将 `nvidia/deepseek-ai/deepseek-v4.1-flash` 从 fallbacks 移除或换可用模型；评估 amd-direct/DeepSeek-V4.1-Flash 是否仍在线；复核 GLM-5.3-Flash 失败原因（429/其他）
3. 哨兵改进（另立）：对「无新样本」做显式静默检测，不要继续报冻结成功率；对 nvidia 410 做独立账目
