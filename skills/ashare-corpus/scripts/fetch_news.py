"""行业/宏观/政策语料：财联社电报(经AKShare) + 可选政策RSS(corpus/policy_feeds.json)。
用法: python fetch_news.py [--policy]
policy_feeds.json 格式: {"国务院政策": "https://...rss", ...}，由你确认来源后自行填写。"""

import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import argparse
from common import *

POLICY_KW = ["国务院", "证监会", "央行", "人民银行", "降准", "降息", "LPR", "发改委", "财政部", "工信部",
             "国资委", "金融监管", "政治局", "中央经济工作会议", "关税", "印花税", "新规", "意见稿"]


def tags(text, wl):
    t = []
    for w in wl:
        if w["name"] and w["name"] in text or w["code"] in text: t.append(f"个股:{w['code']}")
        if w["industry"] and w["industry"] in text: t.append(f"行业:{w['industry']}")
    if any(k in text for k in POLICY_KW): t.append("政策")
    return sorted(set(t))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--policy", action="store_true")
    a = ap.parse_args()
    con, wl, n = db(), watchlist(), 0
    import akshare as ak
    try:
        df = ak.stock_info_global_cls(symbol="全部")
        for r in df.itertuples(index=False):
            title, content, d, tm = str(r[0]), str(r[1]), str(r[2]), str(r[3])
            pub = f"{d} {tm}"; text = title + content
            tg = tags(text, wl)
            tick = next((x.split(":")[1] for x in tg if x.startswith("个股")), "")
            body = f"# {title}\n\n- 发布时间: {pub}\n- 标签: {', '.join(tg) or '无'}\n\n{content}\n"
            save_doc(con, f"news:{sha(title, pub)}", "news", title or content[:30], body, ticker=tick,
                     published_at=pub, as_of=pub, source="财联社电报", source_level="media")
            n += 1
    except Exception as e:
        print("财联社抓取失败:", e)
    if a.policy and (ROOT / "policy_feeds.json").exists():
        import feedparser
        for name, url in json.loads((ROOT / "policy_feeds.json").read_text()).items():
            for e in feedparser.parse(url).entries[:50]:
                pub = e.get("published", ""); title = e.get("title", "")
                body = f"# {title}\n\n- 来源: {name}\n- 发布时间: {pub}\n- 原文: {e.get('link','')}\n\n{e.get('summary','')}\n"
                save_doc(con, f"policy:{sha(e.get('link', title))}", "policy", title, body, published_at=pub,
                         as_of=pub, source=name, source_level="official", url=e.get("link", ""))
                n += 1
    con.commit(); print(f"新闻/政策入库 {n} 条")


if __name__ == "__main__":
    import json
    main()
