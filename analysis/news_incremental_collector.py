#!/usr/bin/env python3
"""
盘中增量新闻采集器 (News Incremental Collector)
================================================
解决 news_announcement_watcher.py 盘中空转问题。
逻辑：
1. 每 15 分钟触发一次轻量级抓取（个股新闻 + 宏观快讯 + 公告）。
2. 仅将结果以 JSONL (JSON Lines) 格式追加到 data/news/raw/{date}_incremental.jsonl。
3. watcher 脚本通过扫描该文件实现秒级推送。

运行方式：
  python3 analysis/news_incremental_collector.py
"""
import os
import sys
import json
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
sys.path.insert(0, WORKSPACE)

from analysis.data_layer.router import get_router
from analysis.fib_extension_scan import WATCHLIST

NEWS_DIR = os.path.join(WORKSPACE, "data", "news")
RAW_DIR = os.path.join(NEWS_DIR, "raw")
os.makedirs(RAW_DIR, exist_ok=True)

def main():
    today_str = datetime.now().strftime("%Y-%m-%d")
    # 采用 JSONL 格式，方便 watcher 增量读取且无需重写整个大文件
    incremental_path = os.path.join(RAW_DIR, f"{today_str}_incremental.jsonl")
    
    print(f"📡 盘中增量采集启动 ({today_str} {datetime.now().strftime('%H:%M:%S')})")
    
    try:
        router = get_router()
        stocks = sorted(WATCHLIST.items())
        
        # 1. 抓取宏观快讯
        macro_df = router.get_global_news()
        macro_data = []
        if macro_df is not None and not macro_df.empty:
            for _, row in macro_df.iterrows():
                macro_data.append({
                    "title": str(row.get("标题", "")),
                    "summary": str(row.get("摘要", "")),
                    "time": str(row.get("发布时间", "")),
                    "url": str(row.get("链接", "")),
                    "type": "macro"
                })

        # 2. 抓取关注股个股新闻
        stock_news = []
        for symbol, name in stocks:
            df = router.get_stock_news(symbol)
            if df is not None and not df.empty:
                for _, row in df.iterrows():
                    stock_news.append({
                        "symbol": symbol,
                        "name": name,
                        "title": str(row.get("新闻标题", "")),
                        "time": str(row.get("发布时间", "")),
                        "source": str(row.get("文章来源", "")),
                        "url": str(row.get("新闻链接", "")),
                        "type": "stock"
                    })

        # 3. 抓取公告
        notices_df = router.get_notices(datetime.now().strftime("%Y%m%d"))
        notices_data = []
        if notices_df is not None and not notices_df.empty:
            focus_codes = {s for s, _ in stocks}
            for _, row in notices_df.iterrows():
                code = str(row.get("代码", "")).strip()
                digit_code = "".join(ch for ch in code if ch.isdigit())
                if digit_code in focus_codes:
                    notices_data.append({
                        "symbol": digit_code,
                        "title": str(row.get("公告标题", "")),
                        "type": str(row.get("公告类型", "")),
                        "date": str(row.get("公告日期", "")),
                        "url": str(row.get("网址", "")),
                        "type": "notice"
                    })

        # 统一包装为一轮快照，追加到 JSONL
        snapshot = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "macro": macro_data,
            "notices": notices_data,
            "stock_news": stock_news
        }

        with open(incremental_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(snapshot, ensure_ascii=False) + "\n")
            
        print(f"✅ 增量数据已追加至 {incremental_path}")
        print(f"统计: 宏观 {len(macro_data)} | 公告 {len(notices_data)} | 个股新闻 {len(stock_news)}")

    except Exception as e:
        print(f"❌ 采集失败: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
