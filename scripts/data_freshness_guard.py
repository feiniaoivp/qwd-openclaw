#!/usr/bin/env python3
"""数据新鲜度门禁 (Data Freshness Guard)

背景 / 为什么存在
----------------
2026-09-28 早盘发现：cron 生成的 `analysis/daily/{date}_dual.md` 等报告，
其「现价」实为 **上一交易日收盘价**（新浪日K 最新 bar 停在 09-24），
但报告未做任何日期新鲜度标注，消费方会把滞后数据当作当日数据使用
（典型前视偏差 / 静默使用滞后数据）。

本门禁对报告文本做静态校验：
  若报告声称的日期 D 是交易日，且报告内出现的「数据日期」明显旧于 D，
  则判定违规；若报告**完全未标注数据日期**，同样判定违规（要求显式标注）。

退出码：0 = 通过；1 = 违规（供 pipeline / cron 调用，失败仅告警不阻断主流程）。

用法
----
    python3 scripts/data_freshness_guard.py                       # 校验最新日报
    python3 scripts/data_freshness_guard.py --report <路径>
    python3 scripts/data_freshness_guard.py --quiet
"""
import os
import re
import sys
import glob
import json
import argparse
import datetime

WS = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WS, os.path.join(WS, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 常见节假日（可扩展；缺失时退化为仅周末判断）
HOLIDAYS = {
    "2026-01-01", "2026-02-16", "2026-02-17", "2026-02-18", "2026-02-19", "2026-02-20",
    "2026-04-06", "2026-05-01", "2026-06-19",  # NOTE: 需按年维护（勿误把普通交易日当假日）
    "2026-10-01", "2026-10-02", "2026-10-05", "2026-10-06", "2026-10-07",
}

DATE_RE = re.compile(r"(20\d{2})-(\d{2})-(\d{2})")


def is_trading_day(d: datetime.date) -> bool:
    if d.weekday() >= 5:
        return False
    if d.isoformat() in HOLIDAYS:
        return False
    return True


def prev_trading_day(d: datetime.date) -> datetime.date:
    p = d - datetime.timedelta(days=1)
    while not is_trading_day(p):
        p -= datetime.timedelta(days=1)
    return p


def extract_dates(text: str):
    out = []
    for m in DATE_RE.finditer(text):
        try:
            out.append(datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
        except ValueError:
            pass
    return out


def check_report(path: str):
    """返回 (ok, messages)"""
    msgs = []
    if not os.path.exists(path):
        return False, [f"报告不存在: {path}"]

    with open(path, "r", encoding="utf-8") as f:
        text = f.read()

    base = os.path.basename(path)
    m = DATE_RE.search(base)
    if not m:
        return False, [f"无法从文件名解析报告日期: {base}"]
    report_date = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))

    if not is_trading_day(report_date):
        return True, [f"{report_date} 非交易日，跳过新鲜度校验（预期产出空/免责报告）"]

    # 优先读取显式标注的数据日期（支持多种格式）
    #   ① `数据日期: YYYY-MM-DD` / `数据日期：YYYY-MM-DD`
    #   ② Markdown 表格 `| 数据日期 | YYYY-MM-DD |`
    #   ③ `数据日期：YYYY-MM-DD |` 等混合
    # (2026-09-28 修复：旧版只支持冒号式，导致表格型报告被误报为「未标注」)
    data_date = None
    explicit = False
    dm = re.search(
        r"数据日期[\s:：|]+(20\d{2}-\d{2}-\d{2})",
        text,
    )
    if dm:
        data_date = datetime.date.fromisoformat(dm.group(1))
        explicit = True
    else:
        # 兼容旧报告：把正文中出现（且非标题/非未来）的最近日期视为数据日期线索，
        # 仅用于生成更精确的告警。
        # ⚠️ 2026-10-16 修复：此回退**不是**通过依据（下方仍判“未标注”失败），
        # 也不得被用作「数据滞后」判据——正文引用（memory/2026-10-13.md 等文件路径
        # 日期、周度小结区间）曾被误读为数据日期 → 误报滞后 2 天（review.md 案例）。
        # 显式标注才是唯一判据。
        dates = extract_dates(text)
        others = [d for d in dates if d != report_date and d <= report_date]
        data_date = max(others) if others else None
        explicit = False

    if data_date is None:
        msgs.append(
            f"❌ 报告未标注数据日期（无法确认现价/指标基于哪个交易日）\n"
            f"   文件: {path}\n"
            f"   报告日期={report_date}（交易日）\n"
            f"   修复：在报告头部显式写入 `数据日期: YYYY-MM-DD`，"
            f"并在 data_date < 上一交易日时输出告警。"
        )
        return False, msgs

    if not explicit:
        # 有日期线索但无显式标注 → 按“未标注”判失败（并附线索供修复），
        # 绝不拿线索日期去判滞后（避免路径/引用日期误报）。
        msgs.append(
            f"❌ 报告未标注数据日期（仅从正文推断到 {data_date}，未显式标注，不作依据）\n"
            f"   文件: {path}\n"
            f"   报告日期={report_date}（交易日）\n"
            f"   修复：在报告头部显式写入 `数据日期: YYYY-MM-DD`。"
        )
        return False, msgs

    expected = prev_trading_day(report_date)

    if data_date < expected:
        lag = (expected - data_date).days
        msgs.append(
            f"❌ 数据滞后：报告日期={report_date}，数据日期={data_date}"
            f"（应至少为 {expected}，滞后 {lag} 天）\n"
            f"   文件: {path}\n"
            f"   风险：现价/指标基于滞后数据，消费方会误判为当日行情。"
        )
        return False, msgs

    msgs.append(f"✅ {base}: 报告日期={report_date}, 数据日期={data_date} (OK)")
    return True, msgs


