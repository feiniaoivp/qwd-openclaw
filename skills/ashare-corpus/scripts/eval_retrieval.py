#!/usr/bin/env python3
"""P3 检索评估：对 eval_set.json 中每条 query 跑 FTS，检查 expected 是否在 top-K 命中。
用法: python eval_retrieval.py [--set eval_set.json]
输出 JSON: 每条 {q, hit, k, hit_ids, expected} + 汇总 precision@k。"""
import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import argparse, json
from common import db, search_docs

HERE = os.path.dirname(os.path.abspath(__file__))


def run_query(con, q, k):
    rows = search_docs(con, q, limit=k)
    return [{"id": r[0], "kind": r[1], "ticker": r[2]} for r in rows]


def hit(rows, exp):
    for e in exp:
        for r in rows:
            if "id_contains" in e and e["id_contains"] in r["id"]:
                return True
            if e.get("ticker") and e.get("kind") and r["ticker"] == e["ticker"] and r["kind"] == e["kind"]:
                return True
            if e.get("id") and r["id"] == e["id"]:
                return True
            if e.get("kind") and not e.get("ticker") and r["kind"] == e["kind"]:
                return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=os.path.join(HERE, "eval_set.json"))
    a = ap.parse_args()
    qs = json.loads(open(a.set, encoding="utf-8").read())["queries"]
    con = db()
    out, nhit = [], 0
    for item in qs:
        k = item.get("k", 5)
        rows = run_query(con, item["q"], k)
        h = hit(rows, item["expect"])
        nhit += h
        out.append({"q": item["q"], "k": k, "hit": h,
                    "top_ids": [r["id"] for r in rows], "expected": item["expect"]})
    print(json.dumps({"total": len(qs), "hits": nhit, "precision": round(nhit / len(qs), 3) if qs else 0,
                      "detail": out}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
