#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kb_query_miss_prioritize.py — 查询驱动灌溉·聚合器（2026-12-06 立项路径A）
==============================================================
把探针记录的 query_miss_log.jsonl 聚合为「miss 高频标的」优先级，供 kb_expansion_planner
的优先级融合（路径B 预留接口）。本次只输出聚合报告 + 可被 planner 消费的 JSON，不改 planner。

输出：
- 打印聚合报告（miss 频率 Top N、按标的/按上下文分组）
- 写 data/news/query_miss_aggregate.json（供路径B planner 融合用）

设计原则：
- 只读 query_miss_log.jsonl，绝不修改（观测文件）。
- miss 判定用探针落库的 is_miss 字段（True=miss）。
- 标的归一化靠探针已写入的 stock_code/stock_name（不在聚合器重复匹配，单一事实）。
- 输出文件写前 .bak（backup_guard 铁律：这是重写型输出，非 append）。
- 【路径B 接入点预留】当 miss 数据 ≥10 条时：把本聚合的 miss 频次并入
  kb_expansion_planner.py 的 score = (freq + entity_bonus) * missingness，新增
  query_miss_bonus 项；并在 analysis/weekly_full_pipeline.py 步骤 0ae 之后加一步
  run kb_query_miss_prioritize.py（warn-only）。当前数据不足，不接入。
"""

import os
import sys
import json
import glob
import shutil
from collections import Counter, defaultdict
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

LOG_PATH = os.path.join(WORKSPACE, "data", "news", "query_miss_log.jsonl")
AGG_PATH = os.path.join(WORKSPACE, "data", "news", "query_miss_aggregate.json")

def _bak(path):
    """写前 .bak 备份（backup_guard 铁律 2026-10-31；失败仅告警不阻断）"""
    try:
        if os.path.exists(path):
            shutil.copy2(str(path), str(path) + ".bak")
    except Exception as e:
        print(f"⚠️ 写前备份失败(不阻断): {path}: {e}", file=sys.stderr)

def load_records():
    """读取 query_miss_log.jsonl，容错单行损坏（跳过错行并告警，不静默）。"""
    records = []
    if not os.path.exists(LOG_PATH):
        print(f"ℹ️ 无 {LOG_PATH}，返回空（首次运行正常）")
        return records
    with open(LOG_PATH, "r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                records.append(json.loads(line))
            except json.JSONDecodeError as e:
                print(f"⚠️ 跳过损坏行 #{lineno}: {e}", file=sys.stderr)
    return records

def aggregate(records):
    """按标的聚合 miss 频次。返回 (by_stock, by_context, total_miss, total_query)。"""
    by_stock = Counter()
    by_context = defaultdict(Counter)
    total_miss = 0
    total_query = 0
    for r in records:
        total_query += 1
        code, name = r.get("stock_code"), r.get("stock_name")
        is_miss = r.get("is_miss")
        if is_miss is True:
            total_miss += 1
            key = code or name or "(非关注池)"
            by_stock[key] += 1
            ctx = r.get("context") or "未知"
            by_context[ctx][key] += 1
    return by_stock, by_context, total_miss, total_query

def main():
    top_n = int(os.getenv("KB_MISS_TOP_N", "20"))
    records = load_records()
    by_stock, by_context, total_miss, total_query = aggregate(records)

    print("=" * 60)
    print("📊 KB 查询 miss 聚合报告")
    print("=" * 60)
    print(f"总查询: {total_query}  |  miss 查询: {total_miss}  |  miss 率: {total_miss/total_query:.1%}" if total_query else "总查询: 0")
    print(f"\n🎯 miss 高频标的 Top {top_n}:")
    for key, cnt in by_stock.most_common(top_n):
        print(f"  {key}: {cnt} 次 miss")
    print(f"\n🗂 按上下文分组（Top 5）:")
    for ctx, counter in list(by_context.items())[:5]:
        top = counter.most_common(3)
        print(f"  [{ctx}] miss {sum(counter.values())} 次 → " + ", ".join(f"{k}({v})" for k, v in top))

    # 写聚合 JSON（供路径B planner 融合）
    _bak(AGG_PATH)
    agg = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "total_query": total_query,
        "total_miss": total_miss,
        "miss_rate": round(total_miss / total_query, 4) if total_query else 0.0,
        "top_miss_stocks": [{"key": k, "miss_count": v} for k, v in by_stock.most_common(top_n)],
        "by_context": {ctx: dict(counter) for ctx, counter in by_context.items()},
        "note": "查询驱动灌溉路径A聚合产物；路径B融合时并入 kb_expansion_planner score",
    }
    with open(AGG_PATH, "w", encoding="utf-8") as f:
        json.dump(agg, f, ensure_ascii=False, indent=2)
    print(f"\n✅ 聚合写入: {AGG_PATH}")

if __name__ == "__main__":
    main()
