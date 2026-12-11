---
name: ashare-corpus
description: A股投资分析语料库的建设与检索。自动抓取个股公告、财经新闻、政策，并为自选股生成技术指标快照(MA/MACD/RSI/KDJ/BOLL/ATR/量比及信号)，统一入本地库。当用户提到"更新语料""技术分析""某只股票技术面""查公告/政策/新闻""自选股"时使用。
---

# ashare-corpus

语料目录由环境变量 `CORPUS_DIR` 指定(默认 `~/corpus`)。所有脚本在 `scripts/` 下，依赖: `pip install akshare pandas numpy feedparser`。

## 一次性初始化
`python scripts/setup.py` —— 建库、生成 `watchlist.md` 模板、导入技术指标手册(references/)。

## 自选股
`~/corpus/watchlist.md`，每行 `代码 名称 行业`。用户提到想关注某只股票/行业时，把它追加到此文件(追加前先读，避免重复)。

## 抓取(通常由 cron 触发，也可手动)
- 技术快照: `python scripts/fetch_ta.py`（仅交易日；`--codes 600519` 指定个股；`--force` 强制）
- 个股公告: `python scripts/fetch_filings.py`（按水位增量）
- 新闻/政策: `python scripts/fetch_news.py [--policy]`

cron 是无状态的：不要依赖会话记忆，进度全部在 `state.json`；所有脚本幂等，可重复运行。

## 检索与分析
`python scripts/search.py "关键词" [--kind ta|filing|news|policy|knowledge] [--ticker 代码] [--since 日期] [--full]`

分析某只股票的标准流程：
1. `search.py --ticker X --kind ta --full --limit 1` 取最新技术快照
2. `search.py --kind knowledge "指标"` 读技术指标手册，核对口径
3. `search.py --ticker X --kind filing --since <近30天>` 与 `--kind news` 取基本面/消息面
4. 综合输出

## 输出规则
- 必须写明数据截止日 `as_of`；若 as_of 不是最近交易日，要提示数据可能过期。
- 技术指标只描述状态和已触发信号，不预测价格，不给确定性买卖建议；说明指标滞后性。
- 结论要指向具体文档(标题+来源+时间)；来源可信度 official > media > derived。
- 技术面与公告/政策/新闻冲突时，如实呈现冲突，不要选择性引用。
- 语料中查不到的内容明确说"语料库中没有"，不要用记忆补数字。
- 本技能只做只读的数据抓取与分析，不涉及任何下单或账户操作。
