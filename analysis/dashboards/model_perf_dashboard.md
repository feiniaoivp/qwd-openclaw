# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-16 18:30:50
追踪日期: 2026-12-16

## 📊 openclaw-2026-12-16.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 271 |
| 成功 | 234 |
| 失败 | 37 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **86.3%** |
| 错误事件 | 92 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-direct/GLM-5.3-Flash | server_error | 48 |
| amd-radeon/DeepSeek-V4.1-Flash | server_error | 46 |
| amd-radeon/GLM-5.3-Flash | server_error | 44 |
| amd-radeon/GLM-5.3-Flash | timeout | 25 |
| nvidia-2/mistralai/mistral-large-4-1t-a52b | timeout | 14 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 12 |
| amd-radeon/DeepSeek-V4-Flash | server_error | 8 |
| amd-direct/GLM-5.3-Flash | timeout | 6 |
| amd-radeon/DeepSeek-V4-Flash | timeout | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | ECONNRESET | 6 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| server_error | DeepSeek-V4.1-Flash | 7 |
| unknown | DeepSeek-V4-Flash | 6 |
| server_error | GLM-5.3-Flash | 6 |
| timeout | DeepSeek-V4-Flash | 4 |
| rate_limit | DeepSeek-V4-Flash | 3 |
| timeout | DeepSeek-V4.1-Flash | 1 |
| timeout | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 240 |
| server_error | 20 |
| timeout | 8 |
| rate_limit | 3 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 233 | 233 | 0 | 100.0% |
| DeepSeek-V4-Flash | 13 | 0 | 13 | 0.0% |
| DeepSeek-V4.1-Flash | 8 | 0 | 8 | 0.0% |
| GLM-5.3-Flash | 8 | 1 | 7 | 12.5% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 246 |
| cron-nested | 25 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 04:00 | 51 | 4 | 0 | 0 |
| 05:00 | 70 | 8 | 0 | 0 |
| 06:00 | 0 | 1 | 0 | 0 |
| 07:00 | 1 | 20 | 0 | 0 |
| 09:00 | 0 | 3 | 0 | 0 |
| 16:00 | 68 | 1 | 0 | 0 |
| 17:00 | 39 | 0 | 0 | 0 |
| 18:00 | 5 | 0 | 0 | 0 |
