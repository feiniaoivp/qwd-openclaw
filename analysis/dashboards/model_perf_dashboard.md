# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-15 19:30:39
追踪日期: 2026-12-15

## 📊 openclaw-2026-12-15.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 859 |
| 成功 | 342 |
| 失败 | 517 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **39.8%** |
| 错误事件 | 761 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | rate_limit | 144 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 144 |
| amd-radeon/GLM-5.3-Flash | server_error | 76 |
| amd-direct/GLM-5.3-Flash | server_error | 62 |
| amd-direct/GLM-5.3-Flash | rate_limit | 52 |
| amd-direct/GLM-5.3-Flash | timeout | 41 |
| amd-radeon/GLM-5.3-Flash | timeout | 20 |
| amd-direct/DeepSeek-V4.1-Flash | server_error | 17 |
| amd-direct/Gemma-4-31B-IT | rate_limit | 12 |
| amd-direct/DeepSeek-V4.1-Flash | timeout | 12 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| DeepSeek-V4.1-Flash | ? | 9 |
| GLM-5.3-Flash | ECONNRESET | 2 |
| GLM-5.3-Flash | ? | 2 |
| Gemma-4-31B-IT | ? | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| server_error | DeepSeek-V4-Flash | 15 |
| unknown | DeepSeek-V4-Flash | 9 |
| timeout | Gemma-4-31B-IT | 7 |
| timeout | DeepSeek-V4-Flash | 7 |
| rate_limit | DeepSeek-V4-Flash | 6 |
| rate_limit | Gemma-4-31B-IT | 4 |
| timeout | GLM-5.3-Flash | 3 |
| server_error | Gemma-4-31B-IT | 3 |
| server_error | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| rate_limit | 467 |
| unknown | 355 |
| server_error | 19 |
| timeout | 18 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 159 | 159 | 0 | 100.0% |
| GLM-5.3-Flash | 138 | 134 | 4 | 97.1% |
| DeepSeek-V4-Flash | 37 | 0 | 37 | 0.0% |
| Gemma-4-31B-IT | 14 | 0 | 14 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 433 |
| cron-nested | 426 |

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
| 19:00 | 18 | 34 | 0 | 0 |
