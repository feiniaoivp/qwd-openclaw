#!/usr/bin/env python3
"""
市场宽度数据湖增量更新（完整版）
======================
用 data/universe/daily/ 的本地 CSV 替代 baostock 查询
已覆盖 805 只，增量模式仅需处理新交易日
"""
import os
import sys
import json
import time
import shutil
from datetime import date, datetime, timedelta

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd

try:
    from analysis.net_guard import install_default_timeout
    install_default_timeout(20)
except Exception:
    pass

from analysis import bs_session
from analysis.service import is_trading_day

QUICK = "--quick" in sys.argv
INCREMENTAL = "--incremental" in sys.argv
OUT = os.path.join(WORKSPACE, "data", "market_breadth_history.json")
if QUICK:
    OUT = os.path.join(WORKSPACE, "data", "market_breadth_history.quick.json")
START = "2024-04-01"
DAILY_DIR = os.path.join(WORKSPACE, "data", "universe", "daily")

def resolve_end():
    today = date.today()
    try:
        from analysis.service import is_trading_day
        if is_trading_day(today.isoformat()) and datetime.now().hour < 17:
            return (today - timedelta(days=1)).isoformat()
    except Exception as e:
        print(f"[warn] is_trading_day 失败({e!r})，END 直接取今天", file=sys.stderr)
    return today.isoformat()


def get_lake_codes():
    if not os.path.exists(DAILY_DIR):
        return set()
    return {f[:-4] for f in os.listdir(DAILY_DIR) if f.endswith('.csv')}


def load_lake_closes(code: str, start: str, end: str) -> dict:
    """从数据湖加载单只股票的收盘价字典"""
    f = os.path.join(DAILY_DIR, f"{code}.csv")
    if not os.path.exists(f):
        return {}
    try:
        df = pd.read_csv(f)
        if "date" not in df.columns or len(df) < 2:
            return {}
        df["date"] = pd.to_datetime(df["date"])
        mask = (df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))
        df = df[mask].dropna(subset=["close"])
        if len(df) < 2:
            return {}
        return {row["date"].strftime("%Y-%m-%d"): float(row["close"])
                for _, row in df.iterrows()}
    except Exception as e:
        print(f"[warn] {code} 数据湖读取失败: {e}", file=sys.stderr)
        return {}


def fetch_baostock_close(code: str, start: str, end: str) -> dict:
    """从 baostock 拉取单只收盘价（用于数据湖缺失的股票）"""
    if not bs_session.ensure_login():
        return {}
    for _try in range(3):
        try:
            rs = bs_session.query_history_k_data_plus(
                code, "date,close", start_date=start, end_date=end,
                frequency="d", adjustflag="3"
            )
            if rs is None or rs.error_code != "0":
                raise RuntimeError(f"查询失败: {rs.error_msg if rs else 'None'}")
            rows = []
            while rs.error_code == "0" and rs.next():
                rows.append(rs.get_row_data())
            out = {}
            for r in rows:
                if r[1] and r[1] not in ("", "0"):
                    out[r[0]] = float(r[1])
            return out
        except Exception as e:
            time.sleep(0.5 * (_try + 1))
    print(f"[warn] {code} 三次全失败，跳过", file=sys.stderr)
    return {}


