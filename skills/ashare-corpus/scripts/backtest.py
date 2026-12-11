"""信号历史统计(回测)：事件信号触发后 N 根K线的净收益、胜率、置信区间，并与同期无条件基准对比。
用法: python backtest.py [--codes ..] [--tf D,W,M] [--cost-bps 15] [--refresh] [--demo] [--no-combo]
输出: 每股一份报告 + 自选股池汇总 + 按行业汇总(同行业>=2只) + 日线事件×周/月线背景的组合统计。
口径(重要):
 - 信号在第t根K线收盘确认；入场=第t+1根开盘价；离场=第t+h根收盘价(h为持有期，单位=该周期K线)。
 - 净收益=毛收益-往返成本(默认15bp≈佣金+印花税+滑点的粗略值)。
 - 日线中若t+1开盘接近涨停(买不进)，该事件剔除；跌停卖不出、ST的5%限幅未建模。
 - 同一信号两次入选间隔至少h根K线(去重叠，降低样本自相关)。
 - 基准=同一股票同一持有期、所有K线的无条件收益；超额=信号 - 基准。
 - 未走完的最后一根周/月K线不参与回测。"""

import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import argparse
import numpy as np, pandas as pd
from common import *
from ta_lib import *

SPLIT = 0.7          # 前70%为早期样本，后30%为近期(伪样本外，仅用于检验信号是否持续)
MIN_BT = {"D": 250, "W": 100, "M": 48}


def limit_pct(code):
    if code.startswith(("688", "689", "300", "301")): return 0.20
    if code.startswith(("8", "4", "92")): return 0.30
    return 0.10


def fwd(df, h, cost, lim=None):
    o, c, n = df.open.values.astype(float), df.close.values.astype(float), len(df)
    r = np.full(n, np.nan)
    if n <= h + 1: return r
    t = np.arange(0, n - h)                       # 保证 t+h <= n-1
    r[t] = c[t + h] / o[t + 1] - 1 - cost
    if lim is not None:                           # 开盘接近涨停：近似认为买不进
        r[t[(o[t + 1] / c[t] - 1) >= lim - 0.003]] = np.nan
    return r


def spaced(idx, h):
    keep, last = [], -10**9
    for i in idx:
        if i - last >= h: keep.append(i); last = i
    return np.array(keep, dtype=int)


def collect(df, code, tf, cost):
    split, lim = int(len(df) * SPLIT), (limit_pct(code) if tf == "D" else None)
    evs = {s: fn(df).fillna(False).astype(bool).values for s, fn in EVENTS.items()}
    out, base = {}, {}
    for h in HORIZONS[tf]:
        ret = fwd(df, h, cost, lim); valid = ~np.isnan(ret)
        ia = np.flatnonzero(valid)
        base[h] = (ret[ia], ret[ia[ia >= split]])
        for s, ev in evs.items():
            k = spaced(np.flatnonzero(ev & valid), h)
            out[(s, h)] = (ret[k], ret[k[k >= split]])
    return out, base


def wilson(k, n, z=1.96):
    if n == 0: return np.nan, np.nan
    p, den = k / n, 1 + z * z / n
    c, m = (p + z * z / (2 * n)) / den, z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return c - m, c + m


def summarize(ev, ev_rc, base, base_rc):
    n = len(ev)
    r = dict(n=n, n_recent=len(ev_rc), base_win=float((base > 0).mean()) if len(base) else np.nan,
             base_mean=float(base.mean()) if len(base) else np.nan)
    if n:
        pos, neg = ev[ev > 0], ev[ev <= 0]
        lo, hi = wilson(len(pos), n)
        r.update(win=len(pos) / n, mean=float(ev.mean()), median=float(np.median(ev)),
                 plr=float(pos.mean() / abs(neg.mean())) if len(pos) and len(neg) and neg.mean() != 0 else np.nan,
                 p10=float(np.percentile(ev, 10)), win_lo=lo, win_hi=hi)
    if len(ev_rc):
        r.update(win_recent=float((ev_rc > 0).mean()), mean_recent=float(ev_rc.mean()))
    return r


def mark(s):
    if s["n"] < 30 or "win" not in s: return ""
    return "★" if s["win_lo"] > s["base_win"] else ("▼" if s["win_hi"] < s["base_win"] else "")


