# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-15 05:30:39
追踪日期: 2026-12-15

## 📊 openclaw-2026-12-15.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 40 |
| 成功 | 38 |
| 失败 | 2 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **95.0%** |
| 错误事件 | 2 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| nvidia-2/mistralai/mistral-large-4-1t-a52b | timeout | 6 |
| amd-radeon/GLM-5.3-Flash | timeout | 5 |
| amd-radeon/GLM-5.3-Flash | server_error | 3 |
| nvidia/z-ai/glm-5.3-flash | timeout | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

（无 transport 失败）

### 失败明细（原因 × 模型，fallback 决策侧）

| 原因 | 模型 | 次数 |
|---|---|---|
| unknown | DeepSeek-V4-Flash | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 40 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| DeepSeek-V4-Flash | 1 | 0 | 1 | 0.0% |
| mistralai/mistral-large-4-1t-a52b | 1 | 1 | 0 | 100.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| ? | 40 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 04:00 | 16 | 0 | 0 | 0 |
| 05:00 | 22 | 2 | 0 | 0 |
