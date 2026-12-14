#!/usr/bin/env python3
"""拦截效能审计 (Shadow-Intercept Log 消费端)
=========================================
消费 data/runtime/plan_conflicts/*.json（auto_executor P4 拦截快照），
回溯拦截价 → T+5/10/20 交易日真实收盘，量化人工干预（禁买/禁卖）的避坑率。

接入：weekly_full_pipeline.py 步骤 0_audit（warn-only）。
产物：data/runtime/plan_conflicts/audit_<date>.json（供周报 brief 消费）。

2026-12-05 v2：
- 交易日历模块级缓存（原先逐条网络拉取）
- 多周期 T+5/10/20 维度（区分短线噪声 vs 中线趋势判断）
- 产物落盘 JSON（供 build_brief 消费，不再只打控制台）

2026-12-14 v3（首批 T+5 样本出数日）：
- 取价双源：主源 stock_data（周六周更全量）缺当日 bar 时 fallback 数据湖 universe/daily
  （交易日 17:45 增量，T+0 夜间即到）；两源近窗口无除权时数值一致，审计窗口内等价。
- 已知限制：样本窗口跨除权日时两源口径分叉（池=前复权 / 湖=不复权），
  主源优先可保证同源比较，仅 fallback 日与主源混用时需除权校验。
- 同意图重复拦截记录去重（同日同票同动作同价只计 1 样本）。
"""
import os
import sys
import json
import glob
import pandas as pd
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis.service import get_trading_days

CONFLICTS_DIR = os.path.join(WORKSPACE, "data", "runtime", "plan_conflicts")
STOCK_DATA_DIR = os.path.join(WORKSPACE, "data", "stock_data")
# 2026-12-14 新增：备用取价源。stock_data 由 universe-weekly-refresh 周六全量补拉（日频滞后到周一）,
# 数据湖 universe/daily 由 data-lake-daily-increment 交易日 17:45 逐日更新（T+0 夜间即到）。
# stock_data 缺当日 bar 时 fallback 数据湖，避免审计样本无谓延迟 1-3 天。
LAKE_DATA_DIR = os.path.join(WORKSPACE, "data", "universe", "daily")

HORIZONS = (5, 10, 20)

# ---- 交易日历模块级缓存（v2：每次进程只拉一次网络） ----
_TRADING_DAYS_CACHE = None
_CALENDAR_UNAVAILABLE = False


def _get_trading_days_cached():
    global _TRADING_DAYS_CACHE, _CALENDAR_UNAVAILABLE
    if _TRADING_DAYS_CACHE is not None:
        return _TRADING_DAYS_CACHE
    if _CALENDAR_UNAVAILABLE:
        return None
    days = get_trading_days()
    if not days:
        print("⚠️ 交易日历不可得，本次审计跳过收益回溯")
        _CALENDAR_UNAVAILABLE = True
        return None
    _TRADING_DAYS_CACHE = days
    return days


# ---- 行情收盘价缓存（v2：同票多 horizon 只读一次 CSV） ----
_CLOSE_CACHE = {}


def _get_close(sym, date_str):
    """取指定票指定日期收盘价；主源 stock_data，缺 bar 时 fallback 数据湖；两源皆无返回 None。"""
    key = (sym, date_str)
    if key in _CLOSE_CACHE:
        return _CLOSE_CACHE[key]
    val = None
    for data_dir in (STOCK_DATA_DIR, LAKE_DATA_DIR):
        csv_path = os.path.join(data_dir, f"{sym}.csv")
        if not os.path.exists(csv_path):
            continue
        try:
            df = pd.read_csv(csv_path)
            df["date"] = df["date"].astype(str)
            row = df[df["date"] == date_str]
            val = float(row["close"].iloc[0]) if not row.empty else None
        except Exception:
            val = None
        if val is not None:
            break  # 主源命中即停；否则试下一源（数据湖）
    _CLOSE_CACHE[key] = val
    return val


def load_conflicts():
    """加载所有拦截冲突日志（跳过审计产物自身与备份文件；去重）。"""
    all_conflicts = []
    seen = set()
    fps = sorted(glob.glob(os.path.join(CONFLICTS_DIR, "*.json")))
    for fp in fps:
        base = os.path.basename(fp)
        if base.startswith("audit_") or base.endswith(".bak"):
            continue
        date_str = base.replace(".json", "")
        try:
            with open(fp, "r", encoding="utf-8") as f:
                data = json.load(f)
                for entry in data:
                    entry["intercept_date"] = date_str
                    # 去重：同一拦截日同票同动作同价 = 同一意图被重复消费记录
                    # （如 12-05 两条 09:15/09:16 记录来自同一意图的两轮消费校验），
                    # 不去重会双倍计入样本并把避坑率/均值同权重复。
                    dedup_key = (entry["intercept_date"], entry.get("symbol"),
                                 entry.get("action"), entry.get("intercept_price"))
                    if dedup_key in seen:
                        continue
                    seen.add(dedup_key)
                    all_conflicts.append(entry)
        except Exception as e:
            print(f"⚠️ 读取 {fp} 失败: {e}")
    return all_conflicts


