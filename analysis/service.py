#!/usr/bin/env python3
"""
服务层：提供统计的数据获取、技术指标计算、信号生成等纯函数。
所有函数仅返回数据，不做打印或文件写入，便于被上层 Agent 调用。
"""

import os, sys, json, time, logging, urllib.request, re, socket

# sys.path 强制样板（TOOLS.md 模板；2026-10-22 第六轮补齐：此前仅作包模块使用无此样板，
# 10-22 另一会话把 WATCHLIST 收敛为 SSOT 模块级 import 后 script_path_guard R1 拦下）
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from datetime import datetime, date
import pandas as pd
import akshare as ak
import pandas_ta as ta

# 编码污染护栏 (2026-09-11): 信号标签在出口处统一清洗, 防止 U+FFFD 污染
# 向上游传播到 prompt / 报告 / 规则匹配。见 analysis/encoding_guard.py。
try:
    from encoding_guard import sanitize as _sanitize, validate_level as _validate_level
except ImportError:  # 直接以脚本方式运行时的兜底
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "encoding_guard",
        _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "encoding_guard.py"),
    )
    _mod = _ilu.module_from_spec(_spec)  # type: ignore[arg-type]
    _spec.loader.exec_module(_mod)  # type: ignore[union-attr]
    _sanitize = _mod.sanitize
    _validate_level = _mod.validate_level

# 网络超时护栏（2026-10-22 第五轮）：SSOT 本体的取数调用必须自带超时降级路径。
# 参见 TOOLS.md「网络调用超时铁律」与 analysis/net_guard.py。
try:
    from net_guard import network_timeout_guard
except ImportError:  # 兜底：极端环境下无 net_guard 时退化为不包装（行为同旧版）
    import contextlib as _ctxlib

    @_ctxlib.contextmanager
    def network_timeout_guard(_t):
        yield

# 防御性兜底：外部数据接口有时会间歇性 TLS/IP 挂起，绕过硬编码的 per-call timeout
# 并在 poll 上无限阻塞（实测 quotes.sina.cn 多次触发，最终导致上层 cron SIGKILL）。
# 对所有新建 socket（含 https/SSL 握手）设置全局默认超时，保证任何一步都绝不无限阻塞。
socket.setdefaulttimeout(15)

log = logging.getLogger(__name__)

STATE_FILE = os.path.join(WORKSPACE, "data", "zhonglian_state.json")
CAPITAL = 100_000
COMMISSION = 0.0003
SLIPPAGE = 0.001

# 监控股票列表 —— 单一事实来源 (SSOT): analysis/fib_extension_scan.WATCHLIST
# [2026-10-22 收敛] 此前硬编码 30 只过时清单(含已移出的福莱特/奔图科技/中船汉光、
# 缺电网装备+翰宇等 10 只), 导致 get_spot_scan 消费方(llm_tool/agent nodes/
# trader_stock_picks)长期使用旧池。照 close_scan_v2 模式改为 SSOT 派生。
from analysis.fib_extension_scan import WATCHLIST as _SSOT_WATCHLIST  # noqa: E402

WATCHLIST = list(_SSOT_WATCHLIST.items())

# -------------------- 交易日判定 --------------------
def _fetch_trade_calendar():
    """拉取新浪交易日历原始 DataFrame；失败返回 None。统一入口供下方两个接口复用。

    注意：trade_date 列元素是 datetime.date 对象（非字符串），消费侧必须 astype(str)
    统一后再匹配（2026-10-01 教训：字符串 vs date 对象错配 → 节假日误放行）。
    """
    try:
        # 网络超时铁律：函数体内自带超时 + 降级路径（异常 → 可见告警 → 调用方退化）
        with network_timeout_guard(15):
            return ak.tool_trade_date_hist_sina()
    except Exception as e:
        logging.getLogger(__name__).warning(f"交易日历接口异常: {e}")
        return None


