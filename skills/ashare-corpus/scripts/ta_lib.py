"""技术分析核心库：K线获取/缓存、周月线重采样、指标、文字信号、事件信号注册表、统计查询。"""
import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis"), os.path.dirname(os.path.abspath(__file__))):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import time, datetime as dt
import numpy as np, pandas as pd
from common import ROOT

COLS = {"日期": "date", "开盘": "open", "收盘": "close", "最高": "high", "最低": "low",
        "成交量": "volume", "成交额": "amount", "涨跌幅": "pct", "换手率": "turnover"}
YEARS = 8                                   # 拉取历史年数(周/月线与回测需要较长历史)
TF_NAME = {"D": "日线", "W": "周线", "M": "月线"}
UNIT = {"D": "日", "W": "周", "M": "月"}
MIN_BARS = {"D": 60, "W": 30, "M": 24}      # 生成快照所需最少K线数
HORIZONS = {"D": (3, 5, 10, 20), "W": (2, 4, 8, 13), "M": (1, 3, 6)}   # 回测持有期(根K线)
MAIN_H = {"D": 5, "W": 4, "M": 3}           # 快照中展示的主持有期


# ---------- K线 ----------
def load_kline(code, demo=False):
    if demo:  # 无网络时的合成数据，仅用于自测
        rng = np.random.default_rng(int(code))
        n = 2000
        c = 20 * np.exp(np.cumsum(rng.normal(0.0002, 0.02, n)))
        o = np.r_[c[0], c[:-1]] * (1 + rng.normal(0, 0.004, n))
        df = pd.DataFrame({"date": pd.bdate_range(end=dt.date.today(), periods=n).strftime("%Y-%m-%d"),
                           "open": o, "close": c, "high": np.maximum(o, c) * 1.01,
                           "low": np.minimum(o, c) * 0.99, "volume": rng.integers(1e5, 5e5, n).astype(float)})
        df["pct"] = df.close.pct_change() * 100
        return df
    # 主路径：本仓 SSOT analysis.service.get_daily_hist（数据湖 → 新浪日K → pytdx → akshare 降级链）
    # 东财 push2his 在本机被代理掐死，akshare 底层正是调它，故只作最后兜底
    start = (dt.date.today() - dt.timedelta(days=int(YEARS * 366))).strftime("%Y%m%d")
    err = None
    try:
        from analysis.service import get_daily_hist as _ssot_daily
        df = _ssot_daily(code, code, start_date=start)
        if df is not None and len(df) > 0:
            out = pd.DataFrame()
            for src, dst in (("date", "date"), ("open", "open"), ("high", "high"),
                             ("low", "low"), ("close", "close"), ("volume", "volume")):
                if src in df.columns:
                    out[dst] = df[src]
            if "date" in out.columns:
                out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
            if "close" in out.columns:
                out["pct"] = out["close"].pct_change() * 100
            return out[[c for c in COLS.values() if c in out.columns]].reset_index(drop=True)
    except Exception as e:
        err = e
    # 兜底：akshare 直调（仅当 SSOT 不可用时）
    import akshare as ak
    for i in range(2):
        try:
            raw = ak.stock_zh_a_hist(symbol=code, period="daily", start_date=start,
                                     end_date=dt.date.today().strftime("%Y%m%d"), adjust="qfq")
            raw = raw.rename(columns=COLS)
            raw["date"] = raw["date"].astype(str).str[:10]
            return raw[[c for c in COLS.values() if c in raw.columns]]
        except Exception as e:
            err = e; time.sleep(2 * (i + 1))
    raise RuntimeError(f"{code} 拉取失败: {err}")


def get_daily(code, demo=False, refresh=True):
    """前复权日K。前复权价格会随除权而整体改变，因此 refresh 时整段重拉，不做增量拼接。"""
    cache = ROOT / "raw" / "kline" / f"{code}.csv"
    if not demo and not refresh and cache.exists():
        return pd.read_csv(cache, dtype={"date": str})
    df = load_kline(code, demo)
    if not demo:
        cache.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(cache, index=False)
    return df