def build_breadth(all_codes: list, start: str, end: str, lake_codes: set, only_after=None):
    """构建宽度数据：数据湖优先，缺失走 baostock"""
    panel = {}
    lake_hit = 0
    bs_codes = []
    
    # 1) 数据湖优先
    for c in all_codes:
        if c in lake_codes:
            data = {}
            f = os.path.join(DAILY_DIR, f"{c}.csv")
            if os.path.exists(f):
                try:
                    df = pd.read_csv(f)
                    if "date" in df.columns and len(df) >= 2:
                        df["date"] = pd.to_datetime(df["date"])
                        mask = (df["date"] >= pd.Timestamp(start)) & (df["date"] <= pd.Timestamp(end))
                        df = df[mask].dropna(subset=["close"])
                        if len(df) >= 2:
                            panel[c] = {row["date"].strftime("%Y-%m-%d"): float(row["close"]) 
                                        for _, row in df.iterrows() if pd.notna(row["close"])}
                            lake_hit += 1
                            continue
                except Exception as e:
                    print(f"[warn] {c} 数据湖读取失败: {e}", file=sys.stderr)
        # 数据湖没有或读取失败，加入 baostock 待拉取列表
        bs_codes.append(c)
    
    # 2) 缺失的走 baostock
    for c in bs_codes:
        panel[c] = fetch_baostock_close(c, start, end)
    
    # 聚合计算
    from collections import defaultdict
    day_up = defaultdict(int)
    day_down = defaultdict(int)
    day_flat = defaultdict(int)
    day_abs_chg = defaultdict(list)
    
    for code, d in panel.items():
        dates = sorted(d)
        for j, dt in enumerate(dates):
            if j == 0: continue
            if only_after and dt <= only_after: continue
            prev = d[dates[j-1]]
            cur = d[dt]
            if prev > 0:
                chg = (cur/prev-1)*100
                day_abs_chg[dt].append(abs(chg))
                if chg > 0: day_up[dt] += 1
                elif chg < 0: day_down[dt] += 1
                else: day_flat[dt] += 1
    
    out = {}
    for dt in sorted(set(day_up) | set(day_down) | set(day_flat)):
        if only_after and dt <= only_after: continue
        n_up, n_down, n_flat = day_up[dt], day_down[dt], day_flat[dt]
        n_valid = n_up + n_down + n_flat
        if n_valid <= 0: continue
        ac = [x for x in day_abs_chg[dt] if x != 0.0]
        median_abs = sorted(ac)[len(ac)//2] if ac else None
        out[dt] = {
            "up": n_up, "down": n_down, "flat": n_flat,
            "total": n_valid,
            "up_ratio": round(n_up/n_valid, 4),
            "active_median_abs_chg": round(median_abs, 3) if median_abs is not None else None,
            "n": n_valid,
        }
    return out, lake_hit, len(bs_codes)


def save_merged(out):
    old = {}
    if os.path.exists(OUT):
        with open(OUT, encoding="utf-8") as f:
            old = json.load(f)
        shutil.copy2(OUT, OUT + ".bak")
    merged = dict(old)
    merged.update(out)
    if len(merged) < len(old):
        raise RuntimeError(f"防倒退触发: 合并后 {len(merged)} 天 < 原有 {len(old)} 天")
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False)
    return len(old), len(merged)


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--incremental', action='store_true', help='增量模式')
    parser.add_argument('--quick', action='store_true', help='快速模式(200只)')
    args = parser.parse_args()
    
    global QUICK, INCREMENTAL
    QUICK = args.quick
    INCREMENTAL = args.incremental
    
    print("=== 市场宽度数据湖增量更新 ===")
    
    if not bs_session.ensure_login():
        print("❌ 登录失败")
        return 1
    
    end = resolve_end()
    lake_codes = set()
    if os.path.exists(DAILY_DIR):
        lake_codes = {f[:-4] for f in os.listdir(DAILY_DIR) if f.endswith('.csv')}
    print(f"数据湖覆盖: {len(lake_codes)} 只")
    
    all_codes = []
    if os.path.exists(DAILY_DIR):
        all_codes = [f[:-4] for f in os.listdir(DAILY_DIR) if f.endswith('.csv')]
    if not all_codes:
        print("❌ 数据湖为空")
        return 1
    
    if QUICK:
        all_codes = all_codes[:200]
    
    only_after = None
    start = START
    if INCREMENTAL and not QUICK:
        old = {}
        if os.path.exists(OUT):
            with open(OUT, encoding="utf-8") as f:
                old = json.load(f)
        if old:
            last = max(old)
            # 2026-12-06: 窗口内存在缺口日（如 11-28/12-02/03 曾被口径守卫跳过）时，
            # 只把 only_after 设为窗口内最后一个「连续无缺」日，否则缺口永远补不上
            from analysis.service import get_trading_days  # 交易日历 SSOT
            try:
                _ws = (date.fromisoformat(last) - timedelta(days=7)).isoformat()
                window_days = [d for d in (get_trading_days(min_date=_ws) or []) if d <= end]
                missing = [d for d in window_days if d <= last and d not in old]
                if missing:
                    only_after = None  # 有缺口 → 重算整个窗口，save_merged 合并不破坏存量
                    print(f"[incremental] 检测到窗口内缺口 {missing}，重算整窗（merge 保留存量）")
                else:
                    only_after = last
            except Exception as _e:
                print(f"[warn] 缺口检测失败({_e})，退回 only_after=last", file=sys.stderr)
                only_after = last
            start = (date.fromisoformat(last) - timedelta(days=7)).isoformat()
            print(f"[incremental] 存量 {len(old)} 天至 {last}，增量窗口 {start}~{end}")
        else:
            print("[incremental] 无存量，退化为全量重建")
    
    end = resolve_end()
    print(f"待处理 {len(all_codes)} 只，窗口 {start}~{end}，数据湖可用: {len(set(all_codes) & set(os.listdir(DAILY_DIR)))} 只")
    
    t0 = time.time()
    breadth, lake_hit, bs_cnt = build_breadth(all_codes, start, end, 
                                               {f[:-4] for f in os.listdir(DAILY_DIR) if f.endswith('.csv')},
                                               only_after)
    
    bs_session.logout()
    print(f"耗时 {time.time()-t0:.0f}s，数据湖命中 {lake_hit}，baostock 补拉 {bs_cnt}，本次产出 {len(breadth)} 个交易日")
    
    # 口径跳变校验（2026-11-29 修复）：数据湖只覆盖 universe/daily 子集（约 840 只，
    # 且末根 K 线滞后 1 天），据此产出的交易日 total 会系统性偏小（实测 11-27 仅 33 只，
    # 一度被写进历史污染门控情绪维）。门槛=前 5 个已录交易日的 total 中位数，低于其 40%
    # 即视为口径不足（容忍 11-09 那次 5504→1331 的历史底座切换，不做回溯清洗）。
    if breadth:
        _old = {}
        if os.path.exists(OUT):
            with open(OUT, encoding="utf-8") as f:
                _old = json.load(f)
        prior = sorted(d for d in _old if not only_after or d <= only_after)[-5:]
        pri = sorted(_old[d].get("total", 0) for d in prior if _old[d].get("total"))
        base = pri[len(pri)//2] if pri else 0
        ok = {}
        for dt in sorted(breadth):
            t = breadth[dt].get("total", 0) or 0
            if base and t < base * 0.4:
                print(f"[guard] {dt} total={t} < 前5日中位 {base} 的 40%，口径不足，跳过", file=sys.stderr)
                continue
            ok[dt] = breadth[dt]
            base = t
        if len(ok) != len(breadth):
            breadth = ok
            if not breadth:
                print("[guard] 无合规交易日可写，本次不写盘（全市场口径请用 market_breadth_builder.py）", file=sys.stderr)
                return 2

    if INCREMENTAL and only_after and not breadth:
        print("[incremental] 无新增交易日（已最新），不写盘")
        return 0
    n_old, n_new = save_merged(breadth)
    with open(OUT, encoding="utf-8") as f:
        merged = json.load(f)
    ds = sorted(merged)
    print(f"落盘 {OUT}: 共 {len(merged)} 天（{ds[0]}~{ds[-1]}），较写前新增 {n_new - n_old} 天")
    for d in ds[-3:]:
        print(f"  {d}: {merged[d]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
