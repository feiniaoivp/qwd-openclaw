# 审计：`fe41531` data-lake 滞后修复 — 可探讨方面

结论先行：**根因定位正确、假成功已堵、数据已补（1771/1771 fresh）。** 但有两处判定逻辑经**实测**发现站不住，一处是**误报**（假成功其实没发生在本时段），一处是**漏修**（同族危险仍在 rebuild 分支）。逐条展开。

---

## 🔴 待办：审计核实的根因与 `fe41531` 说法不符

### ① 修正「11-28 凌晨会话异常」这一事故时间线（实证）
我上一轮报的根因是「11-28 凌晨 fill_universe_csv 会话异常 → 170 只停在 11-27」。**这经不起 log 核对**：

- `data/stock_data/*.csv` 的 **mtime 全是 Nov 28 06:04-06:05**（含 600030 等 fresh 股）→ 它们**最后一次写入是 11-28 06:05**，不是 11-30/12-01。
- `data_lake_incremental.log`（工作日 17:45 跑的 update_data_lake_incremental，写 `data/universe/daily/` 那套）显示 **11-30 之后连续「跳过: 数据未出」**，说明**周内数据湖根本没机会补 stock_data**。
- 真实缺失窗口 = **11-28(六) → 12-04(四) 共 5 个交易日**。这期间**唯一**会写 `data/stock_data/` 的写方只有 `fill_universe_csv`（周六 06:00 universe 周更），而 11-29/12-05 两个周六 session 都失败。
- 所以真实根因 = **fill_universe_csv 连续两个周六 session 失败 + noop 假成功吞掉 → 5 日滞后**。我上轮讲的「11-28 凌晨」那次是**误置时**（其实应该归因到 11-29 与 12-05 两次周六 run）。根因**机制**对（假成功吞失败），但**具体时段说错了**。

### ② 空行+`err_code=='0'` 判真停牌 — 实测可能永远不触发（逻辑软肋，但正负向都偏保守）
- `setattr` 实测：正常 success 与**错误符号**的 `error_code` 都是 `'0'` + `'success'`（baostock 把码放 body，query 层 `resultset.py:100 body_arr[0]` 才真正解析）。而 EOF/断连/未登录时 `send_msg` 是**抛异常**（`socketutil.py:67` 死循环 / 或返回残缺报文走 `except` → `print("接收数据异常")`），**query_history_k_data_plus 根本不会返回一个 err_code≠0 的 result**。
- 后果：**`elif df.empty:` 那个分支（本轮新加的 `failed[sym]="append查询失败..."`）几乎永远不会走到** —— 查询失败多半是**抛异常**被外层 `except Exception as e: failed[sym]=str(e)` 捕获（那才是真正兜住假成功的那行），而不是走我这个 `err_code!=0` 判断。**本次补跑日志里 `failed 88 只 err=10001001` 是 `rs.error_code` 确实返回了未登录码的情况**（session 被顶时 query 层真的给了码），证明错误码路径存在，但**EOF/断连型失败**不经过它。
- 方向性：我的补丁偏保守（失败多记 failed → 重试），**不会漏数据**，但**误报风险上升**（明明停牌/真空却被当失败记 failed，多一次无效重试）。可探讨点：**应该同时在 `except` 分支区分「停牌真空」vs「网络失败」**，而不是依赖 err_code。

### ③ 重试条件 `err_code not in ("0","",None) or err_code==""` — 短路恒真，是死代码
- `not rows and (err_code not in (...)) or err_code==""` → **只要 `err_code==""` 就无条件重试**；且 `err_code not in ("0","",None)` 在空行+err=0 时(真空)为 False、空行+err=非0时(失败)为 True。但第②条已证**空行+err≠0 几乎不会出现**。
- 更关键：**这是 `and`/`or` 混排，逻辑不干净**，`or err_code==""` 让整个条件在 err_code 为空时恒真。虽不至于错，但属于**可读性/健壮性债**，应改清晰。

---

## 🟡 可探讨（设计层面）

