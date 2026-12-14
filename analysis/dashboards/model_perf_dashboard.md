# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-14 13:30:37
追踪日期: 2026-12-14

## 📊 openclaw-2026-12-14.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 123 |
| 成功 | 110 |
| 失败 | 13 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **89.4%** |
| 错误事件 | 24 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| nvidia/deepseek-ai/deepseek-v4.1-flash | timeout | 293 |
| amd-radeon/GLM-5.3-Flash | server_error | 238 |
| amd-radeon/GLM-5.3-Flash | timeout | 33 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 26 |
| amd-radeon/DeepSeek-V4.1-Flash | server_error | 18 |
| nvidia-2/deepseek-ai/deepseek-v4.1-flash | timeout | 11 |
| amd-direct/GLM-5.3-Flash | timeout | 10 |
| amd-radeon/DeepSeek-V4-Flash | rate_limit | 2 |
| nvidia-2/mistralai/mistral-large-4-1t-a52b | timeout | 1 |
| amd-direct/DeepSeek-V4.1-Flash | ? | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | ECONNRESET | 10 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| unknown | DeepSeek-V4-Flash | 1 |
| timeout | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 113 |
| timeout | 6 |
| server_error | 4 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 2 | 2 | 0 | 100.0% |
| GLM-5.3-Flash | 2 | 1 | 1 | 50.0% |
| DeepSeek-V4-Flash | 1 | 0 | 1 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 67 |
| cron-nested | 56 |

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
| 13:00 | 0 | 1 | 0 | 0 |
