# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-15 23:30:41
追踪日期: 2026-12-15

## 📊 openclaw-2026-12-15.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 1078 |
| 成功 | 415 |
| 失败 | 663 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **38.5%** |
| 错误事件 | 919 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | rate_limit | 209 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 209 |
| amd-radeon/GLM-5.3-Flash | server_error | 76 |
| amd-direct/GLM-5.3-Flash | server_error | 66 |
| amd-direct/GLM-5.3-Flash | rate_limit | 52 |
| amd-direct/GLM-5.3-Flash | timeout | 46 |
| amd-radeon/GLM-5.3-Flash | timeout | 20 |
| amd-direct/DeepSeek-V4.1-Flash | server_error | 17 |
| amd-direct/Gemma-4-31B-IT | rate_limit | 12 |
| amd-direct/DeepSeek-V4.1-Flash | timeout | 12 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| DeepSeek-V4.1-Flash | ? | 9 |
| GLM-5.3-Flash | ? | 4 |
| GLM-5.3-Flash | ECONNRESET | 3 |
| Gemma-4-31B-IT | ? | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| server_error | DeepSeek-V4-Flash | 17 |
| unknown | DeepSeek-V4-Flash | 9 |
| timeout | Gemma-4-31B-IT | 8 |
| timeout | DeepSeek-V4-Flash | 7 |
| rate_limit | DeepSeek-V4-Flash | 6 |
| rate_limit | Gemma-4-31B-IT | 4 |
| timeout | GLM-5.3-Flash | 3 |
| server_error | Gemma-4-31B-IT | 3 |
| server_error | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| rate_limit | 610 |
| unknown | 428 |
| server_error | 21 |
| timeout | 19 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| GLM-5.3-Flash | 199 | 195 | 4 | 98.0% |
| mistralai/mistral-large-4-1t-a52b | 171 | 171 | 0 | 100.0% |
| DeepSeek-V4-Flash | 39 | 0 | 39 | 0.0% |
| Gemma-4-31B-IT | 15 | 0 | 15 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| cron-nested | 617 |
| ? | 461 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 04:00 | 16 | 0 | 0 | 0 |
| 05:00 | 37 | 7 | 0 | 0 |
| 14:00 | 13 | 28 | 0 | 0 |
| 15:00 | 41 | 99 | 0 | 0 |
| 16:00 | 99 | 143 | 0 | 0 |
| 17:00 | 55 | 93 | 0 | 0 |
| 18:00 | 63 | 113 | 0 | 0 |
| 19:00 | 43 | 80 | 0 | 0 |
| 20:00 | 36 | 72 | 0 | 0 |
| 21:00 | 6 | 12 | 0 | 0 |
| 22:00 | 3 | 10 | 0 | 0 |
| 23:00 | 3 | 6 | 0 | 0 |
