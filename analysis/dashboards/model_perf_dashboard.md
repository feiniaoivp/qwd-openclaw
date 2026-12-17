# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-17 23:30:43
追踪日期: 2026-12-17

## 📊 openclaw-2026-12-17.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 1375 |
| 成功 | 688 |
| 失败 | 687 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **50.0%** |
| 错误事件 | 799 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | rate_limit | 223 |
| amd-radeon/DeepSeek-V4.1-Flash | rate_limit | 191 |
| amd-direct/GLM-5.3-Flash | timeout | 72 |
| amd-direct/DeepSeek-V4.1-Flash | rate_limit | 21 |
| amd-direct/GLM-5.3-Flash | rate_limit | 16 |
| nvidia/nvidia/nemotron-3-ultra-550b-a55b | timeout | 2 |
| amd-radeon/GLM-5.3-Flash | timeout | 1 |
| nvidia/z-ai/glm-5.3-flash | timeout | 1 |
| amd-direct/DeepSeek-V4.1-Flash | timeout | 1 |
| nvidia/nvidia/nemotron-3-ultra-550b-a55b | ? | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

| model | causeCode | 次数 |
|---|---|---|
| GLM-5.3-Flash | UND_ERR_CONNECT_TIMEOUT | 41 |
| GLM-5.3-Flash | ECONNRESET | 29 |
| DeepSeek-V4-Flash | UND_ERR_CONNECT_TIMEOUT | 2 |
| DeepSeek-V4.1-Flash | UND_ERR_CONNECT_TIMEOUT | 2 |
| DeepSeek-V4-Flash | ECONNRESET | 1 |

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| rate_limit | DeepSeek-V4-Flash | 272 |
| rate_limit | DeepSeek-V4.1-Flash | 192 |
| rate_limit | GLM-5.3-Flash | 8 |
| unknown | DeepSeek-V4-Flash | 7 |
| timeout | GLM-5.3-Flash | 6 |
| timeout | DeepSeek-V4-Flash | 5 |
| timeout | Gemma-4-31B-IT | 5 |
| unknown | Gemma-4-31B-IT | 1 |
| timeout | DeepSeek-V4.1-Flash | 1 |
| rate_limit | Gemma-4-31B-IT | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 696 |
| rate_limit | 662 |
| timeout | 17 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 514 | 514 | 0 | 100.0% |
| DeepSeek-V4-Flash | 284 | 0 | 284 | 0.0% |
| DeepSeek-V4.1-Flash | 194 | 1 | 193 | 0.5% |
| GLM-5.3-Flash | 187 | 173 | 14 | 92.5% |
| Gemma-4-31B-IT | 7 | 0 | 7 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 809 |
| cron-nested | 562 |
| main | 4 |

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
| 22:00 | 41 | 57 | 0 | 0 |
| 23:00 | 0 | 12 | 0 | 0 |