### ④ 假成功「只修了 append，没修 rebuild」——同族危险仍在
- rebuild 分支：`elif len(df) >= 100: 成功`；`else: failed[sym]="有效行不足"`。**rebuild 空行（<100 行）会直接记 failed，不会假成功** —— 所以 rebuild 本来就没有 noop 假成功问题，我上一轮「漏修 rebuild」的说法不成立。**这点我收回**。rebuild 的安全边界（`>=100` 才写）反而更保守。
- 但**两个分支判定标准不一致**：append 用「err_code==0 判成功」、rebuild 用「行数>=100 判成功」。既然 err_code 已修好能拿到，**统一语义**更好（都用 err_code + 行数双条件），避免 future me 在两套判定间迷茫。

### ⑤ 补跑用了「全量 1771 只重拉」——能跑对但低效
- 直接重跑整个 `fill_universe_csv`（726s，全 1771 只，仅 170 只需要补）。幂等所以没错，但**耗时 12 分钟、中途还会再顶 session**（88 只尾段 err=10001001）。
- 可探讨：**加 `--stale-only` 参数**（只拉 last_date < 目标日的），补数场景 5 分钟 → 30 秒，也避免长跑中途会话被顶。

### ⑥ 三个写方 / 两条数据目录，是根因能藏一周的结构性原因
- `data/stock_data/`（fill_universe_csv，周六写）与 `data/universe/daily/`（update_data_lake_incremental，周 17:45 写）是**两套独立数据湖**，freshness guard 只查前者。**周五收盘的行情，要等周六的 fill_universe 才落进 stock_data** —— 中间 5 个工作日如果周六 run 失败，就藏一周。这是「结构决定的滞后天然 ≥ 周间隙」，可探讨是否让 freshness guard 的**期望日期按「最近一次成功写入方」而非自然日**算，或让周内 17:45 的 incremental 顺带写 stock_data。

---

## ✅ 验证结论（确实做对了的部分）
- **假成功已堵**：失败不再静默当停牌，且 10001001 已实测走失败路径（补跑日志 88 只正是被新代码记录）。
- **数据全补**：1771/1771 全 fresh 至 12-04，36 关注池 0 滞后，`last-date 分布=100% 12-04`。
- **备份链**：改前 `.bak.20261205` 在，可回滚。
- **skill 已更新**：stock-data-lake-incremental 吸收「空 append + err≠0 = 失败记重试」。

---

## 建议的后续（按优先级）
1. **修②③**：把重试/失败判定改成「err_code 为空 或 err_code 非 0/"" → 失败」的干净写法；并在 `except` 分支补「真空 vs 网络失败」区分（配合停牌判断）。
2. **加 `--stale-only`**：补数不重拉全量。
3. **定夺⑥**：是否让周内 incremental 顺带写 stock_data，消除「周六单点」结构滞后。

要不要我现在把 1、2 落地？

---
## ✅ 已落实（commit 9b89b38，用户批准 2026-12-05）
- ② 干净失败判定：新增 `_err_failed()`（err_code 非空非'0' = 失败），替换原来短路恒真的 `err_code not in (...) or err_code==""` 死代码；append-noop/重试统一走它。
- ③ 重试条件收敛：`if not rows and _err_failed(err_code)` → 等 2s 重试一次；EOF/断连型失败仍由外层 `except` 记 failed（原样保留，正确兜底）。
- ⑤ `--stale-only` + `--as-of`：
  - `--stale-only` 新鲜度目标 = **最近交易日**（`_last_trade_day()`），非 `as_of`——修掉了「周末/周一上午把已 fresh 到周五的数据误当滞后」的 bug（dry-run：fresh_target=12-04 时 todo=0，不再重拉 1771 只）。
  - `--as-of` 可覆盖 `l2.as_of`，补数/回填场景用。
- 验证：`_err_failed` 契约 7 例全 PASS；`--stale-only` dry-run 正确排除已 fresh 票；syntax/import OK；`silent_except_guard` 无新增违规（watch10_nav_eod.py 为存量项，非本修复引入）。
- 备份：`scripts/fill_universe_csv.py.bak.20261205-audit`。

---
## 🟡 深究结论：audit ⑥ 结构性双湖 —— 守卫对象与实际消费路径错位（真问题，非仅"能藏一周"）

