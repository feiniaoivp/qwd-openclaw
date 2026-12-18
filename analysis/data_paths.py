#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据湖路径单一事实来源（SSOT） — 2026-12-18 立项
================================================================================
背景
----
本仓历史上同时存在两个都叫 "stock_data" 的目录，命名撞车导致 SSOT 歧义：

| 语义 | 路径 | 覆盖 | 文件名 | 表头 | 起始 | 写入方 |
|---|---|---|---|---|---|---|
| 全市场湖 | `data/stock_data` | 1854 只（指数成分全集） | `{code}.csv` | `date,open,high,low,close,volume`（6 列无 index） | 2020-01-02 | `fill_universe_csv.py` / `update_data_lake_incremental.py` |
| 基准池 | `~/stock_data` | 54 只（等权基准池） | `{code}_{名称}.csv` | `,date,...,amount,outstanding_share,turnover`（10 列带 index） | 2025-06-30 | `refresh_stock_data.py` |

深究结论（2026-12-18）
--------------------
两者**不是同一份数据的两个副本**，而是两种不同语义：
1. 覆盖范围不同（1854 vs 54），基准池有 17 只历史遗留票不在 WATCHLIST 内；
2. 基准池多出的 `amount/outstanding_share/turnover` 三列**无生产消费者**
   （`analysis/alpha_beta_attr.py:95` 只读 `date` + `close`；
    `analysis/alpha_validator.py` 的 turnover 是策略换手率，不是 CSV 列）；
3. 基准池中 `003009`/`600343`/`688066` 不在指数成分池 → 全市场湖里没有；
   `900925` 是 B 股，baostock 无有效数据（已知无数据标的）。

因此**不合并数据文件**（那是语义破坏），改为**统一路径定义**：
本模块是所有路径的唯一定义处，消费方一律从这里取路径，不得再硬编码。

用法
----
    from analysis.data_paths import (
        LAKE_STOCK_DATA_DIR,   # 全市场湖目录
        BASELINE_STOCK_DATA_DIR,  # 基准池目录
        STOCK_DATA_DIRS,       # [基准池, 全市场湖] —— 查找顺序：基准池优先
        find_stock_csv,        # 定位单只票的 CSV（兼容两种命名）
    )

环境变量覆盖
------------
- `STOCK_DATA`：覆盖基准池目录（历史惯例，保留兼容）
- `LAKE_STOCK_DATA`：覆盖全市场湖目录

约束（门禁 scripts/stock_data_path_guard.py 强制）
--------------------------------------------------
- 任何脚本不得再出现字面量 `/Users/duguke/stock_data`（本模块自身除外）
- 任何脚本不得再出现字面量 `data/stock_data` 拼接（应走 LAKE_STOCK_DATA_DIR）
"""
import os
import glob
import re

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")

# --- 全市场湖（lake）---------------------------------------------------------
# 覆盖：指数成分全集（约 1854 只）；文件名 `{code}.csv`；6 列无 index。
LAKE_STOCK_DATA_DIR = os.getenv(
    "LAKE_STOCK_DATA", os.path.join(WORKSPACE, "data", "stock_data"))

# --- 基准池（baseline）------------------------------------------------------
# 覆盖：等权基准池（54 只 = WATCHLIST 37 只 + 17 只历史遗留）；
# 文件名 `{code}_{名称}.csv`；10 列带 index；2025-06-30 起。
# 环境变量 STOCK_DATA 为历史惯例（refresh_stock_data.py 等一直在用），保留兼容。
# 默认位置 = 家目录下的 stock_data（WORKSPACE = ~/.<app>/workspace → 上溯两级到家目录）。
# ⚠️ 上溯层级写错会让守卫**假绿**（目录不存在 → 覆盖数 0 → 全量判为"不在基准池"）。
# 实测 2026-12-18 首版误用 dirname(WORKSPACE) → /Users/duguke/.openclaw/stock_data（不存在）。
_DEFAULT_BASELINE = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(WORKSPACE))), "stock_data")
BASELINE_STOCK_DATA_DIR = os.getenv("STOCK_DATA", _DEFAULT_BASELINE)

# --- 查找顺序 ----------------------------------------------------------------
# 基准池优先：它的数据更新（周更 06:00 刷到最新交易日）且列更全；
# 全市场湖作为兑底（覆盖基准池没有的票，如 003009/600343/688066 的历史遗留）。
STOCK_DATA_DIRS = [BASELINE_STOCK_DATA_DIR, LAKE_STOCK_DATA_DIR]

# 已知无有效数据标的（B 股等，baostock 无行情）——不计入新鲜度考核
KNOWN_NO_DATA_SYMBOLS = {"900925"}

_CODE_RE = re.compile(r"^(\d{6})(?:_|\.|$)")


def symbol_of(filename: str) -> str:
    """从 CSV 文件名提取 6 位代码（兼容 `{code}.csv` 与 `{code}_{名称}.csv`）。"""
    m = _CODE_RE.match(os.path.basename(filename))
    return m.group(1) if m else ""


def find_stock_csv(symbol: str, dirs=None) -> str:
    """定位单只票的 CSV 文件路径；找不到返回空字符串。

    按 STOCK_DATA_DIRS 顺序查找，每个目录内先匹配 `{code}_{名称}.csv`
    （基准池命名），再匹配 `{code}.csv`（全市场湖命名）。
    `.bak` / 临时文件一律跳过。
    """
    for d in (dirs if dirs is not None else STOCK_DATA_DIRS):
        if not d or not os.path.isdir(d):
            continue
        for pat in (f"{symbol}_*.csv", f"{symbol}.csv"):
            hits = [p for p in sorted(glob.glob(os.path.join(d, pat)))
                    if ".bak" not in os.path.basename(p)
                    and not os.path.basename(p).startswith(".")]
            if hits:
                return hits[0]
    return ""


def symbols_in(dir_path: str) -> set:
    """目录下已有 CSV 的 6 位代码集合（兼容两种命名）。"""
    out = set()
    if not dir_path or not os.path.isdir(dir_path):
        return out
    for fn in os.listdir(dir_path):
        if not fn.endswith(".csv"):
            continue
        sym = symbol_of(fn)
        if sym:
            out.add(sym)
    return out


if __name__ == "__main__":
    # 自检入口：打印路径与覆盖情况，便于人工核对
    print(f"WORKSPACE              = {WORKSPACE}")
    print(f"LAKE_STOCK_DATA_DIR    = {LAKE_STOCK_DATA_DIR} "
          f"({len(symbols_in(LAKE_STOCK_DATA_DIR))} 只)")
    print(f"BASELINE_STOCK_DATA_DIR= {BASELINE_STOCK_DATA_DIR} "
          f"({len(symbols_in(BASELINE_STOCK_DATA_DIR))} 只)")
    only_base = sorted(symbols_in(BASELINE_STOCK_DATA_DIR) - symbols_in(LAKE_STOCK_DATA_DIR))
    print(f"仅在基准池（湖里没有）  = {only_base}")
    for s in only_base:
        p = find_stock_csv(s)
        print(f"   {s}: {p}")
