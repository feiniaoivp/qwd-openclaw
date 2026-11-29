#!/usr/bin/env python3
"""数据湖文件新鲜度门禁 (Data Lake Freshness Guard)

⚠️ 与 scripts/data_freshness_guard.py 同族不同职（2026-11-04 改名防混淆）：
- 本脚本：检查关注池 CSV 数据湖 + 模拟盘 state 文件的 mtime 新鲜度（T1-3）
- data_freshness_guard.py：检查日报文本内的数据日期标注（周流水线 0e）
"""
import os
import sys
import json
import pandas as pd
from datetime import datetime, timedelta

# 必须包含工作区样板
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis.fib_extension_scan import WATCHLIST
from analysis.service import is_trading_day, get_trading_days  # 交易日 SSOT（2026-11-16 sim_state 口径对齐）

_SCRIPTS = os.path.join(WORKSPACE, "scripts")
if _SCRIPTS not in sys.path:
    sys.path.insert(0, _SCRIPTS)
from data_source_sentry import _sim_state_stale  # 复用同一交易日滞后判据（单一实现，2026-11-16）

# 配置项
DATA_DIR = os.path.join(WORKSPACE, "data", "stock_data")
# 2026-11-14 修正：原监控 data/sim_state.json 是 08-02 旧全组合模拟盘遗留孤儿文件
# （全仓无写入方，停 11-04 误报滞后10d）；生产模拟盘 state = portfolio_sim_state.json
# （portfolio_core.STATE_FILE，每日 15:40 cron 写）。与 data_source_sentry 对齐。
STATE_FILE = os.path.join(WORKSPACE, "data", "portfolio_sim_state.json")
# 2026-11-29 废弃自然钟阈值（原 ALERT_THRESHOLD_HOURS=24 / diff_days>1）：
# 周末/节后首个工作上午必误报（数据湖写入方只在交易日 16:00 跑，
# 周日 07:00 最新=周五、自然钟 2d，实际交易日滞后 0）。
# 滞后判定统一改按交易日历 SSOT，见 _expected_csv_date / check_csv_freshness。

def _expected_csv_date(now_dt, tdays):
    """数据湖 CSV 应有的最新日期（交易日口径）。

    写入方 data-lake-daily-incremental / watchlist-data-lake-incremental
    均为交易日 16:00 cron，故：
    - 今天是交易日且已过 16:00 → 期望今天
    - 否则（非交易日 / 交易日 16:00 前）→ 期望最近一个交易日
    """
    today = now_dt.strftime("%Y-%m-%d")
    if today in tdays and now_dt >= now_dt.replace(hour=16, minute=0, second=0, microsecond=0):
        return today
    prior = [d for d in tdays if d < today]
    return prior[-1] if prior else None

def check_csv_freshness():
    """检查关注池所有股票的 CSV 文件内容最新日期（读取 date 列）"""
    stale_stocks = []
    now = datetime.now()
    tdays = get_trading_days()  # 交易日 SSOT（2026-11-29 CSV 滞后改交易日口径）
    expected = _expected_csv_date(now, tdays)
    
    print(f"🔍 检查数据湖新鲜度... (关注池: {len(WATCHLIST)} 只, 应≥{expected})")
    
    for sym, name in WATCHLIST.items():
        file_path = os.path.join(DATA_DIR, f"{sym}.csv")
        if not os.path.exists(file_path):
            stale_stocks.append(f"{name}({sym}) [缺失文件]")
            continue
        
        # 读取 CSV 最后一行的 date 列作为内容最新日期
        try:
            df = pd.read_csv(file_path)
            if df.empty or "date" not in df.columns:
                stale_stocks.append(f"{name}({sym}) [无数据或缺 date 列]")
                continue
            # 取最后一行 date（假设按日期升序）
            last_date_str = str(df["date"].iloc[-1])
            # 兼容 YYYY-MM-DD 或 YYYYMMDD
            if len(last_date_str) == 8 and last_date_str.isdigit():
                last_date = datetime.strptime(last_date_str, "%Y%m%d")
            else:
                last_date = datetime.strptime(last_date_str[:10], "%Y-%m-%d")
        except Exception as e:
            stale_stocks.append(f"{name}({sym}) [读取失败: {type(e).__name__}]")
            continue
        
        # 2026-11-29：滞后按交易日计（与 _sim_state_stale 同口径），
        # 非交易日/交易日 16:00 前 expected=最近交易日，周末不再误报。
        last_str = last_date.strftime("%Y-%m-%d")
        if expected is not None and last_str < expected:
            lag = sum(1 for d in tdays if last_str < d <= expected)
            if lag >= 1:
                stale_stocks.append(f"{name}({sym}) [内容滞后 {lag} 个交易日, 最新 {last_str}, 应≥{expected}]")
            
    return stale_stocks

def check_state_freshness():
    """检查模拟盘状态文件更新时间（2026-11-16：滞后按交易日计，复用 data_source_sentry._sim_state_stale；
    原 24h 自然钟阈值每周一/节后上午误报——写入方只在交易日 15:40 写）"""
    if not os.path.exists(STATE_FILE):
        return ["模拟盘状态文件 (portfolio_sim_state.json) 缺失"]
    stale, msg = _sim_state_stale(os.path.getmtime(STATE_FILE), datetime.now())
    if stale:
        return [f"模拟盘状态滞后: {msg}"]
    return []

def main():
    stale_csv = check_csv_freshness()
    stale_state = check_state_freshness()
    
    all_stale = stale_csv + stale_state
    
    if all_stale:
        print("🔴 [DATA_STALE_ALERT] 检测到数据滞后：")
        for item in all_stale:
            print(f" - {item}")
        sys.exit(1) # 触发 cron 告警
    else:
        print("✅ 所有核心数据源新鲜。")
        sys.exit(0)

if __name__ == "__main__":
    main()
