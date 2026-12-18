# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-18 21:30:41
追踪日期: 2026-12-18

## 📊 openclaw-2026-12-18.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 1721 |
| 成功 | 891 |
| 失败 | 830 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **51.8%** |
| 错误事件 | 985 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | rate_limit | 210 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 206 |
| amd-direct/GLM-5.3-Flash | timeout | 119 |
| nvidia-2/minimaxai/minimax-m3.1-flash | rate_limit | 100 |
| amd-radeon/GLM-5.3-Flash | timeout | 19 |
| amd-direct/DeepSeek-V4.1-Flash | timeout | 16 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 7 |
| nvidia-2/minimaxai/minimax-m3.1-flash | timeout | 5 |
| nvidia-2/minimaxai/minimax-m3.1-flash | server_error | 4 |
| nvidia/mistralai/mistral-large-4-1t-a52b | timeout | 2 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | UND_ERR_CONNECT_TIMEOUT | 98 |
| GLM-5.3-Flash | ECONNRESET | 17 |
| DeepSeek-V4.1-Flash | UND_ERR_CONNECT_TIMEOUT | 13 |
| DeepSeek-V4-Flash | UND_ERR_CONNECT_TIMEOUT | 10 |
| Gemma-4-31B-IT | UND_ERR_CONNECT_TIMEOUT | 4 |
| Gemma-4-31B-IT | ? | 4 |
| DeepSeek-V4.1-Flash | ECONNRESET | 3 |
| DeepSeek-V4-Flash | ECONNRESET | 1 |
| Gemma-4-31B-IT | ECONNRESET | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| rate_limit | DeepSeek-V4-Flash | 345 |
| rate_limit | DeepSeek-V4.1-Flash | 206 |
| timeout | DeepSeek-V4-Flash | 20 |
| unknown | DeepSeek-V4-Flash | 19 |
| timeout | Gemma-4-31B-IT | 19 |
| timeout | GLM-5.3-Flash | 9 |
| rate_limit | Gemma-4-31B-IT | 4 |
| timeout | DeepSeek-V4.1-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 910 |
| rate_limit | 761 |
| timeout | 50 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 695 | 695 | 0 | 100.0% |
| DeepSeek-V4-Flash | 384 | 0 | 384 | 0.0% |
| DeepSeek-V4.1-Flash | 207 | 0 | 207 | 0.0% |
| GLM-5.3-Flash | 205 | 196 | 9 | 95.6% |
| Gemma-4-31B-IT | 23 | 0 | 23 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 1102 |
| cron-nested | 619 |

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
| 15:00 | 27 | 56 | 0 | 0 |
| 16:00 | 90 | 142 | 0 | 0 |
| 17:00 | 116 | 183 | 0 | 0 |
| 18:00 | 110 | 187 | 0 | 0 |
| 19:00 | 75 | 121 | 0 | 0 |
| 20:00 | 53 | 106 | 0 | 0 |
| 21:00 | 8 | 11 | 0 | 0 |