深挖后确认这不是单纯的"周六单点写方"，而是**守卫监控的湖 ≠ 关键消费者实际用的湖**：

### 两个湖、两套写方、两套消费者
| | `data/universe/daily/` (840) | `data/stock_data/` (1771) |
|---|---|---|
| 写方 | weekday 17:45 incremental | Sat 06:00 fill_universe_csv |
| 新鲜度 | 每日跟进，可靠 | 周六单点，失败即整周滞后 |
| 关键消费者(36关注池) | **close_scan_v2 / adaptive_dual / signal_scoring(优先) / daily_push / service** | signal_scoring(兑底) / alpha_beta_attr / factor_valuation / run_full_backtest / market_breadth_scan |
| freshness guard 监控 | ❌ 不监控 | ✅ 只监控这里 |

### 关键事实
- **`signal_scoring.py` 双源合并：`universe/daily` 优先，`stock_data` 兑底**（第72行注释原文）。`close_scan_v2`、`adaptive_dual` 同样优先读 `universe/daily`。
- **本周内 3 只"滞后"股在 `universe/daily` 里一直是 fresh 到 12-04**（weekday 17:45 已跟进）。
- **所以 alarm 报"5日滞后"时，消费 36 关注池的实际关键路径数据一直是新鲜的**——`stock_data` 的滞后只影响 alpha/factor/backtest 那套 universe 级 pipeline（它们本就是周六周更，滞后到周六才需修，非盘中关键）。

### 结构性结论
freshness guard **监控错了湖**：它盯的是 Sat 单点写方的 `stock_data`，而 36 关注池的**盘中关键消费者全读 `universe/daily`**（weekday 可靠）。这导致：
1. `stock_data` 周六失败 → 周一 07:00 alarm 报 5 日滞后（**真实但非关键**：关键路径数据 fresh）；
2. 真正该监控的 `universe/daily` 反而没被 freshness guard 覆盖。

### 修复建议（供拍板，未动）
- **方案A（推荐，语义对齐）**：freshness guard 改为**双湖都查**——`universe/daily` 按 weekday 17:45 期望（今日 fresh），`stock_data` 按 Sat 期望（周六 fresh）。alarm 降噪：`stock_data` 滞后若 `universe/daily` 已 fresh，降为 WARN 而非 ERROR。
- **方案B（消除单点）**：weekday incremental 顺带写 `stock_data`（复用 fill_universe 的 append 逻辑），消除"周六单点写方=整周滞后"的根因。代价：stock_data 是 1771 只全量，weekday 只关注 36 关注池，需加"只写关注池"的开关。
- **方案C（最小）**：guard 期望日期对 `stock_data` 从"最近交易日"改"最近周六"（写方实际运行日），消除周末误报但掩盖真滞后。

**本轮已落地**：`fill_universe_csv` 修复（假成功→显式 failed + `--stale-only`/`--as-of`）已消除"周六失败静默滞后"的直接根因；`stock_data` 1771 已全部 fresh 至 12-04。结构性双湖错位（方案A/B/C）留待拍板。

---
## ✅ 方案A 已落实（commit 25dc8bd，用户批准 2026-12-05 09:0x）
- `data_lake_freshness_guard.py` 改双湖检查：返回 (errors, warnings)。
  - universe/daily（weekday 17:45 写、36关注池关键消费者读）缺失/滞后 → **ERROR** (exit 1)
  - stock_data（Sat 06:00 单点写、兑底）单湖滞后但 universe/daily fresh → **WARN** (exit 0 降噪)
- 验证：当前双湖 fresh → 全绿 exit 0；模拟"stock_data 滞后5交易日 + universe/daily fresh" → WARN exit 0（不再是 ERROR）；lag 判定 5/0 交易日 SSOT 正确。
- 效果：本次 07:00 触发 alarm 的场景（stock_data 周六失败但 universe/daily fresh）今后不再误报 ERROR，仅 WARN。
- cron：data-freshness-guard 3383e83d 每日 07:00，enabled，最近 ok 73s，delivery none。
