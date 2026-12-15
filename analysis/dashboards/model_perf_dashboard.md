# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-15 15:30:39
追踪日期: 2026-12-15

## 📊 openclaw-2026-12-15.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 149 |
| 成功 | 79 |
| 失败 | 70 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **53.0%** |
| 错误事件 | 105 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | server_error | 76 |
| amd-radeon/GLM-5.3-Flash | rate_limit | 31 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 31 |
| amd-direct/GLM-5.3-Flash | server_error | 24 |
| amd-radeon/GLM-5.3-Flash | timeout | 20 |
| amd-direct/GLM-5.3-Flash | timeout | 10 |
| nvidia-2/mistralai/mistral-large-4-1t-a52b | timeout | 6 |
| nvidia/z-ai/glm-5.3-flash | timeout | 1 |
| amd-radeon/DeepSeek-V4-Flash | timeout | 1 |
| nvidia/z-ai/glm-5.3-flash | ? | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

（无 transport 失败）

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| unknown | DeepSeek-V4-Flash | 2 |
| server_error | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 85 |
| rate_limit | 62 |
| timeout | 1 |
| server_error | 1 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| GLM-5.3-Flash | 27 | 26 | 1 | 96.3% |
| mistralai/mistral-large-4-1t-a52b | 4 | 4 | 0 | 100.0% |
| DeepSeek-V4-Flash | 2 | 0 | 2 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| cron-nested | 89 |
| ? | 60 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 04:00 | 16 | 0 | 0 | 0 |
| 05:00 | 37 | 7 | 0 | 0 |
| 14:00 | 13 | 28 | 0 | 0 |
| 15:00 | 13 | 35 | 0 | 0 |
