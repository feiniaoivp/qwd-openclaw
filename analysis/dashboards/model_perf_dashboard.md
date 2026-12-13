# Model Performance Dashboard — amd-direct

更新时间: 2026-12-13 08:30:37
追踪日期: 2026-12-13

## 📊 openclaw-2026-12-13.log

| 指标 | 数值 |
|---|---|
| 总决策数 | 93 |
| 成功 | 78 |
| 失败 | 15 |
| 调用方取消（不计分母） | 0 |
| **成功率** | **83.9%** |
| 错误事件 | 60 |

### 上游真实失败（主模型侧 embedded_run_agent_end，含被 fallback 兜底吸收的）

| provider/model | 原因 | 次数 |
|---|---|---|
| nvidia/deepseek-ai/deepseek-v4.1-flash | timeout | 422 |
| amd-direct/DeepSeek-V4-Flash | timeout | 34 |
| amd-radeon/DeepSeek-V4-Flash | timeout | 30 |
| amd-radeon/GLM-5.3-Flash | timeout | 4 |
| nvidia/z-ai/glm-5.3-flash | timeout | 4 |
| amd-radeon/DeepSeek-V4-Flash | rate_limit | 3 |
| amd-radeon/DeepSeek-V4-Flash | ? | 2 |
| amd-direct/Gemma-4-31B-IT | context_overflow | 1 |
| nvidia-2/nemotron-3.5-lightning-30b-a3b | model_not_found | 1 |
| nvidia-2/nemotron-3.5-super-vl-120b-a12b | model_not_found | 1 |

### 失败原因分布

| 原因 | 次数 |
|---|---|
| ? | 78 |
| timeout | 14 |
| unknown | 1 |

### 模型调用分布

| 模型 | 调用次数 | 成功 | 失败 | 成功率 |
|---|---|---|---|---|
| deepseek-ai/deepseek-v4.1-flash | 58 | 58 | 0 | 100.0% |
| GLM-5.3-Flash | 20 | 20 | 0 | 100.0% |
| DeepSeek-V4-Flash | 9 | 0 | 9 | 0.0% |
| Gemma-4-31B-IT | 6 | 0 | 6 | 0.0% |

### Lane 分布

| Lane | 次数 |
|---|---|
| cron-nested | 59 |
| ? | 33 |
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
| 08:00 | 5 | 0 | 0 | 0 |
