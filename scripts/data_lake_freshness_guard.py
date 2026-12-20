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
# 2026-12-05(audit ⑥/深究): 双湖——关键消费者(close_scan/adaptive_dual/signal_scoring)优先读
# data/universe/daily(weekday 17:45 写，可靠)，stock_data(Sat 06:00 fill_universe 写，单点)兑底。
# 故真实滞后 = 两湖都滞后；stock_data 单湖滞后但 universe/daily 已 fresh → 降为 WARN(非 ERROR)。
UNIVERSE_DAILY_DIR = os.path.join(WORKSPACE, "data", "universe", "daily")
# 2026-12-18 新增：基准池（第三湖）——analysis/data_paths.py → BASELINE_STOCK_DATA_DIR
# 消费者 analysis/alpha_beta_attr.py 读的是这个目录（与 data/stock_data 是**两个不同的
# inode 的独立目录**，不是软链）。它**没有 universe/daily 兜底**，且此前完全不在本守卫检查
# 范围内 → 实测 2026-12-18 该湖 42/54 停在 2026-12-11，守卫却报 exit 0（假绿）。
# 写入方 scripts/refresh_stock_data.py（周更），故阈值取 3 个交易日（容忍周一/周二早于
# 下一次周六刷新时的正常 lag 1-2，同时能抓住“整周没刷新”）。
# 路径 SSOT（2026-12-18）：基准池目录不再硬编码
from analysis.data_paths import BASELINE_STOCK_DATA_DIR as BASELINE_DIR
BASELINE_MAX_LAG_DAYS = 3
# 已知的 baostock 无数据标的（B股），不计入基准池新鲜度
BASELINE_KNOWN_NO_DATA = {"900925"}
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
    均为交易日 17:45 cron（见 cron 排程 `45 17 * * 1-5`），故：
    - 今天是交易日且已过 17:45 → 期望今天
    - 否则（非交易日 / 交易日 17:45 前）→ 期望最近一个交易日
    """
    today = now_dt.strftime("%Y-%m-%d")
    if today in tdays and now_dt >= now_dt.replace(hour=17, minute=45, second=0, microsecond=0):
        return today
    prior = [d for d in tdays if d < today]
    return prior[-1] if prior else None

def _csv_last_date(file_path):
    """读 CSV 最后一行的 date 列（兼容 YYYY-MM-DD / YYYYMMDD）。返回 date 对象；缺失/解析失败返回 None。"""
    if not os.path.exists(file_path):
        return None, "缺失文件"
    try:
        df = pd.read_csv(file_path)
        if df.empty or "date" not in df.columns:
            return None, "无数据或缺 date 列"
        s = str(df["date"].iloc[-1])
        last_date = datetime.strptime(s, "%Y%m%d") if (len(s) == 8 and s.isdigit()) else datetime.strptime(s[:10], "%Y-%m-%d")
        return last_date, None
    except Exception as e:
        return None, f"读取失败: {type(e).__name__}"


def check_csv_freshness():
    """2026-12-05(方案A) 检查双湖新鲜度：返回 (errors, warnings)。

    universe/daily(weekday 写, 关键消费者优先读) 滞后 = ERROR；
    stock_data(Sat 单点写, 兑底) 单湖滞后但 universe/daily 已 fresh = WARN(降噪)。
    """
    errors, warnings = [], []
    now = datetime.now()
    tdays = get_trading_days()
    expected = _expected_csv_date(now, tdays)
    print(f"🔍 检查双湖新鲜度... (关注池: {len(WATCHLIST)} 只, 应≥{expected})")

    for sym, name in WATCHLIST.items():
        ud_last, ud_err = _csv_last_date(os.path.join(UNIVERSE_DAILY_DIR, f"{sym}.csv"))
        sd_last, sd_err = _csv_last_date(os.path.join(DATA_DIR, f"{sym}.csv"))

        # 滞后判定（交易日 SSOT）
        def _lag(d):
            if d is None or expected is None:
                return None
            ds = d.strftime("%Y-%m-%d")
            return sum(1 for t in tdays if ds < t <= expected) if ds < expected else 0

        lag_ud = _lag(ud_last)
        lag_sd = _lag(sd_last)

        # 关键湖 universe/daily 缺失或滞后 → ERROR（关键路径坏）
        if ud_err:
            errors.append(f"{name}({sym}) [universe/daily {ud_err}]")
        elif lag_ud is not None and lag_ud >= 1:
            errors.append(f"{name}({sym}) [universe/daily 滞后 {lag_ud} 交易日, 最新 {ud_last:%Y-%m-%d}, 应≥{expected}]")
        # stock_data 单湖滞后：universe/daily 已 fresh 则 WARN，否则已被上面 ERROR 覆盖
        elif sd_err:
            warnings.append(f"{name}({sym}) [stock_data {sd_err}; universe/daily fresh, 兑底路径不受影响]")
        elif lag_sd is not None and lag_sd >= 1:
            warnings.append(f"{name}({sym}) [stock_data 滞后 {lag_sd} 交易日(最新 {sd_last:%Y-%m-%d}); universe/daily fresh → 降 WARN]")

    return errors, warnings


def _baseline_file(sym: str) -> str:
    """定位基准池 CSV：命名格式 `{code}_{名称}.csv`（兼容 `{code}.csv`）。"""
    import glob
    hits = sorted(glob.glob(os.path.join(BASELINE_DIR, f"{sym}_*.csv")))
    if hits:
        return hits[0]
    plain = os.path.join(BASELINE_DIR, f"{sym}.csv")
    return plain if os.path.exists(plain) else ""


def check_baseline_pool_freshness():
    """2026-12-18 新增：检查基准池（analysis/data_paths.py → BASELINE_STOCK_DATA_DIR，
    alpha_beta_attr 的真实数据源）。

    严重度：ERROR（该湖无 universe/daily 兜底，滞后 → 因子分析静默用旧数据）。
    返回 (errors, warnings)。
    """
    errors, warnings = [], []
    if not os.path.isdir(BASELINE_DIR):
        return [f"基准池目录缺失: {BASELINE_DIR}"], warnings

    now = datetime.now()
    tdays = get_trading_days()
    expected = _expected_csv_date(now, tdays)
    print(f"🔍 检查基准池新鲜度... ({BASELINE_DIR}, 关注池: {len(WATCHLIST)} 只, 应≥{expected})")

    def _lag(d):
        if d is None or expected is None:
            return None
        ds = d.strftime("%Y-%m-%d")
        return sum(1 for t in tdays if ds < t <= expected) if ds < expected else 0

    missing, stale = [], []
    for sym, name in WATCHLIST.items():
        if sym in BASELINE_KNOWN_NO_DATA:
            continue
        path = _baseline_file(sym)
        if not path:
            missing.append(f"{name}({sym}) [基准池缺文件]")
            continue
        last, err = _csv_last_date(path)
        if err:
            errors.append(f"{name}({sym}) [基准池 {err}]")
            continue
        lag = _lag(last)
        if lag is not None and lag >= BASELINE_MAX_LAG_DAYS:
            stale.append(f"{name}({sym}) [基准池滞后 {lag} 交易日(最新 {last:%Y-%m-%d}), 应≥{expected}]")

    if missing:
        errors.append(f"基准池缺文件 {len(missing)} 只: {missing[:5]}")
    if stale:
        errors.append(f"基准池滞后≥{BASELINE_MAX_LAG_DAYS} 交易日 {len(stale)} 只: {stale[:5]}")
    return errors, warnings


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
    csv_errors, csv_warnings = check_csv_freshness()
    baseline_errors, _ = check_baseline_pool_freshness()
    state_stale = check_state_freshness()

    all_errors = csv_errors + baseline_errors + state_stale

    if all_errors:
        print("🔴 [DATA_STALE_ALERT] 检测到关键数据滞后（关键路径 universe/daily / 基准池 / 模拟盘）：")
        for item in all_errors:
            print(f" - {item}")
        sys.exit(1)  # 触发 cron 告警
    else:
        # 无 ERROR 时，stock_data 兑底湖滞后仅 WARN（降噪，不触发 cron error）
        if csv_warnings:
            print("🟡 [DATA_STALE_WARN] stock_data 兑底湖滞后（universe/daily 已 fresh，非关键）：")
            for item in csv_warnings:
                print(f" - {item}")
        print("✅ 关键数据源（universe/daily + 基准池 + 模拟盘）新鲜。")
        sys.exit(0)

if __name__ == "__main__":
    main()
