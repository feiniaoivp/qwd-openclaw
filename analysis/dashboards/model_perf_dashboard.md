# Model Performance Dashboard — amd-direct（含 amd-radeon 别名）

更新时间: 2026-12-20 07:30:39
追踪日期: 2026-12-20

## 📊 openclaw-2026-12-20.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 1 |
| 成功 | 1 |
| 失败 | 0 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **100.0%** |
| 错误事件 | 4 |

### 上游真实失败 — 当日累计（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

> ⚠️ 本表为**当日原始日志累计值**：同一故障每小时 tick 都会重新扫整份日志，
> 数字不随小时重置，请勿当作「当前仍在持续」。判断当前状态看下方 hourly 趋势与本次 tick 增量。

| provider/model | 原因 | 次数 |
|---|---|---|
| amd-direct/DeepSeek-V4.1-Flash | rate_limit | 4 |
| nvidia/z-ai/glm-5.3-flash | timeout | 1 |

### Transport 层失败（连接被掐/断开，区别于上游 5s 无响应 timeout）

（无 transport 失败）

### 失败明细（原因 × 模型，fallback 决策侧）

（无失败明细）

### 失败原因分布

| 原因 | 次数 |
|---|---|
| unknown | 1 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| GLM-5.3-Flash | 1 | 1 | 0 | 100.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| cron-nested | 1 |

### 按小时趋势

| 小时 | 成功 | 失败 | 取消 | 其他 |
|---|---|---|---|---|
| 00:00 | 1 | 0 | 0 | 0 |
