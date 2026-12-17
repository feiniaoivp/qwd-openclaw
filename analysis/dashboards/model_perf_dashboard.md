# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-17 22:30:43
追踪日期: 2026-12-17

## 📊 openclaw-2026-12-17.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 1319 |
| 成功 | 673 |
| 失败 | 646 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **51.0%** |
| 错误事件 | 744 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | rate_limit | 216 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 184 |
| amd-direct/GLM-5.3-Flash | timeout | 68 |
| amd-direct/DeepSeek-V4.1-Flash | rate_limit | 17 |
| amd-direct/GLM-5.3-Flash | rate_limit | 10 |
| nvidia/nvidia/nemotron-3-ultra-550b-a55b | timeout | 2 |
| amd-radeon/GLM-5.3-Flash | timeout | 1 |
| nvidia/z-ai/glm-5.3-flash | timeout | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | UND_ERR_CONNECT_TIMEOUT | 37 |
| GLM-5.3-Flash | ECONNRESET | 29 |
| DeepSeek-V4-Flash | UND_ERR_CONNECT_TIMEOUT | 2 |
| DeepSeek-V4-Flash | ECONNRESET | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| rate_limit | DeepSeek-V4-Flash | 256 |
| rate_limit | DeepSeek-V4.1-Flash | 183 |
| unknown | DeepSeek-V4-Flash | 7 |
| timeout | GLM-5.3-Flash | 6 |
| timeout | DeepSeek-V4-Flash | 5 |
| timeout | Gemma-4-31B-IT | 5 |
| unknown | Gemma-4-31B-IT | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 681 |
| rate_limit | 622 |
| timeout | 16 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 501 | 501 | 0 | 100.0% |
| DeepSeek-V4-Flash | 268 | 0 | 268 | 0.0% |
| DeepSeek-V4.1-Flash | 183 | 0 | 183 | 0.0% |
| GLM-5.3-Flash | 178 | 172 | 6 | 96.6% |
| Gemma-4-31B-IT | 6 | 0 | 6 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 775 |
| cron-nested | 544 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 05:00 | 84 | 9 | 0 | 0 |
| 06:00 | 163 | 3 | 0 | 0 |
| 07:00 | 21 | 0 | 0 | 0 |
| 16:00 | 28 | 60 | 0 | 0 |
| 17:00 | 33 | 70 | 0 | 0 |
| 18:00 | 36 | 74 | 0 | 0 |
| 19:00 | 41 | 84 | 0 | 0 |
| 20:00 | 124 | 170 | 0 | 0 |
| 21:00 | 117 | 148 | 0 | 0 |
| 22:00 | 26 | 28 | 0 | 0 |
