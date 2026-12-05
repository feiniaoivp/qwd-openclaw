# AUTO-EXECUTOR 与人工交易计划权责（P3，方案C分层混合）

> 落地：2026-12-05，用户批准方案C（默认自动执行 + 计划仅对禁买/禁卖硬拦截）
> 触发：2026-12-01 科华数据买入事件——计划「预算¥0禁买」未能取消 executor 排队信号

## 一、权责原则（方案C）

| 层 | 责任方 | 权限 |
|----|--------|------|
| **日常执行** | AUTO-EXECUTOR | 全自动消费排队信号，以次日开盘价成交 |
| **关键风控** | 人工交易计划 | 仅「禁买/禁卖」硬拦截（+例外授权）|
| **事后审计** | execution_audit | 标记计划外成交（P1）|
| **同步告警** | 日报 | surfce 计划冲突拦截（P2）|

**核心**：executor 是默认执行者，但人工计划对「禁买/禁卖」有最高否决权。两者不互相替代，而是**自动为主、风控人工兜底**。

## 二、硬拦截机制（P0 扩展为买卖对称）

### 配置：`data/plan_override_config.json`
```json
{
  "buy_block_keywords": ["禁买", "预算 ¥0"],
  "sell_block_keywords": ["禁卖", "禁止卖出"],
  "exception_section": "例外授权",
  "exception_regex": "[（(](\\d{6})[)）]"
}
```

### 判定逻辑（`auto_executor.py::_plan_blocks_signal`）
1. 读当日 `analysis/daily/{today}_trade_plan.md`
2. 计划含对应方向禁词（禁买→买入 / 禁卖→卖出）
3. 且标的不在「例外授权」段代码清单
4. → 返回 True（拦截），排队意向 CANCELLED

> ⚠️ 例外解析**只匹配「例外授权」段**，避免误把持仓/风险预案段代码当例外放行（对抗测试发现）。

## 三、三层防线（P0 + P1 + P2）

| 层 | 作用 | 时点 | 位置 |
|----|------|------|------|
| **P0** | 消费前拦截计划禁买/禁卖（防发生）| 事前 | auto_executor.py |
| **P1** | 执行审计标记计划外成交（已发生的可见）| 事后 | execution_audit.py |
| **P2** | 拦截冲突持久化 + 日报告警（发生即告警）| 同步 | plan_conflicts/ + portfolio_core.py |

## 四、配置变更规范
- `plan_override_config.json` **代码只读不写**，改配置 = 改 JSON 文件
- 新增禁词：追加到 buy/sell_block_keywords
- 改例外解析：exception_section / exception_regex
- 改后跑 `python3 analysis/auto_executor.py --selftest` 验证

## 五、已知边界
- 计划文件缺失 → 放行（与现状一致，不因计划缺失停摆）
- 例外授权段缺失 → 无例外，全部拦截
- 禁买只拦「买入」意向，禁卖只拦「卖出」意向（方向独立）