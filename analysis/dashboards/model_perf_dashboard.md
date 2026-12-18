# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-18 15:30:38
追踪日期: 2026-12-18

## 📊 openclaw-2026-12-18.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 461 |
| 成功 | 419 |
| 失败 | 42 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **90.9%** |
| 错误事件 | 49 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| nvidia-2/minimaxai/minimax-m3.1-flash | rate_limit | 38 |
| amd-radeon/GLM-5.3-Flash | timeout | 19 |
| amd-radeon/GLM-5.3-Flash | rate_limit | 13 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 9 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 7 |
| amd-direct/GLM-5.3-Flash | timeout | 7 |
| nvidia/mistralai/mistral-large-4-1t-a52b | timeout | 2 |
| nvidia-2/deepseek-ai/deepseek-v4.1-flash | timeout | 2 |
| nvidia-2/minimaxai/minimax-m3.1-flash | context_overflow | 2 |
| nvidia-2/minimaxai/minimax-m3.1-flash | server_error | 2 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | ECONNRESET | 7 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| rate_limit | DeepSeek-V4-Flash | 15 |
| rate_limit | DeepSeek-V4.1-Flash | 9 |
| timeout | DeepSeek-V4-Flash | 3 |
| unknown | DeepSeek-V4-Flash | 3 |
| timeout | DeepSeek-V4.1-Flash | 1 |
| timeout | GLM-5.3-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 422 |
| rate_limit | 33 |
| timeout | 6 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 412 | 412 | 0 | 100.0% |
| DeepSeek-V4-Flash | 21 | 0 | 21 | 0.0% |
| DeepSeek-V4.1-Flash | 10 | 0 | 10 | 0.0% |
| GLM-5.3-Flash | 8 | 7 | 1 | 87.5% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 433 |
| cron-nested | 28 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 01:00 | 0 | 1 | 0 | 0 |
| 02:00 | 0 | 2 | 0 | 0 |
| 03:00 | 3 | 0 | 0 | 0 |
| 04:00 | 136 | 3 | 0 | 0 |
| 05:00 | 137 | 16 | 0 | 0 |
| 06:00 | 40 | 0 | 0 | 0 |
| 07:00 | 72 | 2 | 0 | 0 |
| 08:00 | 24 | 0 | 0 | 0 |
| 15:00 | 7 | 18 | 0 | 0 |
