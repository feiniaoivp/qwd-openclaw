# Model Performance Dashboard — amd-direct

更新时间: 2026-12-13 21:30:40
追踪日期: 2026-12-13

## 📊 openclaw-2026-12-13.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 141 |
| 成功 | 117 |
| 失败 | 24 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **83.0%** |
| 错误事件 | 84 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| nvidia/deepseek-ai/deepseek-v4.1-flash | timeout | 1011 |
| amd-radeon/GLM-5.3-Flash | rate_limit | 183 |
| amd-direct/DeepSeek-V4-Flash | timeout | 36 |
| amd-radeon/DeepSeek-V4-Flash | timeout | 30 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 21 |
| amd-radeon/GLM-5.3-Flash | timeout | 20 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 12 |
| amd-direct/Gemma-4-31B-IT | ? | 12 |
| deepseek/deepseek-chat | timeout | 9 |
| nvidia/z-ai/glm-5.3-flash | timeout | 8 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| DeepSeek-V4-Flash | ECONNRESET | 23 |
| DeepSeek-V4-Flash | UND_ERR_SOCKET | 17 |
| Gemma-4-31B-IT | ECONNRESET | 6 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| timeout | DeepSeek-V4-Flash | 13 |
| timeout | Gemma-4-31B-IT | 7 |
| unknown | DeepSeek-V4-Flash | 4 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 121 |
| timeout | 20 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| deepseek-ai/deepseek-v4.1-flash | 79 | 79 | 0 | 100.0% |
| GLM-5.3-Flash | 23 | 23 | 0 | 100.0% |
| DeepSeek-V4-Flash | 17 | 0 | 17 | 0.0% |
| mistralai/mistral-large-4-1t-a52b | 15 | 15 | 0 | 100.0% |
| Gemma-4-31B-IT | 7 | 0 | 7 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| cron-nested | 80 |
| ? | 60 |
| main | 1 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 00:00 | 7 | 0 | 0 | 0 |
| 01:00 | 7 | 0 | 0 | 0 |
| 02:00 | 6 | 0 | 0 | 0 |
| 03:00 | 7 | 0 | 0 | 0 |
| 04:00 | 7 | 1 | 0 | 0 |
| 05:00 | 10 | 4 | 0 | 0 |
| 06:00 | 18 | 9 | 0 | 0 |
| 07:00 | 11 | 1 | 0 | 0 |
| 08:00 | 8 | 1 | 0 | 0 |
| 09:00 | 9 | 1 | 0 | 0 |
| 10:00 | 6 | 1 | 0 | 0 |
| 11:00 | 2 | 0 | 0 | 0 |
| 16:00 | 2 | 2 | 0 | 0 |
| 17:00 | 2 | 2 | 0 | 0 |
| 19:00 | 1 | 0 | 0 | 0 |
| 20:00 | 10 | 2 | 0 | 0 |
| 21:00 | 4 | 0 | 0 | 0 |