def is_trading_day(check_date=None) -> bool:
    """判断指定日期是否为交易日。check_date 为 None 时判断当天。"""
    if check_date is None:
        check_date = datetime.now()
    elif isinstance(check_date, str):
        check_date = datetime.strptime(check_date, "%Y-%m-%d")

    if check_date.weekday() >= 5:
        return False
    cal = _fetch_trade_calendar()
    if cal is not None:
        date_str = check_date.strftime("%Y-%m-%d")
        cal_dates = set(cal["trade_date"].astype(str))
        if date_str in cal_dates:
            return True  # 在交易日历中 = 开市
        return False
    # 日历不可得：默认放行（节假日拦截失效的代价 < 误杀交易日的代价），但已在上层可见告警
    return True


def get_trading_days(min_date="2024-01-01"):
    """返回排序后的交易日字符串列表（YYYY-MM-DD，≥min_date）；日历不可得时返回 None。

    2026-10-22 第五轮新增：chip_freshness 等需要「日历序列」的消费方此前各自直调
    ak.tool_trade_date_hist_sina()，属 SSOT 之外的第二份数据获取路径；本接口补齐
    序列形态，消费方一律改走此处（交易日 SSOT 门禁 scripts/trading_day_ssot_guard.py 强制）。
    """
    cal = _fetch_trade_calendar()
    if cal is None:
        return None
    try:
        import pandas as _pd
        days = sorted(str(d)[:10] for d in _pd.Series(cal["trade_date"]).astype(str))
        return [d for d in days if d >= min_date]
    except Exception as e:
        logging.getLogger(__name__).warning(f"交易日历序列化失败: {e}")
        return None

# -------------------- 新浪 hq 实时行情 --------------------
def fetch_hq_dict(codes: list[str]) -> dict:
    out = {}
    for i in range(0, len(codes), 60):
        batch = codes[i:i+60]
        url = "http://hq.sinajs.cn/list=" + ",".join(batch)
        req = urllib.request.Request(url, headers={"Referer": "https://finance.sina.com.cn"})
        raw = urllib.request.urlopen(req, timeout=12).read().decode("gbk")
        for line in raw.splitlines():
            if '="' not in line:
                continue
            key = line.split('hq_str_')[1].split('=')[0]
            vals = line.split('"')[1].split(',')
            if len(vals) < 10:
                continue
            sym = key[2:]   # 去掉 sh/sz 前缀
            def f(x):
                try: return float(x)
                except: return 0.0
            out[sym] = {
                "name": vals[0],
                "open": f(vals[1]), "pre_close": f(vals[2]), "last": f(vals[3]),
                "high": f(vals[4]), "low": f(vals[5]),
                "volume": int(float(vals[8])), "amount": f(vals[9]),
                "date": vals[30] if len(vals) > 30 else "",
                "time": vals[31] if len(vals) > 31 else "",
            }
    return out

def get_spot_scan() -> tuple[list[dict], str]:
    """返回 (results, data_date) —— data_date 为实际数据日期(最近交易日)"""
    codes = []
    for code, _ in WATCHLIST:
        codes.append(("sh" if code[0] in "69" else "sz") + code)
    hq = fetch_hq_dict(codes)
    data_date = ""
    results = []
    for code, name in WATCHLIST:
        r = hq.get(code)
        if r is None or r["last"] == 0:
            results.append({"symbol": code, "name": name, "error": "无行情"})
            continue
        if not data_date:
            data_date = r["date"]
        chg = (r["last"] / r["pre_close"] - 1) * 100 if r["pre_close"] else 0
        results.append({
            "symbol": code,
            "name": name,
            "price": round(r["last"], 2),
            "change_pct": round(chg, 2),
            "open": round(r["open"], 2),
            "high": round(r["high"], 2),
            "low": round(r["low"], 2),
            "pre_close": round(r["pre_close"], 2),
            "volume": r["volume"],
            "amount": round(r["amount"], 2),
            "data_date": r["date"],
        })
    return results, data_date

