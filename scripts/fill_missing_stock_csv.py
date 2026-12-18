#!/usr/bin/env python3
"""补齐 stock_data 目录中缺失的关注股日线 CSV（baostock 前复权）。

背景：2026-09-27 关注池统一为35只，但基准池目录（analysis/data_paths.py → BASELINE_STOCK_DATA_DIR）缺10只
（电网8股 + 中信特钢000708 + 金力永磁300748），导致 analyze_all_stocks.py
只能分析 25/35。本脚本按现有 CSV 格式补齐。

2026-12-18 修正（SSOT 收敛 + 动态日期）：
- MISSING 硬编码 10 只 -> 改为从 SSOT analysis.fib_extension_scan.WATCHLIST 派生，
  再与 stock_data 目录已有文件比对，只补真正缺失的（新增第 37 只 300470 时会漏补）。
- end_date 硬编码 "2026-09-27" -> 改为交易日历最近交易日（原来跑成功也只补到 9 月，
  产物永远滞后）。
- 查询改走 analysis.bs_session.query_history_k_data_plus_retry（EOF 空转守卫 +
  net_guard 超时 + 会话死亡自愈三道防线），不再裸调 bs.query_history_k_data_plus。
"""
import os
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd
import shutil

from analysis.fib_extension_scan import WATCHLIST
from analysis.service import get_trading_days
from analysis import bs_session

# 路径 SSOT（2026-12-18）：基准池目录不再硬编码
from analysis.data_paths import BASELINE_STOCK_DATA_DIR as STOCK_DATA


def _existing_codes() -> set:
    """stock_data 目录中已有 CSV 的 6 位代码集合（兼容 `{code}.csv` 与 `{code}_{名称}.csv`）。"""
    import re
    codes = set()
    if not os.path.isdir(STOCK_DATA):
        return codes
    for fn in os.listdir(STOCK_DATA):
        if not fn.endswith(".csv"):
            continue
        mt = re.match(r"^(\d{6})(?:_|\.|$)", fn)
        if mt:
            codes.add(mt.group(1))
    return codes


def _missing_map() -> dict:
    """从 SSOT 派生关注池中，stock_data 目录尚未覆盖的票 -> {code: name}。"""
    have = _existing_codes()
    return {code: name for code, name in WATCHLIST.items() if code not in have}


def bs_code(sym: str) -> str:
    """6/9 -> sh.；0/3 -> sz.；4/8 -> bj.（北交所，原实现会拼错成 sz.）"""
    if sym.startswith(("6", "9")):
        return f"sh.{sym}"
    if sym.startswith(("0", "3")):
        return f"sz.{sym}"
    if sym.startswith(("4", "8")):
        return f"bj.{sym}"
    raise ValueError(f"无法推断交易所前缀: {sym}")


def main():
    # 2026-12-18 族群修复：本脚本原先无参数解析，`--help` 被忽略 → 真跑 baostock
    # 拉数并写生产 CSV。流水线/人工用 --help 探参数时会造成真实副作用。
    # 最小侵入：--help 在任何副作用之前早返回（不动既有参数语义）。
    if "--help" in sys.argv or "-h" in sys.argv:
        print(__doc__ or "")
        print("用法: python3 scripts/fill_missing_stock_csv.py")
        print("  无参数运行 = 补齐 stock_data 目录中缺失的关注股日线 CSV（写生产文件）")
        print("  --help    = 打印本说明后退出，不联网、不写盘")
        return 0
    missing = _missing_map()
    if not missing:
        print(f"✅ stock_data 已覆盖全部 {len(WATCHLIST)} 只关注股，无需补齐")
        return 0

    tdays = get_trading_days()
    today = pd.Timestamp.now().strftime("%Y-%m-%d")
    end_date = max([d for d in tdays if d <= today], default=today)

    print(f"📋 SSOT 关注池 {len(WATCHLIST)} 只，stock_data 缺 {len(missing)} 只：{sorted(missing)}")
    print(f"📅 补拉区间：2025-06-30 → {end_date}（交易日历 SSOT 动态取值）")

    ok, fail = 0, []
    for sym, name in missing.items():
        try:
            rs = bs_session.query_history_k_data_plus_retry(
                bs_code(sym),
                "date,open,high,low,close,volume,amount,turn,tradestatus",
                start_date="2025-06-30",
                end_date=end_date,
                frequency="d",
                adjustflag="2",  # 前复权
            )
            if rs is None:
                fail.append((sym, name, "查询返回 None（重试耗尽）"))
                print(f"⚠️ {sym} {name}: 查询失败（重试耗尽）")
                continue
            rows = []
            while rs.error_code == "0" and rs.next():
                rows.append(rs.get_row_data())
            if not rows:
                fail.append((sym, name, "无数据"))
                print(f"⚠️ {sym} {name}: 无数据")
                continue
            df = pd.DataFrame(
                rows,
                columns=["date", "open", "high", "low", "close", "volume", "amount", "turnover", "tradestatus"],
            )
            # 仅保留交易日
            df = df[df["tradestatus"] == "1"].copy()
            for c in ["open", "high", "low", "close", "volume", "amount", "turnover"]:
                df[c] = pd.to_numeric(df[c], errors="coerce")
            df = df.dropna(subset=["close"]).reset_index(drop=True)
            df["outstanding_share"] = 0.0
            out_cols = ["date", "open", "high", "low", "close", "volume", "amount", "outstanding_share", "turnover"]
            path = os.path.join(STOCK_DATA, f"{sym}_{name}.csv")
            if os.path.exists(path):
                # 写前 .bak 备份（backup_guard 铁律：重写型脚本必须有备份）
                try:
                    shutil.copy2(path, path + ".bak")
                except Exception as e:
                    print(f"⚠️ 写前备份失败(不阻断): {path}: {e}", file=sys.stderr)
            df[out_cols].to_csv(path, index=True, index_label="")
            print(f"✅ {sym} {name}: {len(df)} 行 -> {path}")
            ok += 1
        except Exception as e:
            fail.append((sym, name, str(e)))
            print(f"⚠️ {sym} {name}: {e}")

    print(f"\n补齐完成: {ok}/{len(missing)} 只")
    if fail:
        print("失败:")
        for f in fail:
            print("  ", f)
    return 0 if ok == len(missing) else 1


if __name__ == "__main__":
    sys.exit(main())
