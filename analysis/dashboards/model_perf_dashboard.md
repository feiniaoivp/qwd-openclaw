# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-14 21:30:41
追踪日期: 2026-12-14

## 📊 openclaw-2026-12-14.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 660 |
| 成功 | 305 |
| 失败 | 355 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **46.2%** |
| 错误事件 | 554 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| nvidia/deepseek-ai/deepseek-v4.1-flash | timeout | 293 |
| amd-radeon/GLM-5.3-Flash | server_error | 267 |
| amd-direct/GLM-5.3-Flash | server_error | 125 |
| amd-radeon/GLM-5.3-Flash | rate_limit | 92 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 92 |
| amd-direct/GLM-5.3-Flash | timeout | 41 |
| amd-radeon/GLM-5.3-Flash | timeout | 34 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 26 |
| amd-radeon/DeepSeek-V4.1-Flash | server_error | 19 |
| amd-direct/DeepSeek-V4.1-Flash | server_error | 14 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | ECONNRESET | 17 |
| GLM-5.3-Flash | ? | 2 |
| DeepSeek-V4.1-Flash | ECONNRESET | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| server_error | DeepSeek-V4-Flash | 9 |
| timeout | DeepSeek-V4-Flash | 9 |
| timeout | GLM-5.3-Flash | 5 |
| timeout | Gemma-4-31B-IT | 4 |
| unknown | DeepSeek-V4-Flash | 3 |
| server_error | Gemma-4-31B-IT | 2 |
| server_error | DeepSeek-V4.1-Flash | 1 |
| server_error | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 310 |
| rate_limit | 310 |
| timeout | 23 |
| server_error | 17 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 120 | 120 | 0 | 100.0% |
| GLM-5.3-Flash | 83 | 77 | 6 | 92.8% |
| DeepSeek-V4-Flash | 21 | 0 | 21 | 0.0% |
| Gemma-4-31B-IT | 6 | 0 | 6 | 0.0% |
| DeepSeek-V4.1-Flash | 2 | 1 | 1 | 50.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 337 |
| cron-nested | 323 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 00:00 | 7 | 0 | 0 | 0 |
| 01:00 | 7 | 0 | 0 | 0 |
| 02:00 | 6 | 0 | 0 | 0 |
| 03:00 | 7 | 0 | 0 | 0 |
| 04:00 | 8 | 0 | 0 | 0 |
| 05:00 | 60 | 3 | 0 | 0 |
| 06:00 | 11 | 2 | 0 | 0 |
| 07:00 | 1 | 4 | 0 | 0 |
| 10:00 | 2 | 2 | 0 | 0 |
| 11:00 | 1 | 1 | 0 | 0 |
| 13:00 | 3 | 9 | 0 | 0 |
| 14:00 | 19 | 40 | 0 | 0 |
| 15:00 | 23 | 63 | 0 | 0 |
| 16:00 | 5 | 13 | 0 | 0 |
| 17:00 | 6 | 12 | 0 | 0 |
| 18:00 | 5 | 12 | 0 | 0 |
| 19:00 | 9 | 22 | 0 | 0 |
| 20:00 | 59 | 96 | 0 | 0 |
| 21:00 | 66 | 76 | 0 | 0 |
