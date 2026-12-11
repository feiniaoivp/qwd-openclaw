"""检索语料。用法: python search.py "关键词" [--kind ta|filing|news|policy|knowledge] [--ticker 600519] [--since 2026-12-01] [--limit 8] [--full]
中文关键词>=3字走FTS5全文，<3字退化为标题LIKE。只给 --ticker/--kind 不给关键词则返回最新文档。"""

import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import argparse
from common import *

ap = argparse.ArgumentParser()
ap.add_argument("q", nargs="?", default="")
ap.add_argument("--kind"); ap.add_argument("--ticker"); ap.add_argument("--since")
ap.add_argument("--limit", type=int, default=8); ap.add_argument("--full", action="store_true")
a = ap.parse_args()

cols = "d.id,d.kind,d.ticker,d.title,d.published_at,d.as_of,d.source,d.source_level,d.path"
conds, params = [], []
if a.q and len(a.q) >= 3:
    frm = "docs_fts f JOIN docs d ON d.id=f.id"
    conds.append("docs_fts MATCH ?"); params.append('"' + a.q.replace('"', "") + '"')
else:
    frm = "docs d"
    if a.q: conds.append("d.title LIKE ?"); params.append(f"%{a.q}%")
for col, v, op in (("d.kind", a.kind, "="), ("d.ticker", a.ticker, "="), ("d.published_at", a.since, ">=")):
    if v: conds.append(f"{col}{op}?"); params.append(v)
sql = f"SELECT {cols} FROM {frm}" + (" WHERE " + " AND ".join(conds) if conds else "") + \
      " ORDER BY d.published_at DESC LIMIT ?"
rows = db().execute(sql, params + [a.limit]).fetchall()
if not rows:
    print("无结果")
for r in rows:
    print(f"[{r[1]}] {r[3]} | {r[4]} | 来源:{r[6]}({r[7]}) | {r[8]}")
    if a.full:
        print(open(r[8], encoding="utf-8").read(), "\n" + "=" * 40)