# -------------------- 历史日线（降级路径） --------------------
def _fetch_pytdx_daily(symbol: str):
    try:
        from pytdx.hq import TdxHq_API
    except Exception:
        return None
    api = TdxHq_API()
    try:
        if not api.connect("123.125.108.14", 7709, time_out=5):
            return None
        market = 0 if symbol[0] in "69" else 1
        bars = api.get_security_bars(9, market, symbol, 0, 300)
        if not bars:
            return None
        df = pd.DataFrame(bars)
        df["date"] = pd.to_datetime(df["datetime"], unit="s")
        df = df[["date", "open", "high", "low", "close", "vol"]]
        df.columns = ["date", "open", "close", "high", "low", "volume"]
        return df.sort_values("date").reset_index(drop=True).dropna()
    finally:
        try: api.disconnect()
        except: pass

def _fetch_sina_daily(symbol: str, n: int = 300):
    import urllib.request, re, json as _json
    pref = "sh" if symbol[0] in "69" else "sz"
    url = (f"https://quotes.sina.cn/cn/api/jsonp_v2.php/var%20_data=/CN_MarketDataService."
           f"getKLineData?symbol={pref}{symbol}&scale=240&ma=no&datalen={n}")
    req = urllib.request.Request(url, headers={"Referer": "https://finance.sina.com.cn",
                                               "User-Agent": "Mozilla/5.0"})
    raw = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "ignore")
    m = re.search(r'=\s*\((\[.*\])\)\s*;', raw, re.S)
    if not m:
        i, j = raw.find("["), raw.rfind("]")
        arr = _json.loads(raw[i:j+1]) if i>=0 and j>i else []
    else:
        arr = _json.loads(m.group(1))
    df = pd.DataFrame(arr)
    for c in ["open","high","low","close","volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["date"] = pd.to_datetime(df["day"])
    return df[["date","open","high","low","close","volume"]].dropna()

def get_daily_hist(symbol: str, name: str, start_date: str = "20250101",
                   max_retries: int = 3) -> pd.DataFrame | None:
    """数据源降级获取历史日线（前复权近似）。

    优先级改为：新浪日K(稳定, 实测0.1s) → pytdx → akshare(东财, 国内常被拦截)。
    说明：2026-08 实测本机网络 新浪日K 稳定可用，而 akshare(东财) 每次 RemoteDisconnected
    失败且 sleep(3) 重试，30只股会造成 ~270s 纯耗时导致 cron 超时，故把新浪提到最前。
    """
    # 0️⃣ 数据湖优先（2026-11-28）：本地 CSV 毫秒级，避免 agent 阶段 36 只外网拉取
    try:
        _ws = os.environ.get("WORKSPACE", "/Users/duguke/.openclaw/workspace")
        _lake = os.path.join(_ws, "data", "universe", "daily", f"{symbol}.csv")
        if os.path.exists(_lake):
            _df = pd.read_csv(_lake)
            if "date" in _df.columns and len(_df) >= 2:
                _df["date"] = pd.to_datetime(_df["date"])
                _df = _df.sort_values("date").reset_index(drop=True)
                for _c in ("open", "high", "low", "close", "volume"):
                    if _c in _df.columns:
                        _df[_c] = pd.to_numeric(_df[_c], errors="coerce")
                _df = _df.dropna(subset=["close"]).reset_index(drop=True)
                if start_date:
                    _cut = pd.to_datetime(start_date)
                    _df = _df[_df["date"] >= _cut]
                if len(_df) >= 2:
                    log.info(f"  ✅ {name}({symbol}): {len(_df)} 条 [数据湖]")
                    return _df
    except Exception as _e:
        log.warning(f"  ⚠️ {name} 数据湖读取失败(降级外网): {_e}")

    # 1️⃣ 新浪日K（稳定兜底，实测快）
    try:
        df = _fetch_sina_daily(symbol)
        if df is not None and len(df) >= 2:
            if start_date:
                cut = pd.to_datetime(start_date)
                df = df[df["date"] >= cut]
            if len(df) >= 2:
                log.info(f"  ✅ {name}({symbol}): {len(df)} 条 [新浪日K]")
                return df.reset_index(drop=True)
    except Exception as e:
        log.warning(f"  ⚠️ {name} 新浪日K失败: {e}")

    # 2️⃣ pytdx
    try:
        df = _fetch_pytdx_daily(symbol)
        if df is not None and len(df) >= 2:
            if start_date:
                cut = pd.to_datetime(start_date)
                df = df[df["date"] >= cut]
            if len(df) >= 2:
                log.info(f"  ✅ {name}({symbol}): {len(df)} 条 [pytdx]")
                return df.reset_index(drop=True)
    except Exception as e:
        log.warning(f"  ⚠️ {name} pytdx失败: {e}")

    # 3️⃣ akshare 东财（国内常被拦，最多 1 次，失败不再 sleep 重试）
    try:
        df = ak.stock_zh_a_hist(symbol=symbol, period="daily",
                                start_date=start_date, adjust="qfq")
        if df is None or df.empty:
            raise ValueError("数据为空")
        df = df[["日期","开盘","收盘","最高","最低","成交量"]]
        df.columns = ["date","open","close","high","low","volume"]
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
        log.info(f"  ✅ {name}({symbol}): {len(df)} 条 [akshare]")
        return df
    except Exception as e:
        log.warning(f"  ⚠️ {name} akshare失败: {e}")

    return None

# -------------------- 技术指标计算（MACD、EMA、RSI 等） --------------------
def calc_full_signal(df: pd.DataFrame) -> dict:
    close = df["close"]
    macd_df = ta.macd(close, fast=12, slow=26, signal=9)
    macd_line = macd_df.iloc[:,0]
    signal_line = macd_df.iloc[:,1]
    ema12 = ta.ema(close, length=12)
    ema26 = ta.ema(close, length=26)
    rsi14 = ta.rsi(close, length=14)
    vol_ma20 = df["volume"].rolling(20).mean()

    cur = df.iloc[-1]
    prev = df.iloc[-2]
    close_now = float(cur["close"])
    close_prev = float(prev["close"])
    change_pct = round((close_now/close_prev - 1)*100, 2)

    macd_now = float(macd_line.iloc[-1])
    macd_prev = float(macd_line.iloc[-2])
    sig_now   = float(signal_line.iloc[-1])
    sig_prev  = float(signal_line.iloc[-2])

    rsi = float(rsi14.iloc[-1]) if pd.notna(rsi14.iloc[-1]) else 50.0
    ema12_v = float(ema12.iloc[-1]) if pd.notna(ema12.iloc[-1]) else close_now
    ema26_v = float(ema26.iloc[-1]) if pd.notna(ema26.iloc[-1]) else close_now
    vol_ratio = float(cur["volume"] / vol_ma20.iloc[-1]) if vol_ma20.iloc[-1] > 0 else 1.0

    macd_bull = macd_now > sig_now
    macd_cross_up   = (macd_prev <= sig_prev) and (macd_now > sig_now)
    macd_cross_down = (macd_prev >= sig_prev) and (macd_now < sig_now)
    ema_bull = ema12_v > ema26_v

    score = 0
    reasons, risks = [], []
    if macd_cross_up and rsi < 55:
        score += 2; reasons.append(f"MACD金叉+RSI{rsi:.0f}<55")
    elif macd_bull:
        score += 1; reasons.append("MACD多头")
    if ema_bull:
        score += 1; reasons.append("EMA多头排列")
    if rsi < 30:
        score += 1; reasons.append(f"RSI超卖({rsi:.0f})")
    elif rsi > 70:
        score -= 1; risks.append(f"RSI超买({rsi:.0f})")
    if vol_ratio > 0.6 and close_now > close_prev:
        score += 1; reasons.append("放量上涨")
    if macd_cross_down:
        score -= 2; risks.append("MACD死叉")
    if not ema_bull:
        score -= 1; risks.append("EMA空头排列")

    if score >= 3:
        level = "🟢 强烈买入"
    elif score >= 1:
        level = "🟡 关注"
    elif score <= -2:
        level = "🔴 强烈卖出"
    elif score <= -1:
        level = "🟠 谨慎"
    else:
        level = "⚪ 中性"
    level = _validate_level(level)   # 出口校验: 检出污染回退为合法标签

    return {
        "price": close_now,
        "change_pct": change_pct,
        "volume": int(cur["volume"]),
        "vol_ratio": round(vol_ratio,2),
        "indicators": {
            "MACD": round(macd_now - sig_now,4),
            "MACD_bull": macd_bull,
            "MACD_cross_up": macd_cross_up,
            "MACD_cross_down": macd_cross_down,
            "EMA12": round(ema12_v,2),
            "EMA26": round(ema26_v,2),
            "EMA_bull": ema_bull,
            "RSI14": round(rsi,1),
        },
        "signal": {
            "level": level,
            "score": score,
            "reasons": _sanitize("; ".join(reasons) if reasons else "无"),
            "risks": _sanitize("; ".join(risks) if risks else "无"),
        },
        "data_date": str(cur["date"].date()) if hasattr(cur["date"],"date") else str(cur["date"]),
    }

def calc_spot_signal(spot: dict) -> dict:
    """基于spot实时数据快速判定信号方向（保持与原来脚本一致的简单规则）"""
    chg = spot.get("change_pct",0)
    score = 0
    reasons, risks = [], []
    if chg > 3:
        score += 2; reasons.append(f"涨幅{chg:.1f}%")
    elif chg > 1:
        score += 1; reasons.append(f"微涨{chg:.1f}%")
    elif chg < -5:
        score -= 2; risks.append(f"跌幅{chg:.1f}%")
    elif chg < -2:
        score -= 1; risks.append(f"下跌{chg:.1f}%")
    if score >= 2:
        level = "🟢 强烈买入"
    elif score >= 1:
        level = "🟡 关注"
    elif score == 0:
        level = "⚪ 中性"
    elif score == -1:
        level = "🟠 谨慎"
    else:
        level = "🔴 强烈卖出"
    level = _validate_level(level)   # 出口校验: 检出污染回退为合法标签
    return {
        "price": spot["price"],
        "change_pct": spot["change_pct"],
        "volume": spot["volume"],
        "amount": spot.get("amount",0),
        "signal": {
            "level": level,
            "score": score,
            "reasons": _sanitize("; ".join(reasons) if reasons else "无"),
            "risks": _sanitize("; ".join(risks) if risks else "无"),
        }
    }

# -------------------- 中联重科双策略 --------------------
# 2026-09-11: 实现已抽至共享模块 analysis/strategies.py, 消除三处重复实现导致的漂移风险。
# 保留本函数作为 thin wrapper, 维持向后兼容 (调用方 / 外部脚本无需改动)。
try:
    from strategies import analyze_zhonglian as _analyze_zhonglian_shared
except ImportError:  # 以脚本方式直接运行时的兜底
    import importlib.util as _ilu, os as _os
    _spec = _ilu.spec_from_file_location(
        "strategies",
        _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "strategies.py"),
    )
    _mod = _ilu.module_from_spec(_spec)  # type: ignore[arg-type]
    _spec.loader.exec_module(_mod)  # type: ignore[union-attr]
    _analyze_zhonglian_shared = _mod.analyze_zhonglian


