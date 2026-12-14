# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-14 23:30:40
追踪日期: 2026-12-14

## 📊 openclaw-2026-12-14.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 866 |
| 成功 | 398 |
| 失败 | 468 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **46.0%** |
| 错误事件 | 681 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| nvidia/deepseek-ai/deepseek-v4.1-flash | timeout | 293 |
| amd-radeon/GLM-5.3-Flash | server_error | 267 |
| amd-direct/GLM-5.3-Flash | server_error | 131 |
| amd-radeon/GLM-5.3-Flash | rate_limit | 102 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 102 |
| amd-direct/GLM-5.3-Flash | timeout | 44 |
| amd-radeon/GLM-5.3-Flash | timeout | 34 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 26 |
| amd-radeon/DeepSeek-V4.1-Flash | server_error | 19 |
| amd-direct/DeepSeek-V4.1-Flash | server_error | 15 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | ECONNRESET | 17 |
| GLM-5.3-Flash | ? | 3 |
| DeepSeek-V4.1-Flash | ? | 2 |
| DeepSeek-V4.1-Flash | ECONNRESET | 1 |
| DeepSeek-V4-Flash | UND_ERR_SOCKET | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| server_error | DeepSeek-V4-Flash | 12 |
| timeout | DeepSeek-V4-Flash | 11 |
| timeout | GLM-5.3-Flash | 5 |
| timeout | Gemma-4-31B-IT | 5 |
| unknown | DeepSeek-V4-Flash | 3 |
| server_error | Gemma-4-31B-IT | 2 |
| server_error | DeepSeek-V4.1-Flash | 1 |
| server_error | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| rate_limit | 417 |
| unknown | 403 |
| timeout | 26 |
| server_error | 20 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 205 | 205 | 0 | 100.0% |
| GLM-5.3-Flash | 91 | 85 | 6 | 93.4% |
| DeepSeek-V4-Flash | 26 | 0 | 26 | 0.0% |
| Gemma-4-31B-IT | 7 | 0 | 7 | 0.0% |
| DeepSeek-V4.1-Flash | 2 | 1 | 1 | 50.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 515 |
| cron-nested | 351 |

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
| 21:00 | 128 | 143 | 0 | 0 |
| 22:00 | 28 | 40 | 0 | 0 |
| 23:00 | 3 | 6 | 0 | 0 |
