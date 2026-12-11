"""技术指标语料：拉日K(前复权) -> 计算指标与信号 -> 生成'技术快照'文档入库。
用法: python fetch_ta.py [--codes 600519,000001] [--force] [--demo]
只做客观描述，不给买卖建议。"""
import os, sys
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
import argparse, random, time, datetime as dt
import numpy as np, pandas as pd
from common import *

COLS = {"日期": "date", "开盘": "open", "收盘": "close", "最高": "high", "最低": "low",
        "成交量": "volume", "成交额": "amount", "涨跌幅": "pct", "换手率": "turnover"}


def load_kline(code, demo=False):
    if demo:  # 无网络时的合成数据，仅用于自测
        rng = np.random.default_rng(int(code))
        n = 300
        c = 20 * np.exp(np.cumsum(rng.normal(0, 0.02, n)))
        o = c * (1 + rng.normal(0, 0.005, n))
        df = pd.DataFrame({"date": pd.bdate_range(end=dt.date.today(), periods=n).strftime("%Y-%m-%d"),
                           "open": o, "close": c, "high": np.maximum(o, c) * 1.01,
                           "low": np.minimum(o, c) * 0.99, "volume": rng.integers(1e5, 5e5, n)})
        df["pct"] = df.close.pct_change() * 100
        return df
    start = (dt.date.today() - dt.timedelta(days=800)).strftime("%Y%m%d")
    # 主路径：本仓 DataRouter 前复权（baostock qfq → akshare qfq → 新浪日K，2026-12-11 改造：
    # 东财 push2 接口在本机被代理挡死，直连/代理均 Empty reply，故不再依赖东财）
    try:
        from analysis.close_scan_v2 import get_router_instance
        router = get_router_instance()
        df = router.get_daily(code, code, start_date=start, adjust="qfq")
        if df is not None and len(df) >= 60:
            df = df.copy()
            df["date"] = pd.to_datetime(df["date"]).dt.strftime("%Y-%m-%d")
            for c in ("open", "high", "low", "close", "volume"):
                if c in df.columns:
                    df[c] = pd.to_numeric(df[c], errors="coerce")
            df = df.dropna(subset=["close"]).reset_index(drop=True)
            df["pct"] = df["close"].pct_change() * 100
            return df[[c for c in ("date", "open", "high", "low", "close", "volume", "pct") if c in df.columns]]
    except Exception as e:
        print(f"  ⚠️ {code} DataRouter 失败，降级 akshare: {e}")
    # 兜底：akshare 直连
    import akshare as ak
    for i in range(3):
        try:
            raw = ak.stock_zh_a_hist(symbol=code, period="daily", start_date=start,
                                     end_date=dt.date.today().strftime("%Y%m%d"), adjust="qfq")
            raw = raw.rename(columns=COLS)
            return raw[[c for c in COLS.values() if c in raw.columns]]
        except Exception as e:
            err = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"{code} 拉取失败: {err}")


def add_indicators(df):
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


def crossed(a, b, n=3):
    """最近 n 根内 a 上穿 b 返回 'up'，下穿返回 'down'，否则 None。"""
    s = (a - b).dropna().tail(n + 1)
    for i in range(len(s) - 1, 0, -1):
        if s.iloc[i - 1] <= 0 < s.iloc[i]: return "up"
        if s.iloc[i - 1] >= 0 > s.iloc[i]: return "down"
    return None


def signals(df):
    r, out = df.iloc[-1], []
    if pd.notna(r.ma60):
        if r.ma5 > r.ma10 > r.ma20 > r.ma60: out.append("均线多头排列(MA5>MA10>MA20>MA60)")
        elif r.ma5 < r.ma10 < r.ma20 < r.ma60: out.append("均线空头排列(MA5<MA10<MA20<MA60)")
        else: out.append("均线交织，趋势不明确")
    x = crossed(df.ma5, df.ma20)
    if x: out.append(f"近3日 MA5 {'上穿' if x == 'up' else '下穿'} MA20")
    x = crossed(df.dif, df.dea)
    if x: out.append(f"近3日 MACD {'金叉' if x == 'up' else '死叉'}(DIF/DEA在{'零轴上方' if r.dif > 0 else '零轴下方'})")
    out.append(f"MACD 柱{'为正' if r.macd > 0 else '为负'}，DIF {'>' if r.dif > 0 else '<'} 0")
    if r.rsi14 >= 70: out.append(f"RSI14={r.rsi14:.1f}，进入超买区(≥70)")
    elif r.rsi14 <= 30: out.append(f"RSI14={r.rsi14:.1f}，进入超卖区(≤30)")
    x = crossed(df.k, df.d)
    if x: out.append(f"近3日 KDJ {'金叉' if x == 'up' else '死叉'}(K={r.k:.1f}, D={r.d:.1f})")
    if r.j > 100: out.append(f"J={r.j:.1f}>100，短线过热")
    elif r.j < 0: out.append(f"J={r.j:.1f}<0，短线超跌")
    if r.close > r.boll_up: out.append("收盘价在布林上轨之外")
    elif r.close < r.boll_lo: out.append("收盘价在布林下轨之外")
    bw = (df.boll_up - df.boll_lo) / df.boll_mid
    if pd.notna(bw.iloc[-1]) and bw.iloc[-1] <= bw.tail(120).quantile(0.1):
        out.append("布林带宽处于近120日最低10%分位(波动收敛)")
    if r.vol_ratio5 >= 2: out.append(f"放量：量比(对近5日均量)={r.vol_ratio5:.2f}")
    elif r.vol_ratio5 <= 0.5: out.append(f"缩量：量比={r.vol_ratio5:.2f}")
    if r.close >= r.hh20 * 0.999: out.append("收盘接近/创20日新高")
    if r.close <= r.ll20 * 1.001: out.append("收盘接近/创20日新低")
    if pd.notna(r.pct) and abs(r.pct) >= 9.5: out.append(f"当日涨跌幅{r.pct:+.2f}%，接近涨跌停(板块不同限幅不同，需自行核对)")
    return out


