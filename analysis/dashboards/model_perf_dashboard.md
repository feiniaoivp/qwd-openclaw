# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-18 23:30:41
追踪日期: 2026-12-18

## 📊 openclaw-2026-12-18.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 1848 |
| 成功 | 944 |
| 失败 | 904 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **51.1%** |
| 错误事件 | 1060 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | rate_limit | 221 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 217 |
| amd-direct/GLM-5.3-Flash | timeout | 120 |
| nvidia-2/minimaxai/minimax-m3.1-flash | rate_limit | 114 |
| amd-radeon/GLM-5.3-Flash | timeout | 19 |
| amd-direct/DeepSeek-V4.1-Flash | timeout | 16 |
| nvidia-2/minimaxai/minimax-m3.1-flash | timeout | 8 |
| amd-radeon/DeepSeek-V4.1-Flash | timeout | 7 |
| nvidia-2/minimaxai/minimax-m3.1-flash | server_error | 4 |
| nvidia/mistralai/mistral-large-4-1t-a52b | timeout | 2 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | UND_ERR_CONNECT_TIMEOUT | 98 |
| GLM-5.3-Flash | ECONNRESET | 18 |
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
| rate_limit | DeepSeek-V4-Flash | 392 |
| rate_limit | DeepSeek-V4.1-Flash | 217 |
| timeout | DeepSeek-V4-Flash | 21 |
| unknown | DeepSeek-V4-Flash | 21 |
| timeout | Gemma-4-31B-IT | 21 |
| timeout | GLM-5.3-Flash | 9 |
| rate_limit | Gemma-4-31B-IT | 4 |
| timeout | DeepSeek-V4.1-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 965 |
| rate_limit | 830 |
| timeout | 53 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 737 | 737 | 0 | 100.0% |
| DeepSeek-V4-Flash | 434 | 0 | 434 | 0.0% |
| DeepSeek-V4.1-Flash | 218 | 0 | 218 | 0.0% |
| GLM-5.3-Flash | 216 | 207 | 9 | 95.8% |
| Gemma-4-31B-IT | 25 | 0 | 25 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 1196 |
| cron-nested | 652 |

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
| 21:00 | 40 | 53 | 0 | 0 |
| 22:00 | 18 | 26 | 0 | 0 |
| 23:00 | 3 | 6 | 0 | 0 |
