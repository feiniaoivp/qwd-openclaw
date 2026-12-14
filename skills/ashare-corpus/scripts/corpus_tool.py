#!/usr/bin/env python3
"""P2：agent 可调用的语料库工具统一入口。所有子命令输出 JSON 到 stdout，便于 agent 解析。
用法:
  python corpus_tool.py search "关键词" [--kind ta|filing|news|policy|backtest] [--ticker 600036]
        [--since 2026-12-01] [--tier T1] [--limit 8] [--full]
  python corpus_tool.py latest_ta <code>            # 最新多周期技术快照(全文)
  python corpus_tool.py backtest <code|POOL|行业名> # 信号回测统计(全文)
  python corpus_tool.py stats                       # 库内文档/信号统计概况
"""
import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import argparse, json
from common import db, watchlist, search_docs


def _rows_to_json(rows, full=False):
    out = []
    for r in rows:
        d = {"id": r[0], "kind": r[1], "ticker": r[2], "title": r[3],
             "published_at": r[4], "as_of": r[5], "source": r[6],
             "source_level": r[7], "source_tier": r[8], "path": r[9]}
        if full and r[9] and os.path.exists(r[9]):
            d["body"] = open(r[9], encoding="utf-8").read()
        out.append(d)
    return out


def cmd_search(a):
    rows = search_docs(db(), a.q, kind=a.kind, ticker=a.ticker, since=a.since,
                       tier=a.tier, limit=a.limit)
    print(json.dumps({"q": a.q, "count": len(rows), "results": _rows_to_json(rows, a.full)},
                     ensure_ascii=False, indent=1))


def cmd_latest_ta(a):
    rows = db().execute(
        "SELECT d.id,d.kind,d.ticker,d.title,d.published_at,d.as_of,d.source,d.source_level,d.source_tier,d.path "
        "FROM docs d WHERE d.kind='ta' AND d.ticker=? ORDER BY d.published_at DESC LIMIT 1",
        (a.code,)).fetchall()
    print(json.dumps({"code": a.code, "count": len(rows), "results": _rows_to_json(rows, True)},
                     ensure_ascii=False, indent=1))


def cmd_backtest(a):
    key = a.key
    if key.isdigit():
        wid = f"backtest:{key}"
    elif key == "POOL":
        wid = "backtest:POOL"
    else:
        wid = f"backtest:IND:{key}"
    row = db().execute(
        "SELECT d.id,d.kind,d.ticker,d.title,d.published_at,d.as_of,d.source,d.source_level,d.source_tier,d.path "
        "FROM docs d WHERE d.id=?", (wid,)).fetchone()
    if not row:
        # 行业名可能有空格等，退化为标题 LIKE
        row = db().execute(
            "SELECT d.id,d.kind,d.ticker,d.title,d.published_at,d.as_of,d.source,d.source_level,d.source_tier,d.path "
            "FROM docs d WHERE d.kind='backtest' AND d.title LIKE ? ORDER BY d.published_at DESC LIMIT 1",
            (f"%{key}%",)).fetchone()
    print(json.dumps({"key": key, "found": bool(row),
                      "results": _rows_to_json([row], True) if row else []},
                     ensure_ascii=False, indent=1))


def cmd_stats(a):
    con = db()
    docs = con.execute("SELECT kind, COUNT(*) FROM docs GROUP BY kind ORDER BY 2 DESC").fetchall()
    tiers = con.execute("SELECT source_tier, COUNT(*) FROM docs GROUP BY 1 ORDER BY 2 DESC").fetchall()
    sig = con.execute("SELECT COUNT(*) FROM signal_stats").fetchone()[0]
    sig_codes = con.execute("SELECT COUNT(DISTINCT code) FROM signal_stats").fetchone()[0]
    wl = watchlist()
    print(json.dumps({"watchlist": len(wl), "docs_by_kind": {k: n for k, n in docs},
                      "docs_by_tier": {t or "?": n for t, n in tiers},
                      "signal_stats_rows": sig, "signal_stats_codes": sig_codes},
                     ensure_ascii=False, indent=1))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search"); s.add_argument("q", nargs="?", default="")
    s.add_argument("--kind"); s.add_argument("--ticker"); s.add_argument("--since"); s.add_argument("--tier")
    s.add_argument("--limit", type=int, default=8); s.add_argument("--full", action="store_true")
    s.set_defaults(fn=cmd_search)
    t = sub.add_parser("latest_ta"); t.add_argument("code"); t.set_defaults(fn=cmd_latest_ta)
    b = sub.add_parser("backtest"); b.add_argument("key"); b.set_defaults(fn=cmd_backtest)
    st = sub.add_parser("stats"); st.set_defaults(fn=cmd_stats)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