# --- breadth history 新鲜度（12-05 心跳补：审查发现的仪器盲区）----------------
BREADTH_PATH = os.path.join(WS, "data", "market_breadth_history.json")


def check_breadth_history():
    """校验 data/market_breadth_history.json 最新条目是否跟得上最近交易日。

    背景：breadth-history-weekly（周六 08:00 自然跑）长时间静默失败时全链路无告警；
    该产物只喂回测链路，断档不伤盘中，但无仪器 = 静默断档。
    规则：最新条目 >= 最近已收盘交易日，否则告警（返回 1）。
    """
    if not os.path.exists(BREADTH_PATH):
        print(f"❌ breadth history 文件不存在: {BREADTH_PATH}")
        return 1
    try:
        with open(BREADTH_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:  # noqa: BLE001
        print(f"❌ breadth history 解析失败 ({e}): {BREADTH_PATH}")
        return 1

    keys = list(data.keys()) if isinstance(data, dict) else []
    dates = []
    for k in keys:
        try:
            dates.append(datetime.date.fromisoformat(str(k)[:10]))
        except ValueError:
            continue
    if not dates:
        print("❌ breadth history 无可用日期条目")
        return 1

    latest = max(dates)
    now = datetime.datetime.now()
    today = now.date()
    # 🟠 口径修正（12-18）：breadth history 是**周更**产物（cron `breadth-data-lake-incremental`
    # 排程 `0 6 * * 6`，周六 06:00 跑，早于当日收盘 → 拉到的是**上周五**收盘数据）。
    # 原实现按「最近已收盘交易日」要求 → 每周必然误报滞后（12-18 实测：最新=12-11，误报「应至少为 12-18，滞后 7 天」；
    # 12-12 那次恰好临界通过只是巧合）。
    # 正确预期 = **最近一次周更跑完后应得的最新交易日**：
    #   上次周更（周六 06:00）→ 当日收盘尚未发生 → 取该周六的**上一个交易日**（= 上周五）
    #   下次周更（周六 06:00）→ 上周五收盘已完成 → 取该周六的**上一个交易日**
    # 统一算法：取「最近一个已过去的周六 06:00」作为周更点，其对应的数据交易日 = 该周六的上一交易日。
    # （口径计算抽到 _breadth_expected_ref，自测与主逻辑共用单点，避免两处分叉）
    ref, weekly_run = _breadth_expected_ref(today, now.hour)
    if latest < ref:
        lag = (ref - latest).days
        print(
            f"❌ breadth history 滞后：最新条目={latest}，应至少为 {ref}（滞后 {lag} 天）\n"
            f"   文件: {BREADTH_PATH}\n"
            f"   风险：周六 08:00 周更静默截断时回测链路无数据可用。\n"
            f"   口径：breadth 为周更产物（cron `0 6 * * 6`），最近周更点={weekly_run}（周六），对应数据交易日={ref}"
        )
        return 1
    print(
        f"✅ market_breadth_history.json: 最新交易日={latest} "
        f"(OK, 周更口径预期≥{ref}, 最近周更点={weekly_run})"
    )
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", help="指定报告路径；缺省则校验最新日报")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()

    breadth_rc = check_breadth_history()

    if args.report:
        targets = [args.report]
    else:
        daily_dir = os.path.join(WS, "analysis", "daily")
        today = datetime.date.today()
        targets = []
        for pat in (f"{today.isoformat()}_*.md", f"{today.isoformat()}.md"):
            targets.extend(glob.glob(os.path.join(daily_dir, pat)))
        # 回退：最近一份日报
        if not targets and os.path.isdir(daily_dir):
            cands = sorted(glob.glob(os.path.join(daily_dir, "20*_*.md")))
            if cands:
                targets = [cands[-1]]

    if not targets:
        print("⚠️ 未找到可校验的日报（跳过）")
        return breadth_rc

    all_ok = True
    for t in targets:
        ok, msgs = check_report(t)
        all_ok = all_ok and ok
        if not args.quiet or not ok:
            for m in msgs:
                print(m)

    if not all_ok:
        return 1
    return breadth_rc


# --- 自测（12-18 新增：防周更口径回归）---------------------------------------
def _breadth_expected_ref(today: datetime.date, now_hour: int) -> datetime.date:
    """抽出 breadth 周更口径计算（供自测复用）。

    口径：breadth history 是周更产物（cron `0 6 * * 6`，周六 06:00 跑，早于当日收盘）
    → 最近一个已过去的周六 06:00 为周更点，对应数据交易日 = 该周六的上一交易日。
    """
    weekly_run = today - datetime.timedelta(days=(today.weekday() - 5) % 7)
    if weekly_run > today or (weekly_run == today and now_hour < 6):
        weekly_run -= datetime.timedelta(days=7)
    return prev_trading_day(weekly_run), weekly_run


def _selftest() -> int:
    cases = []
    # 周五 12-18 → 最近周更点=12-12(周六) → 数据交易日=12-11(周五)
    ref, wk = _breadth_expected_ref(datetime.date(2026, 12, 18), 22)
    cases.append(("周五→上周五", ref == datetime.date(2026, 12, 11), f"ref={ref}"))
    cases.append(("周更点=周六12-12", wk == datetime.date(2026, 12, 12), f"wk={wk}"))
    # 周六 12-19 06:00 前 → 本次周更未跑 → 上周更点=12-12 → ref=12-11
    ref, wk = _breadth_expected_ref(datetime.date(2026, 12, 19), 5)
    cases.append(("周六凌晨→上周更点", wk == datetime.date(2026, 12, 12), f"wk={wk}"))
    # 周六 12-19 06:00 后 → 本次周更已跑（周六早于收盘→拉到上周五）→ ref 仍=12-11
    ref, wk = _breadth_expected_ref(datetime.date(2026, 12, 19), 6)
    cases.append(("周六06点后→当日周更", wk == datetime.date(2026, 12, 19), f"wk={wk}"))
    cases.append(("周六口径→周五数据", ref == datetime.date(2026, 12, 18), f"ref={ref}"))
    # 周一 12-21 → 最近周更点=12-19(周六) → ref=12-18(周五)
    ref, wk = _breadth_expected_ref(datetime.date(2026, 12, 21), 10)
    cases.append(("周一→上周五", ref == datetime.date(2026, 12, 18), f"ref={ref}"))

    passed = sum(1 for _, ok, _ in cases if ok)
    for name, ok, detail in cases:
        print(f"{'✅' if ok else '❌'} {name}: {detail}")
    print(f"\n自测: {passed}/{len(cases)} 通过")
    return 0 if passed == len(cases) else 1


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    sys.exit(main())