def get_future_return(sym, start_date, start_price, horizon=5):
    """计算拦截后 N 个交易日的收益率；日历/行情不可得返回 (None, None)。

    锚点语义：intercept_date 可能是非交易日（手工验证/周末触发产生拦截记录），
    此时锚定其后最近交易日（意向实际会成交的时点），否则样本永久不可回溯。
    """
    all_days = _get_trading_days_cached()
    if not all_days:
        return None, None
    try:
        try:
            start_idx = all_days.index(start_date)
        except ValueError:
            # 非交易日锚点：回退到其后最近交易日（bisect_right = 首个 > start_date 的位置）
            import bisect
            start_idx = bisect.bisect_right(all_days, start_date)
            if start_idx >= len(all_days):
                return None, None
        end_idx = start_idx + horizon
        # horizon 超出日历尾部：终点被截断，T+5 语义不成立 → 拒绝给出半截收益
        if end_idx > len(all_days) - 1:
            return None, None
        end_date = all_days[end_idx]
    except (ValueError, IndexError):
        return None, None
    end_price = _get_close(sym, end_date)
    if end_price is None or not start_price:
        return None, None
    return (end_price / start_price - 1), end_date


def is_correct_direction(action, ret):
    """避坑判定：买入拦截后跌 = 避坑；卖出拦截后涨 = 避坑。"""
    return (action == "买入" and ret < 0) or (action == "卖出" and ret > 0)


def analyze_intercept_performance():
    conflicts = load_conflicts()
    rows = []
    for c in conflicts:
        sym = c.get("symbol")
        action = c.get("action")
        price = c.get("intercept_price")
        date = c.get("intercept_date")
        if not sym or not action or price is None or not date:
            continue  # 脏记录跳过（缺快照的旧格式）
        per_horizon = {}
        for h in HORIZONS:
            ret, end_date = get_future_return(sym, date, price, horizon=h)
            per_horizon[h] = {"ret": ret, "end_date": end_date}
        rows.append({
            "date": date, "symbol": sym, "name": c.get("name", ""),
            "action": action, "price": price,
            "at": c.get("at", ""),
            "horizons": per_horizon,
        })

    # 汇总（逐 horizon 统计）
    summary = {}
    for h in HORIZONS:
        valid = [r for r in rows if r["horizons"][h]["ret"] is not None]
        if valid:
            correct = sum(1 for r in valid if is_correct_direction(r["action"], r["horizons"][h]["ret"]))
            avg_ret = sum(r["horizons"][h]["ret"] for r in valid) / len(valid)
            summary[str(h)] = {
                "total": len(valid), "correct": correct,
                "avoid_rate": round(correct / len(valid), 4),
                "avg_ret": round(avg_ret, 6),
            }
        else:
            summary[str(h)] = {"total": 0, "correct": 0, "avoid_rate": None, "avg_ret": None}

    result = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "summary": summary,
        "rows": rows,
    }

    # 产物落盘（供周报 brief 消费；带行数防倒退不适用——每次全量重算幂等）
    out_path = os.path.join(CONFLICTS_DIR, f"audit_{datetime.now().strftime('%Y-%m-%d')}.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    _print_report(rows, summary, out_path)
    return result


def _print_report(rows, summary, out_path):
    h5 = summary.get("5", {})
    if not rows:
        print("📭 没有找到拦截记录。")
        return
    if not h5.get("total"):
        print("⚠️ 拦截记录虽有，但暂无可回溯的后续行情（拦截未满 T+5 或数据未更新）。")
        print(f"📄 原始快照已落盘: {out_path}")
        return
    print("\n" + "=" * 40)
    print("🛡️ 拦截效能审计报告")
    print("=" * 40)
    for h in HORIZONS:
        s = summary.get(str(h), {})
        if s.get("total"):
            print(f"T+{h}: 样本 {s['total']} | 避坑率 {s['avoid_rate']:.2%} | 平均后续走势 {s['avg_ret']:+.2%}")
    print("-" * 40)
    # 按 T+5 impact 排序展示极端案例
    with_impact = [r for r in rows if r["horizons"].get(5, {}).get("ret") is not None]
    if with_impact:
        def impact(r):
            ret = r["horizons"][5]["ret"]
            return -ret if r["action"] == "买入" else ret
        rows_sorted = sorted(with_impact, key=impact, reverse=True)
        print("\n🏆 最成功的避坑 (拦截后走势最不利):")
        for r in rows_sorted[:3]:
            h5 = r["horizons"][5]
            print(f"- {r['date']} {r['symbol']} {r['action']}: 拦截价 {r['price']} -> {h5['end_date']} 走势 {h5['ret']:+.2%}")
        print("\n❌ 最严重的错失 (拦截后大幅反弹):")
        for r in rows_sorted[-3:]:
            h5 = r["horizons"][5]
            print(f"- {r['date']} {r['symbol']} {r['action']}: 拦截价 {r['price']} -> {h5['end_date']} 走势 {h5['ret']:+.2%}")
    print(f"\n📄 审计产物: {out_path}")


if __name__ == "__main__":
    analyze_intercept_performance()