def collect_combo(df, ctx, code, cost):
    """日线事件 × 高周期背景。基准=该背景下所有日线的无条件收益(背景本身会改变基准胜率，必须对它比较)。"""
    split, lim = int(len(df) * SPLIT), limit_pct(code)
    evs = {s: fn(df).fillna(False).astype(bool).values for s, fn in EVENTS.items()}
    res = {}
    for cn in ctx.columns:
        cv, out, base = ctx[cn].values.astype(bool), {}, {}
        for h in COMBO_H:
            ret = fwd(df, h, cost, lim); valid = ~np.isnan(ret)
            ia = np.flatnonzero(valid & cv)
            base[h] = (ret[ia], ret[ia[ia >= split]])
            for s, ev in evs.items():
                k = spaced(np.flatnonzero(ev & cv & valid), h)
                out[(s, h)] = (ret[k], ret[k[k >= split]])
        res[f"D|{cn}"] = (out, base)
    return res


def table(stats, hs, mh, u):
    head = "| 信号 | " + " | ".join(f"{h}{u}后 n/胜率/均值" for h in hs) + f" | {mh}{u}后·近30%时段 n/胜率/均值 |"
    rows = [head, "|---|" + "---|" * (len(hs) + 1)]
    for s in EVENTS:
        cells = []
        for h in hs:
            x = stats.get((s, h))
            cells.append("-" if not x or not x["n"] else
                         f"{x['n']}/{x['win']*100:.0f}%/{x['mean']*100:+.1f}%{mark(x)}")
        x = stats.get((s, mh))
        rc = "-" if not x or not x.get("n_recent") else f"{x['n_recent']}/{x['win_recent']*100:.0f}%/{x['mean_recent']*100:+.1f}%"
        rows.append(f"| {s} | " + " | ".join(cells) + f" | {rc} |")
    base = " ; ".join(f"{h}{u}后 基准胜率{_b(stats, h)}" for h in hs)
    return "\n".join(rows) + f"\n\n基准: {base}\n"


def _b(stats, h):
    for (s, hh), x in stats.items():
        if hh == h and not np.isnan(x["base_win"]):
            return f"{x['base_win']*100:.0f}%/均值{x['base_mean']*100:+.1f}%"
    return "NA"


NOTE = """
## 解读须知
- 胜率必须和基准比较：A股多数时段上涨K线占比本身就不低，高胜率不等于信号有效。组合统计的基准是"该背景下全部日线"，
  因为背景(如周线偏多)本身就会抬高基准，只有相对背景基准的超额才算信号的贡献。
- ★ = 样本≥30且胜率95%置信区间下限高于基准；▼ = 区间上限低于基准。本表有18个信号、多个持有期、多个背景，
  纯随机也会出现若干★，应优先看：近30%时段是否仍一致、本股/同行业/样本池是否一致、均值是否同向。
- 同行业与样本池的合并样本更大，但同一天同行业个股走势高度相关，真实有效样本小于n，置信区间偏乐观。
- 样本为当前自选股的历史，存在选择/幸存者偏差；行情风格(牛熊)会显著影响结果。
- 成本为粗略假设(往返15bp)；未建模跌停卖不出、停牌、ST限幅、冲击成本。
- 这是历史统计描述，不是预测，不构成投资建议。
"""


def save_stats(con, code, key, stats, bars, start, end):
    con.execute("DELETE FROM signal_stats WHERE code=? AND tf=?", (code, key))
    g = lambda x, k: None if k not in x or x[k] is None or (isinstance(x[k], float) and np.isnan(x[k])) else x[k]
    for (s, h), x in stats.items():
        con.execute("INSERT INTO signal_stats VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (code, key, s, h, x["n"], g(x, "win"), g(x, "mean"), g(x, "median"), g(x, "plr"), g(x, "p10"),
                     g(x, "base_win"), g(x, "base_mean"), g(x, "win_lo"), g(x, "win_hi"),
                     x["n_recent"], g(x, "win_recent"), g(x, "mean_recent"), bars, start, end, now()))


def render_parts(unit_stats, meta):
    parts = []
    for tf in "DWM":
        if tf in unit_stats:
            parts.append(f"## {TF_NAME[tf]}（{meta.get(tf, '')}）\n" + table(unit_stats[tf], HORIZONS[tf], MAIN_H[tf], UNIT[tf]))
    for cn in CONTEXTS:
        if f"D|{cn}" in unit_stats:
            parts.append(f"## 组合：日线事件 × {cn}\n（背景取上一根已走完的周/月线；基准=该背景下全部日线）\n"
                         + table(unit_stats[f"D|{cn}"], COMBO_H, 5, "日"))
    return parts


