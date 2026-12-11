#!/usr/bin/env python3
"""数据湖断供补齐：新浪日K → data/stock_data/*.csv（baostock 封禁期的根治通道）。

2026-12-12：baostock IP 封禁（10001011）>60h，湖内 36 只全部停在 12-04，
12-11 执行层 18 只信号基于隔日数据被 sim 跳过 → 执行新鲜度打折。
本脚本用 sina_daily（DataRouter 首选通道，12-12 实测健康）补齐缺口。
写前 .bak 备份；只增不改（新日期行 append，已有日期不覆盖——除 last 行可能部分重复）。
"""
import os
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import shutil
import pandas as pd
from analysis.close_scan_v2 import get_router_instance
from analysis.fib_extension_scan import WATCHLIST

LAKE_DIR = os.path.join(WORKSPACE, "data", "stock_data")


def backfill_one(router, symbol: str) -> str:
    fp = os.path.join(LAKE_DIR, f"{symbol}.csv")
    if not os.path.exists(fp):
        return f"{symbol}: 湖内无文件，跳过"
    df = pd.read_csv(fp)
    if df.empty:
        return f"{symbol}: 湖内空文件，跳过"
    lake_last = str(df["date"].iloc[-1])[:10]

    sina = router.sina_daily.get_daily(symbol, n=30)
    if sina is None or not len(sina):
        return f"{symbol}: ❌ 新浪日K不可用"
    sina = sina[["date", "open", "high", "low", "close", "volume"]].copy()
    sina["date"] = sina["date"].astype(str).str[:10]
    new_rows = sina[sina["date"] > lake_last]
    if not len(new_rows):
        return f"{symbol}: 已最新（{lake_last}）"

    bak = fp + ".bak-20261212-lakebackfill"
    if not os.path.exists(bak):
        shutil.copy2(fp, bak)
    merged = pd.concat([df, new_rows], ignore_index=True)
    merged = merged.drop_duplicates(subset="date", keep="last").sort_values("date").reset_index(drop=True)
    merged.to_csv(fp, index=False)
    return f"{symbol}: {lake_last} → {merged['date'].iloc[-1]}（补 {len(new_rows)} 根）"


def main():
    router = get_router_instance()
    ok = fail = 0
    for sym in WATCHLIST:
        try:
            msg = backfill_one(router, sym)
            print(("✅ " if "→" in msg or "已最新" in msg else "⚠️ ") + msg)
            ok += ("→" in msg or "已最新" in msg)
            fail += not ("→" in msg or "已最新" in msg)
        except Exception as e:  # noqa: BLE001 —— 单票失败继续，汇总可见
            print(f"❌ {sym}: {e}")
            fail += 1
    print(f"\n汇总: 成功 {ok} / 失败 {fail} / 共 {len(WATCHLIST)}")
    return 0 if fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
