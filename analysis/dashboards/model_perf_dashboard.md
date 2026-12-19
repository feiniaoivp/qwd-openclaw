# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-19 20:30:41
追踪日期: 2026-12-19

## 📊 openclaw-2026-12-19.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 211 |
| 成功 | 187 |
| 失败 | 24 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **88.6%** |
| 错误事件 | 24 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | rate_limit | 11 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 10 |
| nvidia-2/minimaxai/minimax-m3.1-flash | rate_limit | 2 |
| amd-direct/DeepSeek-V4.1-Flash | context_overflow | 2 |
| deepseek/deepseek-chat | timeout | 1 |
| amd-radeon/GLM-5.3-Flash | timeout | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

（无 transport 失败）

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| rate_limit | DeepSeek-V4.1-Flash | 10 |
| unknown | DeepSeek-V4-Flash | 3 |
| rate_limit | DeepSeek-V4-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 190 |
| rate_limit | 21 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 176 | 176 | 0 | 100.0% |
| GLM-5.3-Flash | 11 | 11 | 0 | 100.0% |
| DeepSeek-V4.1-Flash | 10 | 0 | 10 | 0.0% |
| DeepSeek-V4-Flash | 4 | 0 | 4 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 180 |
| cron-nested | 31 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 00:00 | 1 | 0 | 0 | 0 |
| 01:00 | 65 | 1 | 0 | 0 |
| 02:00 | 40 | 0 | 0 | 0 |
| 03:00 | 39 | 0 | 0 | 0 |
| 05:00 | 32 | 3 | 0 | 0 |
| 19:00 | 4 | 10 | 0 | 0 |
| 20:00 | 6 | 10 | 0 | 0 |