def acc_add(groups, gnames, key, out, base):
    for g in gnames:
        G = groups.setdefault(g, {}).setdefault(key, {"ev": {}, "base": {}})
        for k, (ev, rc) in out.items():
            e = G["ev"].setdefault(k, [[], []]); e[0].append(ev); e[1].append(rc)
        for h, (b, brc) in base.items():
            e = G["base"].setdefault(h, [[], []]); e[0].append(b); e[1].append(brc)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes"); ap.add_argument("--tf", default="D,W,M")
    ap.add_argument("--cost-bps", type=float, default=15); ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--demo", action="store_true"); ap.add_argument("--no-combo", action="store_true")
    a = ap.parse_args()
    cost, tfs = a.cost_bps / 1e4, a.tf.split(",")
    wl = watchlist()
    if a.codes:
        known = {w["code"]: w for w in wl}
        wl = [known.get(c, {"code": c, "name": "", "industry": ""}) for c in a.codes.split(",")]
    con, groups, members = db(), {}, {}
    for w in wl:
        code = w["code"]
        try:
            daily = get_daily(code, a.demo, refresh=a.refresh or not (ROOT / "raw/kline" / f"{code}.csv").exists())
            daily = daily.dropna(subset=["close"]).reset_index(drop=True)
        except Exception as e:
            print(code, "K线获取失败:", e); continue
        gnames = ["POOL"] + ([f"IND:{w['industry']}"] if w["industry"] else [])
        for g in gnames: members.setdefault(g, []).append(code)
        units, meta = {}, {}
        for tf in tfs:
            bars, complete = resample(daily, tf)
            if not complete: bars = bars.iloc[:-1]
            if len(bars) < MIN_BT[tf]:
                print(f"{code} {TF_NAME[tf]}K线不足{MIN_BT[tf]}根，跳过"); continue
            bars = add_indicators(bars)
            units[tf] = (*collect(bars, code, tf, cost), len(bars), bars.date.iloc[0], bars.date.iloc[-1])
            meta[tf] = f"{bars.date.iloc[0]} ~ {bars.date.iloc[-1]}，{len(bars)}根"
            if tf == "D" and not a.no_combo:
                ctx = context_frame(daily)
                for key, (o, b) in collect_combo(bars, ctx, code, cost).items():
                    units[key] = (o, b, len(bars), bars.date.iloc[0], bars.date.iloc[-1])
        unit_stats = {}
        for key, (out, base, nb, st, en) in units.items():
            stats = {k: summarize(ev, rc, *base[k[1]]) for k, (ev, rc) in out.items()}
            unit_stats[key] = stats
            save_stats(con, code, key, stats, nb, st, en)
            acc_add(groups, gnames, key, out, base)
        if unit_stats:
            end = daily.date.iloc[-1]
            body = (f"# {w['name']}({code}) 信号历史统计 (数据至 {end})\n\n行业: {w['industry'] or 'NA'}；成本假设 往返{a.cost_bps:.0f}bp；"
                    f"入场=信号次根开盘，离场=持有期末收盘。\n\n" + "\n".join(render_parts(unit_stats, meta)) + NOTE)
            save_doc(con, f"backtest:{code}", "backtest", f"{w['name']}({code}) 信号历史统计", body,
                     ticker=code, published_at=end, as_of=end, source="本地回测", source_level="derived")
        con.commit()
    if a.codes:
        print("指定了 --codes：仅更新个股，不更新样本池/行业汇总(避免用子集覆盖全量统计)"); return
    # 样本池/行业汇总：把组内所有个股的事件合并
    con.execute("DELETE FROM signal_stats WHERE code='POOL' OR code LIKE 'IND:%'")
    cat = lambda L: np.concatenate(L) if L else np.array([])
    n_ind = 0
    for g, tfd in groups.items():
        if g.startswith("IND:") and len(members[g]) < 2: continue
        unit_stats = {}
        for key, G in tfd.items():
            stats = {k: summarize(cat(e[0]), cat(e[1]), cat(G["base"][k[1]][0]), cat(G["base"][k[1]][1]))
                     for k, e in G["ev"].items()}
            save_stats(con, g, key, stats, 0, "", ""); unit_stats[key] = stats
        label = "自选股池" if g == "POOL" else f"行业「{g[4:]}」"
        n_ind += g != "POOL"
        save_doc(con, f"backtest:{g}", "backtest", f"{label} 信号历史统计汇总",
                 f"# {label} 信号历史统计汇总\n\n成员({len(members[g])}只): {', '.join(members[g])}；成本假设 往返{a.cost_bps:.0f}bp。\n\n"
                 + "\n".join(render_parts(unit_stats, {})) + NOTE,
                 published_at=now()[:10], as_of=now()[:10], source="本地回测", source_level="derived")
    con.commit(); print(f"回测完成: {len(wl)} 只, 周期 {tfs}, 行业汇总 {n_ind} 个")


if __name__ == "__main__":
    main()
