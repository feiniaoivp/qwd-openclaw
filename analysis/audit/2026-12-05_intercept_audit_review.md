# 2026-12-05 拦截效能审计接入 — 独立审计记录

## 审计范围
P4-a 拦截快照 + 第一版拦截效能分析脚本 + 周流水线接线（2026-12-05 会话产物）。

## 发现并已修复的缺陷

### P0（已修复）：流水线接线路径错误 — 接入即静默失败
- `weekly_full_pipeline.py` 步骤 `0_audit` 原写 `run_script("../audit/intercept_performance.py")`。
- `run_script` 以 `ANALYSIS_DIR` 拼路径 → 解析为 `workspace/audit/…`（不存在，那里只有 trades_audit.jsonl）。
- 实测复现：`can't open file .../analysis/../audit/intercept_performance.py`，returncode=2。
- 因 run_script 捕获超时/异常返回 success=False + warn-only，周六流水线会**每周静默报红**，审计从未真正跑过。
- **修正**：`audit/intercept_performance.py`（去 `../`）+ 注释说明路径基准。修复后实测 returncode=0。

### P1（已修复）：交易日历拉取失败崩溃
- `get_future_return` 原直接 `all_days.index(...)`，`get_trading_days()` 失败返回 `None` 时 AttributeError。
- 实测复现（monkeypatch None）：AttributeError 崩溃。
- **修正**：加 `if not all_days` 守卫 → 可见告警 + 返回 (None, None) 降级，不崩。

### P2（已确认既有）：非阻断语义与审计定位的张力
- 步骤接入为 warn-only（成功失败都不阻断流水线）。对审计类产物合理，但配合 P0 路径错误就是静默失败温床。
- 现路径已实测修复，接受现状；建议未来门禁类步骤做「产物存在性」验收而非只看 returncode。

### P3（已修复）：测试 mock 残留生产目录
- 验证用 `2026-11-10.json` mock 曾留在 `data/runtime/plan_conflicts/`，与真实拦截记录混放。
- 已 `trash` 移除；生产目录恢复为 `2026-12-05.json`（真实拦截）+ .bak。

## 验证通过项（E2E）
- 生产者/消费者字段契约：auto_executor 落盘字段与消费者读取字段（symbol/action/intercept_price/intercept_date 注入）完全对齐，无缺口。
- `_act_plan` 语义：来自 `intent.get("action")`（意向方向），拦截记录方向正确，is_correct 判定（买入拦+跌=避坑 / 卖出拦+涨=避坑）语义正确。
- T+5 计算：2026-11-10（周二，真实交易日）→ 2026-11-17，与手动交易日历复算一致。
- 脏数据容错：缺 `intercept_price` 记录跳过不崩，returncode=0。
- CSV 列名契约：`data/stock_data/002335.csv` 含 date/close 列，读取正常。
- git 自证：`analysis/weekly_full_pipeline.py`（+9 行接线）、`analysis/audit/intercept_performance.py`（新文件）均已落盘。

## 已知局限（未修，留观）
1. 每条 conflict 独立调 `get_trading_days()`（逐条网络拉日历）——样本量小时无感，量大后应提到模块级缓存一次。
2. `is_correct` 用「拦截价→T+5收盘」单点收益，未计滑点/隔夜跳空；样本积累后可加 horizon=10/20 对比。
3. 审计输出仅控制台，未入周报 brief（`build_brief` 未消费 `results["intercept_audit"]`）——待样本积累后接入简报第五节。

---

## v2 深究落实（同日 10:05，用户批准后）

### 落实项
1. **周报简报接入（原留观项 1）**：`build_brief` 新增第七节「拦截效能审计」，消费 `audit_<date>.json`；两场景 E2E 通过（有样本 → 输出避坑率/平均走势/错失明细；无样本 → 显式报「暂无可回溯样本，属正常」）。
2. **交易日历模块级缓存（原留观项 2）**：v2 `_get_trading_days_cached()`，每进程只拉一次网络；行情 CSV 同票多 horizon 也只读一次（`_CLOSE_CACHE`）。
3. **多周期 T+5/10/20（原留观项 3）**：区分短线噪声与中线判断；horizon 超出日历尾部时拒绝出数（防半截收益污染口径，ERR-20261205-HorizonCalendarTruncation）。
4. **产物落盘**：`audit_<date>.json`（summary + rows 全量），供 brief 与未来手工分析消费。

### v2 验证
- mock T+5 -3.08% 与 v1 复算一致；T+10 -6.54% 正常回溯；T+20（12-08 才到期）正确拒绝。
- 脏数据（缺 price/旧格式）跳过不崩；`.bak`/`audit_` 文件不再被误读为冲突日志。
- 流水线同构调用 returncode=0；语法编译通过。

### 新增缺陷账
- ERR-20261205-HorizonCalendarTruncation（stats.horizon-calendar-truncation）。
