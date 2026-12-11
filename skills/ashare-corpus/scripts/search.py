"""检索语料。用法: python search.py "关键词" [--kind ta|filing|news|policy|knowledge] [--ticker 600519] [--since 2026-12-01] [--tier T1] [--limit 8] [--full]
多词空格分隔；>=3字走FTS5，<3字走LIKE（trigram 对短词不生效）。只给 --ticker/--kind 不给关键词则返回最新文档。"""

import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import argparse
from common import *

ap = argparse.ArgumentParser()
ap.add_argument("q", nargs="?", default="")
ap.add_argument("--kind"); ap.add_argument("--ticker"); ap.add_argument("--since"); ap.add_argument("--tier")
ap.add_argument("--limit", type=int, default=8); ap.add_argument("--full", action="store_true")
a = ap.parse_args()

rows = search_docs(db(), a.q, kind=a.kind, ticker=a.ticker, since=a.since, tier=a.tier, limit=a.limit)
if not rows:
    print("无结果")
for r in rows:
    print(f"[{r[1]}] {r[3]} | {r[4]} | 来源:{r[6]}({r[7]}/{r[8]}) | {r[9]}")
    if a.full:
        print(open(r[9], encoding="utf-8").read(), "\n" + "=" * 40)
