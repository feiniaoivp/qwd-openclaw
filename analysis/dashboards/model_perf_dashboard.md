# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-15 16:30:39
追踪日期: 2026-12-15

## 📊 openclaw-2026-12-15.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 362 |
| 成功 | 157 |
| 失败 | 205 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **43.4%** |
| 错误事件 | 379 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | server_error | 76 |
| amd-radeon/GLM-5.3-Flash | rate_limit | 55 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 55 |
| amd-direct/GLM-5.3-Flash | rate_limit | 52 |
| amd-direct/GLM-5.3-Flash | server_error | 49 |
| amd-radeon/GLM-5.3-Flash | timeout | 20 |
| amd-direct/GLM-5.3-Flash | timeout | 20 |
| amd-direct/Gemma-4-31B-IT | rate_limit | 12 |
| nvidia-2/mistralai/mistral-large-4-1t-a52b | timeout | 6 |
| amd-direct/Gemma-4-31B-IT | server_error | 5 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | ECONNRESET | 2 |
| DeepSeek-V4.1-Flash | ? | 2 |
| Gemma-4-31B-IT | ? | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| server_error | DeepSeek-V4-Flash | 8 |
| rate_limit | DeepSeek-V4-Flash | 5 |
| unknown | DeepSeek-V4-Flash | 4 |
| rate_limit | Gemma-4-31B-IT | 4 |
| timeout | GLM-5.3-Flash | 2 |
| server_error | Gemma-4-31B-IT | 2 |
| server_error | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| rate_limit | 183 |
| unknown | 165 |
| server_error | 11 |
| timeout | 3 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 61 | 61 | 0 | 100.0% |
| GLM-5.3-Flash | 50 | 47 | 3 | 94.0% |
| DeepSeek-V4-Flash | 17 | 0 | 17 | 0.0% |
| Gemma-4-31B-IT | 6 | 0 | 6 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 202 |
| cron-nested | 160 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 04:00 | 16 | 0 | 0 | 0 |
| 05:00 | 37 | 7 | 0 | 0 |
| 14:00 | 13 | 28 | 0 | 0 |
| 15:00 | 41 | 99 | 0 | 0 |
| 16:00 | 50 | 71 | 0 | 0 |