def analyze_zhonglian(df: pd.DataFrame) -> dict:
    """中联重科双策略分析 (thin wrapper -> strategies.analyze_zhonglian)。"""
    return _analyze_zhonglian_shared(df)

# -------------------- 持仓/交易执行（中联重科专用） --------------------
def load_state():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {
        "last_signal_date": None,
        "strategy1": {"name":"MACD+RSI<50","position":False,"entry_price":0,"entry_date":None,
                      "capital":CAPITAL,"shares":0},
        "strategy2": {"name":"综合最优(EMA+MACD+RSI)","position":False,"entry_price":0,"entry_date":None,
                      "capital":CAPITAL,"shares":0},
    }

def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    import shutil
    if os.path.exists(STATE_FILE):
        shutil.copy(STATE_FILE, STATE_FILE + ".bak")
    with open(STATE_FILE,"w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, default=str)

def execute_zhonglian_trade(state, signals):
    price = signals["price"]; dt = signals["date"]
    msgs = []; actions = []
    s1 = state["strategy1"]; sig1 = signals["signals"]["strategy1"]
    if sig1["buy"] and not s1["position"]:
        fee = s1["capital"]*COMMISSION
        avail = s1["capital"] - fee
        shares = int(avail/(price*(1+SLIPPAGE))/100)*100
        if shares>=100:
            cost = shares*price*(1+SLIPPAGE)
            fee2 = cost*COMMISSION
            s1["capital"] -= (cost+fee2)
            s1["shares"] = shares
            s1["position"] = True
            s1["entry_price"] = price
            s1["entry_date"] = dt
            actions.append(("strategy1","BUY"))
            msgs.append(f"🟢 策略1 买入 ¥{price} x {shares}股")
    elif sig1["sell"] and s1["position"]:
        sell_val = s1["shares"]*price*(1-SLIPPAGE)
        fee = sell_val*COMMISSION
        net = sell_val - fee
        pnl = round(net - s1["shares"]*s1["entry_price"]*(1+SLIPPAGE),2)
        s1["capital"] += net
        s1["shares"] = 0
        s1["position"] = False
        emoji = "🟢" if pnl>0 else "🔴"
        actions.append(("strategy1","SELL"))
        msgs.append(f"{emoji} 策略1 卖出 ¥{price} 盈亏 ¥{pnl}")

    s2 = state["strategy2"]; sig2 = signals["signals"]["strategy2"]
    if sig2["buy"] and not s2["position"]:
        fee = s2["capital"]*COMMISSION
        avail = s2["capital"] - fee
        shares = int(avail/(price*(1+SLIPPAGE))/100)*100
        if shares>=100:
            cost = shares*price*(1+SLIPPAGE)
            fee2 = cost*COMMISSION
            s2["capital"] -= (cost+fee2)
            s2["shares"] = shares
            s2["position"] = True
            s2["entry_price"] = price
            s2["entry_date"] = dt
            actions.append(("strategy2","BUY"))
            msgs.append(f"🟢 策略2 买入 ¥{price} x {shares}股")
    elif sig2["sell"] and s2["position"]:
        sell_val = s2["shares"]*price*(1-SLIPPAGE)
        fee = sell_val*COMMISSION
        net = sell_val - fee
        pnl = round(net - s2["shares"]*s2["entry_price"]*(1+SLIPPAGE),2)
        s2["capital"] += net
        s2["shares"] = 0
        s2["position"] = False
        emoji = "🟢" if pnl>0 else "🔴"
        actions.append(("strategy2","SELL"))
        msgs.append(f"{emoji} 策略2 卖出 ¥{price} 盈亏 ¥{pnl}")

    total_val = (s1["capital"] + (s1["shares"]*price if s1["position"] else 0) +
                 s2["capital"] + (s2["shares"]*price if s2["position"] else 0))
    total_ret = round((total_val - CAPITAL*2)/(CAPITAL*2)*100,2)
    return actions, msgs, state, round(total_val,2), total_ret

# -------------------- 常用盘面概览 --------------------
def market_overview(spot_data: list[dict]) -> dict:
    up = sum(1 for s in spot_data if "error" not in s and s["change_pct"]>0)
    down = sum(1 for s in spot_data if "error" not in s and s["change_pct"]<0)
    total_amt = round(sum(s.get("amount",0) for s in spot_data if "error" not in s)/1e8,2)
    return {"up":up,"down":down,"total":len(spot_data),"total_amount_billion":total_amt}