def resample(daily, tf, today=None):
    """日K -> 周K(周五为周末)/月K。返回 (bars, complete)。
    complete: 最后一根是否已走完。保守判定：周期结束日已过，或最后交易日恰为周期末日。"""
    if tf == "D":
        return daily.reset_index(drop=True).copy(), True
    today = today or dt.date.today()
    d = daily.copy()
    per = pd.to_datetime(d["date"]).dt.to_period("W-FRI" if tf == "W" else "M")
    out = d.groupby(per, sort=True).agg(date=("date", "last"), open=("open", "first"),
                                        high=("high", "max"), low=("low", "min"),
                                        close=("close", "last"), volume=("volume", "sum")).reset_index(drop=True)
    out["pct"] = out.close.pct_change() * 100
    end = per.iloc[-1].end_time.date()
    last = dt.date.fromisoformat(str(out.date.iloc[-1]))
    return out, (end < today or last >= end)


# ---------- 指标 ----------
def add_indicators(df):
    df = df.copy()
    c, h, l, v = df.close, df.high, df.low, df.volume
    for n in (5, 10, 20, 60, 120):
        df[f"ma{n}"] = c.rolling(n).mean()
    df["dif"] = c.ewm(span=12, adjust=False).mean() - c.ewm(span=26, adjust=False).mean()
    df["dea"] = df.dif.ewm(span=9, adjust=False).mean()
    df["macd"] = 2 * (df.dif - df.dea)                      # 国内软件口径
    d = c.diff()
    up, dn = d.clip(lower=0), -d.clip(upper=0)
    for n in (6, 14):
        df[f"rsi{n}"] = 100 - 100 / (1 + up.ewm(alpha=1 / n, adjust=False).mean()
                                      / dn.ewm(alpha=1 / n, adjust=False).mean())
    rsv = (c - l.rolling(9).min()) / (h.rolling(9).max() - l.rolling(9).min()) * 100
    df["k"] = rsv.ewm(alpha=1 / 3, adjust=False).mean()
    df["d"] = df.k.ewm(alpha=1 / 3, adjust=False).mean()
    df["j"] = 3 * df.k - 2 * df.d
    sd = c.rolling(20).std(ddof=0)
    df["boll_mid"], df["boll_up"], df["boll_lo"] = df.ma20, df.ma20 + 2 * sd, df.ma20 - 2 * sd
    pc = c.shift()
    tr = pd.concat([h - l, (h - pc).abs(), (l - pc).abs()], axis=1).max(axis=1)
    df["atr14"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    df["vol_ratio5"] = v / v.rolling(5).mean().shift()
    df["hh20"], df["ll20"] = h.rolling(20).max(), l.rolling(20).min()
    df["hh60"], df["ll60"] = h.rolling(60).max(), l.rolling(60).min()
    return df


def trend_label(df):
    r = df.iloc[-1]
    if len(df) < 26 or pd.isna(r.ma20) or pd.isna(df.ma20.iloc[-6]):
        return "NA"
    slope = r.ma20 - df.ma20.iloc[-6]
    if r.close > r.ma20 and slope > 0: return "偏多"
    if r.close < r.ma20 and slope < 0: return "偏空"
    return "震荡/分歧"


# ---------- 文字信号(描述当前状态；近3根内的交叉) ----------
def crossed(a, b, n=3):
    s = (a - b).dropna().tail(n + 1)
    for i in range(len(s) - 1, 0, -1):
        if s.iloc[i - 1] <= 0 < s.iloc[i]: return "up"
        if s.iloc[i - 1] >= 0 > s.iloc[i]: return "down"
    return None


def signals(df, tf="D"):
    u, r, out = UNIT[tf], df.iloc[-1], []
    if pd.notna(r.ma60):
        if r.ma5 > r.ma10 > r.ma20 > r.ma60: out.append("均线多头排列(MA5>MA10>MA20>MA60)")
        elif r.ma5 < r.ma10 < r.ma20 < r.ma60: out.append("均线空头排列(MA5<MA10<MA20<MA60)")
        else: out.append("均线交织，趋势不明确")
    x = crossed(df.ma5, df.ma20)
    if x: out.append(f"近3{u} MA5 {'上穿' if x == 'up' else '下穿'} MA20")
    x = crossed(df.dif, df.dea)
    if x: out.append(f"近3{u} MACD {'金叉' if x == 'up' else '死叉'}(DIF/DEA在{'零轴上方' if r.dif > 0 else '零轴下方'})")
    out.append(f"MACD 柱{'为正' if r.macd > 0 else '为负'}，DIF {'>' if r.dif > 0 else '<'} 0")
    if r.rsi14 >= 70: out.append(f"RSI14={r.rsi14:.1f}，进入超买区(≥70)")
    elif r.rsi14 <= 30: out.append(f"RSI14={r.rsi14:.1f}，进入超卖区(≤30)")
    x = crossed(df.k, df.d)
    if x: out.append(f"近3{u} KDJ {'金叉' if x == 'up' else '死叉'}(K={r.k:.1f}, D={r.d:.1f})")
    if r.j > 100: out.append(f"J={r.j:.1f}>100，短线过热")
    elif r.j < 0: out.append(f"J={r.j:.1f}<0，短线超跌")
    if r.close > r.boll_up: out.append("收盘价在布林上轨之外")
    elif r.close < r.boll_lo: out.append("收盘价在布林下轨之外")
    bw = (df.boll_up - df.boll_lo) / df.boll_mid
    if pd.notna(bw.iloc[-1]) and bw.tail(120).notna().sum() > 30 and bw.iloc[-1] <= bw.tail(120).quantile(0.1):
        out.append("布林带宽处于近120根最低10%分位(波动收敛)")
    if r.vol_ratio5 >= 2: out.append(f"放量：量比(对近5{u}均量)={r.vol_ratio5:.2f}")
    elif r.vol_ratio5 <= 0.5: out.append(f"缩量：量比={r.vol_ratio5:.2f}")
    if r.close >= r.hh20 * 0.999: out.append(f"收盘接近/创20{u}新高")
    if r.close <= r.ll20 * 1.001: out.append(f"收盘接近/创20{u}新低")
    if tf == "D" and pd.notna(r.pct) and abs(r.pct) >= 9.5:
        out.append(f"当日涨跌幅{r.pct:+.2f}%，接近涨跌停(板块不同限幅不同，需自行核对)")
    return out


# ---------- 事件信号注册表(供回测；每个返回布尔序列，True=该根K线收盘时刚触发) ----------
def _up(a, b): return (a > b) & (a.shift() <= b.shift())
def _dn(a, b): return (a < b) & (a.shift() >= b.shift())
def _first(c): c = c.fillna(False).astype(bool); return c & ~c.shift(fill_value=False)

EVENTS = {
    "MACD金叉":            lambda d: _up(d.dif, d.dea),
    "MACD零轴上金叉":      lambda d: _up(d.dif, d.dea) & (d.dif > 0),
    "MACD死叉":            lambda d: _dn(d.dif, d.dea),
    "KDJ金叉":             lambda d: _up(d.k, d.d),
    "KDJ低位金叉(D<30)":   lambda d: _up(d.k, d.d) & (d.d < 30),
    "KDJ死叉":             lambda d: _dn(d.k, d.d),
    "MA5上穿MA20":         lambda d: _up(d.ma5, d.ma20),
    "MA5下穿MA20":         lambda d: _dn(d.ma5, d.ma20),
    "均线多头排列形成":    lambda d: _first((d.ma5 > d.ma10) & (d.ma10 > d.ma20) & (d.ma20 > d.ma60)),
    "收盘上穿MA60":        lambda d: _up(d.close, d.ma60),
    "收盘跌破MA60":        lambda d: _dn(d.close, d.ma60),
    "RSI14跌入超卖(<30)":  lambda d: (d.rsi14 < 30) & (d.rsi14.shift() >= 30),
    "RSI14升入超买(>70)":  lambda d: (d.rsi14 > 70) & (d.rsi14.shift() <= 70),
    "突破布林上轨":        lambda d: _up(d.close, d.boll_up),
    "跌破布林下轨":        lambda d: _dn(d.close, d.boll_lo),
    "放量上涨(量比≥2)":    lambda d: _first((d.vol_ratio5 >= 2) & (d.pct > 0)),
    "收盘突破前20根高点":  lambda d: _first(d.close > d.hh20.shift()),
    "收盘跌破前20根低点":  lambda d: _first(d.close < d.ll20.shift()),
}


# ---------- 高周期背景(用于"日线事件 × 周/月线背景"组合) ----------
def _bull(b): return (b.close > b.ma20) & (b.ma20 > b.ma20.shift(5))
def _bear(b): return (b.close < b.ma20) & (b.ma20 < b.ma20.shift(5))

CONTEXTS = {   # 名称: (周期, 在该周期K线上计算的布尔函数)
    "周线偏多":       ("W", _bull),
    "周线偏空":       ("W", _bear),
    "周线震荡":       ("W", lambda b: b.ma20.shift(5).notna() & ~_bull(b) & ~_bear(b)),
    "周线MACD柱为正": ("W", lambda b: b.macd > 0),
    "月线偏多":       ("M", _bull),
    "月线偏空":       ("M", _bear),
}
COMBO_H = (5, 10)   # 组合统计的持有期(日)


def context_frame(daily):
    """给每根日K标注其所处的周/月线背景(布尔DataFrame，行与daily对齐，daily需为RangeIndex)。
    无前视：日K只使用日期严格早于它的、已走完的周/月K线(周五当天也只用上一周)，偏保守但与实盘应用口径一致。"""
    left = pd.DataFrame({"dt": pd.to_datetime(daily["date"]).values})
    out = pd.DataFrame(index=daily.index)
    for tf in ("W", "M"):
        names = [n for n, (t, _) in CONTEXTS.items() if t == tf]
        bars, _ = resample(daily, tf)
        if len(bars) < 8:
            for n in names: out[n] = False
            continue
        bars = add_indicators(bars)
        right = pd.DataFrame({"dt": pd.to_datetime(bars["date"]).values})
        for n in names:
            right[n] = CONTEXTS[n][1](bars).fillna(False).astype(bool).values
        m = pd.merge_asof(left, right, on="dt", allow_exact_matches=False, direction="backward")
        for n in names:
            out[n] = m[n].fillna(False).astype(bool).values
    return out


def stat_text(con, code, industry, key, name, h, u, bl="同期基准"):
    """某事件信号的历史统计文本(本股/同行业/样本池)。key 为周期('D','W','M')或组合键('D|周线偏多')。无统计返回 None。"""
    parts = []
    for who, label in ((code, "本股"), (f"IND:{industry}" if industry else None, "同行业"), ("POOL", "样本池")):
        if not who: continue
        r = con.execute("SELECT n,win,mean,median,base_win,win_lo,win_hi FROM signal_stats "
                        "WHERE code=? AND tf=? AND signal=? AND horizon=?", (who, key, name, h)).fetchone()
        if r and r[0]:
            n, w, m, md, bw, lo, hi = r
            parts.append(f"{label}: n={n}, 胜率{w*100:.0f}%[{lo*100:.0f}-{hi*100:.0f}] ({bl}{bw*100:.0f}%), "
                         f"均值{m*100:+.1f}%, 中位{md*100:+.1f}%" + ("(样本<30仅供参考)" if n < 30 else ""))
    return f"{h}{u}后 " + "；".join(parts) if parts else None