def render(code, name, industry, df, sig):
    r = df.iloc[-1]
    f = lambda x, n=2: "NA" if pd.isna(x) else f"{x:.{n}f}"
    tail = df.tail(5)[["date", "open", "high", "low", "close", "volume"]].copy()
    rows = "\n".join(f"| {t.date} | {f(t.open)} | {f(t.high)} | {f(t.low)} | {f(t.close)} | {int(t.volume)} |"
                     for t in tail.itertuples())
    return f"""# {name}({code}) 技术快照 {r.date}

行业: {industry or 'NA'} | 复权方式: 前复权 | 数据截止(as_of): {r.date} | 周期: 日线

## 最新指标
- 收盘 {f(r.close)}，涨跌幅 {f(r.pct)}%，量比(5日) {f(r.vol_ratio5)}
- MA5/10/20/60/120: {f(r.ma5)} / {f(r.ma10)} / {f(r.ma20)} / {f(r.ma60)} / {f(r.ma120)}
- MACD: DIF {f(r.dif, 3)}, DEA {f(r.dea, 3)}, 柱 {f(r.macd, 3)}
- RSI6/RSI14: {f(r.rsi6, 1)} / {f(r.rsi14, 1)}
- KDJ: K {f(r.k, 1)}, D {f(r.d, 1)}, J {f(r.j, 1)}
- BOLL(20,2): 上 {f(r.boll_up)} / 中 {f(r.boll_mid)} / 下 {f(r.boll_lo)}
- ATR14: {f(r.atr14)}（约占收盘价 {f(r.atr14 / r.close * 100)}%）
- 近20日区间: {f(r.ll20)} ~ {f(r.hh20)}；近60日区间: {f(r.ll60)} ~ {f(r.hh60)}

## 信号（规则触发，仅为客观描述）
""" + "\n".join(f"- {s}" for s in sig) + f"""

## 近5个交易日
| 日期 | 开 | 高 | 低 | 收 | 成交量 |
|---|---|---|---|---|---|
{rows}

> 指标均由日K机械计算，滞后于价格；不构成投资建议。口径: MACD柱=2×(DIF-DEA)，RSI为Wilder平滑，KDJ(9,3,3)。
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes"); ap.add_argument("--force", action="store_true")
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    if not (a.force or a.demo or is_trade_day()):
        print("非交易日，跳过(用 --force 强制)"); return
    wl = watchlist()
    if a.codes:
        want = a.codes.split(",")
        known = {w["code"]: w for w in wl}
        wl = [known.get(c, {"code": c, "name": "", "industry": ""}) for c in want]
    con, st, ok, bad = db(), load_state(), 0, []
    for w in wl:
        try:
            df = add_indicators(load_kline(w["code"], a.demo).dropna(subset=["close"]).reset_index(drop=True))
            if len(df) < 60: raise ValueError("K线不足60根(次新股或停牌过久)")
            last = df.iloc[-1].date
            sig = signals(df)
            body = render(w["code"], w["name"], w["industry"], df, sig)
            rawp = ROOT / "raw" / "ta" / f"{w['code']}.csv"
            rawp.parent.mkdir(parents=True, exist_ok=True)
            df.tail(250).round(4).to_csv(rawp, index=False)
            save_doc(con, f"ta:{w['code']}:{last}", "ta", f"{w['name']}({w['code']}) 技术快照 {last}", body,
                     ticker=w["code"], published_at=last, as_of=last, source="AKShare日K+本地计算",
                     source_level="derived", url="")
            st.setdefault("ta", {})[w["code"]] = last
            ok += 1
        except Exception as e:
            bad.append(f"{w['code']}: {e}")
        if not a.demo: time.sleep(random.uniform(0.5, 1.5))
    con.commit(); save_state(st)
    print(f"技术快照完成 {ok}/{len(wl)}" + (f"；失败: {bad}" if bad else ""))


if __name__ == "__main__":
    main()
