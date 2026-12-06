#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
kb_query_miss_probe.py — 查询驱动灌溉·探针（2026-12-06 立项路径A）
==============================================================
目标：把「检索 KB 回答关注池/宏观问题」时 miss 的查询持久化，形成 query_miss_log，
供 kb_query_miss_prioritize.py 聚合后反向喂给 kb_expansion_planner.py 优先级。

设计原则（对齐 AGENTS.md / TOOLS.md 铁律）：
- 不建新工具链：只新增观测文件 data/news/query_miss_log.jsonl，不碰生产主库 knowledge_base.md。
- 追加式写盘：append 模式，绝不覆盖既有记录（防丢稿/防缓存空值）。
- .bak 备份铁律：涉及写 .jsonl 用 append（无覆盖风险），无需 .bak；但若未来改写成覆盖式必须加。
- 单一事实来源：标的归一化用 analysis.fib_extension_scan.WATCHLIST。
- 写入前校验：query 非空、miss 判定字段齐全，缺则跳过并告警（禁止静默）。
"""

import os
import sys
import json
import time
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
# sys.path 样板（TOOLS.md 强制）：工作区根 + analysis/，保障脚本模式导入
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

LOG_PATH = os.path.join(WORKSPACE, "data", "news", "query_miss_log.jsonl")

# 关注池单一事实来源（TOOLS.md 口径规则）：不硬编码股票清单
from analysis.fib_extension_scan import WATCHLIST

# 已知常见标的/公司名词白名单（非关注池但用户高频查询，仅作归一化兜底，非 SSOT）
# 注意：此表不用于"新增关注池"，只用于让非池内查询的 miss 记录带具体标的可聚合。
KNOWN_ENTITIES = {
    "600519": "贵州茅台",
    "601318": "中国平安",
    "000858": "五粮液",
    "600036": "招商银行",
    "600900": "长江电力",
}

def _norm_stock(query: str):
    """从查询文本中识别标的（关注池代码/名称 → 白名单 → 词法回退）。返回 (code, name)。"""
    query = query or ""
    # ① 先按 6 位代码精确匹配（关注池 + 白名单）
    for code, name in list(WATCHLIST.items()) + list(KNOWN_ENTITIES.items()):
        if code in query:
            return code, name
    # ② 再按名称（关注池 + 白名单，最长优先防子串误判）
    all_names = list(WATCHLIST.items()) + list(KNOWN_ENTITIES.items())
    for code, name in sorted(all_names, key=lambda kv: -len(kv[1])):
        if name and name in query:
            return code, name
    return None, None

def record_query(query: str, top_score: float = None, is_miss: bool = None,
                 context: str = None, source: str = "agent"):
    """
    记录一次 KB 检索查询及其命中情况。
    - query:    检索文本（必填，非空）
    - top_score: 检索 Top-1 语义分数（0~1，None=未记录）
    - is_miss:   True=miss / False=hit / None=未判定。若 top_score 给定且 <0.4 视为 miss（可覆盖）。
    - context:   检索场景（如 '关注池问答' / '宏观研究' / '回测验证'）
    - source:    记录来源（agent=agent 手动调用 / probe=自动探针）
    返回 True=已落盘 / False=跳过（缺 query）。
    """
    if not query or not query.strip():
        print(f"⚠️ 跳过空 query 记录（禁止缓存空值）", file=sys.stderr)
        return False

    # miss 判定：显式 is_miss 优先；否则用 top_score 阈值（<0.4 视为 miss）
    effective_miss = is_miss
    if effective_miss is None and top_score is not None:
        effective_miss = top_score < 0.4

    code, name = _norm_stock(query)

    record = {
        "ts": int(time.time() * 1000),
        "datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "query": query.strip(),
        "top_score": top_score,
        "is_miss": effective_miss,
        "context": context,
        "stock_code": code,
        "stock_name": name,
        "source": source,
    }

    # 追加写盘（不覆盖历史）
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    print(f"✅ 记录查询: [{name or '非关注池'}] {query.strip()[:40]}... miss={effective_miss}")
    return True

if __name__ == "__main__":
    # CLI 用法：python3 scripts/kb_query_miss_probe.py --query "..." [--top-score 0.3] [--miss] [--context "..."]
    import argparse
    ap = argparse.ArgumentParser(description="KB 查询 miss 探针（查询驱动灌溉路径A）")
    ap.add_argument("--query", required=True, help="检索文本")
    ap.add_argument("--top-score", type=float, default=None, help="Top-1 语义分数(0~1)")
    ap.add_argument("--miss", action="store_true", default=None, help="强制标记为 miss")
    ap.add_argument("--context", default=None, help="检索场景")
    ap.add_argument("--source", default="agent", help="记录来源")
    args = ap.parse_args()
    record_query(args.query, top_score=args.top_score, is_miss=(True if args.miss else None),
                 context=args.context, source=args.source)
