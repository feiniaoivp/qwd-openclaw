# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-16 06:35:33
追踪日期: 2026-12-16

## 📊 openclaw-2026-12-16.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 133 |
| 成功 | 121 |
| 失败 | 12 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **91.0%** |
| 错误事件 | 12 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-radeon/GLM-5.3-Flash | timeout | 6 |
| amd-radeon/GLM-5.3-Flash | server_error | 2 |
| amd-radeon/DeepSeek-V4-Flash | server_error | 1 |
| amd-radeon/DeepSeek-V4-Flash | timeout | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

（无 transport 失败）

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| unknown | DeepSeek-V4-Flash | 6 |
| timeout | DeepSeek-V4-Flash | 3 |
| rate_limit | DeepSeek-V4-Flash | 3 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 127 |
| timeout | 3 |
| rate_limit | 3 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| mistralai/mistral-large-4-1t-a52b | 121 | 121 | 0 | 100.0% |
| DeepSeek-V4-Flash | 12 | 0 | 12 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 133 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 04:00 | 51 | 4 | 0 | 0 |
| 05:00 | 70 | 8 | 0 | 0 |
