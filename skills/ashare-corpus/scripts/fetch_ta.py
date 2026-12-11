"""技术指标语料：日K(前复权) -> 日/周/月三周期指标与信号 -> 多周期技术快照入库。
用法: python fetch_ta.py [--codes 600519,000001] [--force] [--demo]
只做客观描述，不给买卖建议。事件信号会附带 backtest.py 产出的历史统计。"""

import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import argparse, random, time
import pandas as pd
from common import *
from ta_lib import *


def fmt(x, n=2): return "NA" if pd.isna(x) else f"{x:.{n}f}"


def section(con, code, industry, tf, df, complete, ctx_active=None):
    r, u = df.iloc[-1], UNIT[tf]
    note = "" if complete else f"；本{u}尚未走完，以下为阶段性状态，信号可能变化"
    lines = [f"## {TF_NAME[tf]}（截至 {r.date}{note}）", f"趋势标签(规则): {trend_label(df)}", "",
             f"- 收盘 {fmt(r.close)}，涨跌幅 {fmt(r.pct)}%，量比(5{u}) {fmt(r.vol_ratio5)}",
             f"- MA5/10/20/60/120: {fmt(r.ma5)} / {fmt(r.ma10)} / {fmt(r.ma20)} / {fmt(r.ma60)} / {fmt(r.ma120)}",
             f"- MACD: DIF {fmt(r.dif, 3)}, DEA {fmt(r.dea, 3)}, 柱 {fmt(r.macd, 3)}",
             f"- RSI6/RSI14: {fmt(r.rsi6, 1)} / {fmt(r.rsi14, 1)}",
             f"- KDJ: K {fmt(r.k, 1)}, D {fmt(r.d, 1)}, J {fmt(r.j, 1)}",
             f"- BOLL(20,2): 上 {fmt(r.boll_up)} / 中 {fmt(r.boll_mid)} / 下 {fmt(r.boll_lo)}",
             f"- ATR14: {fmt(r.atr14)}（约占收盘价 {fmt(r.atr14 / r.close * 100)}%）",
             f"- 近20{u}区间: {fmt(r.ll20)} ~ {fmt(r.hh20)}；近60{u}区间: {fmt(r.ll60)} ~ {fmt(r.hh60)}",
             "", "状态与信号(规则触发，仅为客观描述):"]
    lines += [f"- {s}" for s in signals(df, tf)]
    fired = [n for n, fn in EVENTS.items() if bool(fn(df).fillna(False).iloc[-1])]
    lines += ["", f"本根K线刚触发的事件信号及历史统计（主持有期{MAIN_H[tf]}{u}，净收益已扣成本）:"]
    for n in fired:
        lines.append(f"- 【{n}】" + (stat_text(con, code, industry, tf, n, MAIN_H[tf], u) or "尚无回测统计(运行 backtest.py)"))
    if not fired: lines.append("- 无")
    if tf == "D" and ctx_active is not None:
        combo = []
        for n in fired:
            for cn in ctx_active:
                t = stat_text(con, code, industry, f"D|{cn}", n, 5, "日", bl="背景基准")
                if t: combo.append(f"- 【{cn} + {n}】{t}")
        lines += ["", "组合信号历史统计(日线事件 × 周/月线背景；基准=该背景下全部日线):"] + (combo or ["- 无(今日无事件，或该组合尚无回测统计)"])
    k = 5 if tf == "D" else 3
    lines += ["", f"最近{k}根K线:", "| 日期 | 开 | 高 | 低 | 收 | 成交量 |", "|---|---|---|---|---|---|"]
    lines += [f"| {t.date} | {fmt(t.open)} | {fmt(t.high)} | {fmt(t.low)} | {fmt(t.close)} | {int(t.volume)} |"
              for t in df.tail(k).itertuples()]
    return "\n".join(lines) + "\n"


def build(con, code, name, industry, demo):
    daily = get_daily(code, demo, refresh=True).dropna(subset=["close"]).reset_index(drop=True)
    secs, labels = [], {}
    ctx = context_frame(daily)
    ctx_active = [n for n in ctx.columns if bool(ctx[n].iloc[-1])]
    for tf in "DWM":
        bars, complete = resample(daily, tf)
        if len(bars) < MIN_BARS[tf]:
            if tf == "D": raise ValueError("日K不足60根(次新股或停牌过久)")
            secs.append(f"## {TF_NAME[tf]}\n数据不足(<{MIN_BARS[tf]}根)，略。\n"); continue
        bars = add_indicators(bars)
        labels[tf] = trend_label(bars)
        secs.append(section(con, code, industry, tf, bars, complete, ctx_active if tf == "D" else None))
    vals = set(labels.values())
    reso = (f"三周期同向: {vals.pop()}" if len(labels) == 3 and len(vals) == 1 and "NA" not in vals
            else "周期存在分歧: " + " / ".join(f"{TF_NAME[k]}{v}" for k, v in labels.items()))
    last = daily.date.iloc[-1]
    reso += "\n日线当前所处背景(取上一根已走完的周/月线): " + ("、".join(ctx_active) or "无")
    head = (f"# {name}({code}) 多周期技术快照 {last}\n\n行业: {industry or 'NA'} | 前复权 | "
            f"日线数据截止(as_of): {last}\n\n## 多周期概览\n{reso}\n\n(趋势标签=收盘价相对MA20且MA20方向，机械规则，非预测)\n\n")
    tail = ("\n> 指标均由K线机械计算，滞后于价格；事件信号的历史统计来自回测，存在样本内偏差与幸存者偏差，"
            "不代表未来；不构成投资建议。口径: MACD柱=2×(DIF-DEA)，RSI为Wilder平滑，KDJ(9,3,3)，周线以周五为周末。\n")
    body = head + "\n".join(secs) + tail
    rawp = ROOT / "raw" / "ta" / f"{code}.csv"
    rawp.parent.mkdir(parents=True, exist_ok=True)
    add_indicators(daily).tail(250).round(4).to_csv(rawp, index=False)
    save_doc(con, f"ta:{code}:{last}", "ta", f"{name}({code}) 多周期技术快照 {last}", body, ticker=code,
             published_at=last, as_of=last, source="AKShare日K+本地计算", source_level="derived")
    return last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if not (a.force or a.demo or is_trade_day()):
        print("非交易日，跳过(用 --force 强制)"); return
    wl = watchlist()
    if a.codes:
        known = {w["code"]: w for w in wl}
        wl = [known.get(c, {"code": c, "name": "", "industry": ""}) for c in a.codes.split(",")]
    con, st, ok, bad = db(), load_state(), 0, []
    for w in wl:
        try:
            st.setdefault("ta", {})[w["code"]] = build(con, w["code"], w["name"], w["industry"], a.demo)
            ok += 1
        except Exception as e:
            bad.append(f"{w['code']}: {e}")
        if not a.demo: time.sleep(random.uniform(0.5, 1.5))
    con.commit(); save_state(st)
    print(f"技术快照完成 {ok}/{len(wl)}" + (f"；失败: {bad}" if bad else ""))


if __name__ == "__main__":
    main()
