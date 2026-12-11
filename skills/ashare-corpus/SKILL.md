---
name: ashare-corpus
description: A股投资分析语料库的建设与检索。自动抓取个股公告、财经新闻、政策，为自选股生成日/周/月多周期技术指标快照(MA/MACD/RSI/KDJ/BOLL/ATR/量比及信号)，并对技术信号做历史回测统计(胜率/收益/基准对比)，统一入本地库。当用户提到"更新语料""技术分析""某只股票技术面""周线月线""信号胜率/回测""查公告/政策/新闻""自选股"时使用。
---

# ashare-corpus

语料目录由环境变量 `CORPUS_DIR` 指定(默认 `~/corpus`)。所有脚本在 `scripts/` 下，依赖: `pip install akshare pandas numpy feedparser`。

## 一次性初始化
`python scripts/setup.py` —— 建库、生成 `watchlist.md` 模板、导入技术指标手册(references/)。

## 自选股
`~/corpus/watchlist.md`，每行 `代码 名称 行业`。用户提到想关注某只股票/行业时，把它追加到此文件(追加前先读，避免重复)。

## 抓取(通常由 cron 触发，也可手动)
- 技术快照(日/周/月): `python scripts/fetch_ta.py`（仅交易日；`--codes 600519` 指定个股；`--force` 强制）。会拉取约8年前复权日K并缓存，周/月线由日K本地合成。
- 信号回测统计: `python scripts/backtest.py`（建议每周一次，如周六；`--tf D,W,M` `--cost-bps 15` `--refresh` `--no-combo`）。结果写入库表 signal_stats，并生成 kind=backtest 的报告：每股一份、自选股池汇总(`backtest:POOL`)、按行业汇总(`backtest:IND:行业名`，同行业≥2只才生成，行业取自 watchlist.md 第3列)。另含「日线事件 × 周/月线背景」组合统计。之后的技术快照会自动附上当日触发信号及组合的历史统计(本股/同行业/样本池)。注意：加 `--codes` 只更新个股，不会更新池和行业汇总。
- 个股公告: `python scripts/fetch_filings.py`（按水位增量）
- 新闻/政策: `python scripts/fetch_news.py [--policy]`

cron 是无状态的：不要依赖会话记忆，进度全部在 `state.json`；所有脚本幂等，可重复运行。

## 检索与分析
`python scripts/search.py "关键词" [--kind ta|filing|news|policy|knowledge] [--ticker 代码] [--since 日期] [--full]`

分析某只股票的标准流程：
1. `search.py --ticker X --kind ta --full --limit 1` 取最新多周期技术快照
2. `search.py --kind knowledge "指标"` 读技术指标手册，核对口径
3. `search.py --ticker X --kind filing --since <近30天>` 与 `--kind news` 取基本面/消息面
4. 需要信号历史表现时: `search.py --ticker X --kind backtest --full`；行业汇总 `search.py 白酒 --kind backtest --full`；样本池 `search.py 自选股池 --kind backtest --full`
5. 综合输出

## 输出规则
- 必须写明数据截止日 `as_of`；若 as_of 不是最近交易日，要提示数据可能过期。
- 技术指标只描述状态和已触发信号，不预测价格，不给确定性买卖建议；说明指标滞后性。
- 结论要指向具体文档(标题+来源+时间)；来源可信度 official > media > derived。
- 技术面与公告/政策/新闻冲突时，如实呈现冲突，不要选择性引用。
- 语料中查不到的内容明确说"语料库中没有"，不要用记忆补数字。
- 本技能只做只读的数据抓取与分析，不涉及任何下单或账户操作。

## 使用回测统计的规则
- 引用胜率时必须同时给出样本量 n、同期基准胜率、置信区间，并说明持有期和成本假设；n<30 要明确说样本不足。
- 优先看"相对基准的超额"和"近30%时段是否一致、本股与样本池是否一致"，不要把单个★当作有效信号。
- 周线/月线若标注"尚未走完"，必须提示信号可能变化。
- 回测是历史描述，不是概率预测；不要把胜率说成"上涨概率"。
- 组合统计(如「周线偏多 + MACD金叉」)的基准是该背景下的全部日线，比较时看相对背景基准的超额；不要拿它和无条件基准比。
- 背景取"上一根已走完的周/月线"，周五当天也用上一周，这是刻意保守的无前视口径；引用时要如实说明。
- 本股、同行业、样本池三层结果不一致时，原样呈现分歧，并说明样本量差异；同行业个股走势相关，合并样本的置信区间偏乐观。
- 组合数量多(18信号×6背景×2持有期)，多重检验问题更严重，单个★不能当结论。
