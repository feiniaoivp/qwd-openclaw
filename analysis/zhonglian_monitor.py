#!/usr/bin/env python3
"""
中联重科(000157) 最优策略盯盘脚本
- 每日获取最新K线
- 计算MACD+RSI<50 / 综合最优 两个策略信号
- 检测信号变化，输出交易指令
- 保持持仓状态跟踪

运行方式: python3 analysis/zhonglian_monitor.py
输出格式: JSON 包含信号、持仓、净值等
"""
import os, sys, json, shutil
import akshare as ak
import pandas as pd
import numpy as np
from datetime import datetime, date

# 网络兜底：进程级 socket 默认超时（防数据源挂起导致永久阻塞）
try:
    from analysis.net_guard import install_default_timeout as _install_net_timeout
    _install_net_timeout()
except ImportError:
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    from analysis.net_guard import install_default_timeout as _install_net_timeout
    _install_net_timeout()

WORKSPACE = "/Users/duguke/.openclaw/workspace"
STATE_FILE = os.path.join(WORKSPACE, "data", "zhonglian_state.json")
TRADES_FILE = os.path.join(WORKSPACE, "data", "zhonglian_trades.json")
COMMISSION = 0.0003
SLIPPAGE = 0.001
CAPITAL = 100_000


def fetch_daily_qfq(symbol_ak="sz000157", symbol_em="000157", symbol_bs="sz.000157"):
    """多源降级获取前复权日线：新浪akshare → 东财akshare → baostock。

    统一输出列 date/open/high/low/close/volume（volume 单位统一为股）。
    任一源空/异常即换下一源；全部失败抛 RuntimeError（调用方兜底输出 error JSON）。
    模式源自 ERR-20261002-BSL：主源失败应降级而非致命。
    """
    end = datetime.now().strftime("%Y%m%d")
    errors = []
    # 源1: akshare 新浪（历史主源）
    try:
        df = ak.stock_zh_a_daily(symbol=symbol_ak, start_date="20240101", end_date=end, adjust="qfq")
        if df is not None and not df.empty:
            df = df[["date", "open", "high", "low", "close", "volume"]].copy()
            df["date"] = pd.to_datetime(df["date"])
            for c in ("open", "high", "low", "close", "volume"):
                df[c] = pd.to_numeric(df[c], errors="coerce")
            df = df.dropna(subset=["close"])
            if not df.empty:
                return df.sort_values("date").reset_index(drop=True)
        errors.append("sina: 空")
    except Exception as e:
        errors.append(f"sina: {e}")
    # 源2: akshare 东财（成交量单位为手，换算成股对齐）
    try:
        df = ak.stock_zh_a_hist(symbol=symbol_em, period="daily", start_date="20240101", end_date=end, adjust="qfq")
        if df is not None and not df.empty:
            col = {"日期": "date", "开盘": "open", "最高": "high", "最低": "low", "收盘": "close", "成交量": "volume"}
            df = df.rename(columns=col)[list(col.values())].copy()
            df["date"] = pd.to_datetime(df["date"])
            for c in ("open", "high", "low", "close", "volume"):
                df[c] = pd.to_numeric(df[c], errors="coerce")
            df["volume"] = df["volume"] * 100  # 手 -> 股
            df = df.dropna(subset=["close"])
            if not df.empty:
                return df.sort_values("date").reset_index(drop=True)
        errors.append("eastmoney: 空")
    except Exception as e:
        errors.append(f"eastmoney: {e}")
    # 源3: baostock（登录失败不应致命，直接进下一源；负缓存由 bs_session 负责）
    try:
        # 🔴 2026-12-18 收敛：原为裸调 bs.login / bs.query_history_k_data_plus / bs.logout
        # —— 绕过 bs_session 的 EOF 空转守卫 + net_guard 超时 + 跨进程排他锁，
        # 且裸 logout 会与 bs_session 的 atexit 登出重复触发 → "[Errno 9] Bad file descriptor"。
        # 本脚本在 3 个 cron（早盘/午盘/收盘）里跑，会与周六 06:00 的 universe 周更
        # 同刻并发 → 互相踢会话。改走 bs_session 加固查询（与 fetch_all_market_basic 同款）。
        from analysis import bs_session
        if not bs_session.ensure_login():
            raise RuntimeError("baostock 登录失败（ensure_login 返回 False）")
        rs = bs_session.query_history_k_data_plus(
            symbol_bs, "date,open,high,low,close,volume",
            start_date="2024-01-01", end_date=datetime.now().strftime("%Y-%m-%d"),
            frequency="d", adjustflag="2")
        if rs is None:
            raise RuntimeError("baostock 查询返回 None（重试耗尽）")
        rows = []
        while rs.error_code == "0" and rs.next():
            rows.append(rs.get_row_data())
        if rows:
            df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume"])
            df["date"] = pd.to_datetime(df["date"])
            for c in ("open", "high", "low", "close", "volume"):
                df[c] = pd.to_numeric(df[c], errors="coerce")
            df = df.dropna(subset=["close"])
            if not df.empty:
                return df.sort_values("date").reset_index(drop=True)
        errors.append("baostock: 空数据")
    except Exception as e:
        errors.append(f"baostock: {e}")
    raise RuntimeError("全部数据源失败: " + " | ".join(errors))

# 共享策略库 (2026-09-11): 中联重科双策略统一实现, 消除多脚本重复漂移
sys.path.insert(0, os.path.join(WORKSPACE, "analysis"))
from strategies import (
    compute_indicators as _compute_indicators,
    zhonglian_strategy1 as _zhonglian_strategy1,
    zhonglian_strategy2 as _zhonglian_strategy2,
)

# ---------- 指标计算 ----------
def calc_ema(s, w): return s.ewm(span=w, adjust=False).mean()
def calc_macd(close, f=12, s=26, sig=9):
    ef = close.ewm(span=f, adjust=False).mean()
    es = close.ewm(span=s, adjust=False).mean()
    dif = ef - es
    dea = dif.ewm(span=sig, adjust=False).mean()
    return dif, dea

def load_state():
    """加载历史持仓状态"""
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as f:
            return json.load(f)
    return {
        "last_signal_date": None,
        "strategy1": {"name": "MACD+RSI<50", "position": False, "entry_price": 0, "entry_date": None, "capital": CAPITAL, "shares": 0},
        "strategy2": {"name": "综合最优(EMA+MACD+RSI)", "position": False, "entry_price": 0, "entry_date": None, "capital": CAPITAL, "shares": 0},
    }

def _bak(path):
    """写前 .bak 备份（backup_guard 铁律 2026-10-31 接入；失败仅告警不阻断）"""
    try:
        if os.path.exists(path):
            shutil.copy2(path, path + ".bak")
    except Exception as _e:
        print(f"⚠️ 写前备份失败(不阻断): {path}: {_e}", file=sys.stderr)


def save_state(state):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    _bak(STATE_FILE)
    with open(STATE_FILE, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2, default=str)


def append_trade(record):
    """追加成交到台账 data/zhonglian_trades.json（2026-10-31 建立，此前无成交历史）。

    契约：临时文件 + os.replace 原子写 + 写后计数校验；
    失败仅告警不阻断交易状态保存（台账缺失可补，状态错乱不可逆）。
    """
    try:
        trades = []
        if os.path.exists(TRADES_FILE):
            with open(TRADES_FILE) as f:
                trades = json.load(f)
        before = len(trades)
        trades.append(record)
        tmp = TRADES_FILE + ".tmp"
        _bak(TRADES_FILE)
        with open(tmp, "w") as f:
            json.dump(trades, f, ensure_ascii=False, indent=2, default=str)
        os.replace(tmp, TRADES_FILE)
        with open(TRADES_FILE) as f:
            check = json.load(f)
        if len(check) != before + 1:
            print(f"⚠️ zhonglian 台账计数校验失败: {before}+1 != {len(check)}", file=sys.stderr)
    except Exception as e:
        print(f"⚠️ zhonglian 台账写入失败(交易状态不受影响): {e}", file=sys.stderr)

def check_signals(df):
    """计算两个策略的最新信号。

    2026-09-11: 指标计算与信号判定改用共享模块 analysis/strategies.py
    (消除与 service.py / close_scan_v2.py 的三处重复漂移)。
    本地仅保留本脚本特有的 desc 文案格式。
    """
    ind = _compute_indicators(df)
    latest, prev = ind["latest"], ind["prev"]
    latest_date = str(latest["date"].date())

    ema12_now = ind["ema12_now"]
    ema26_now = ind["ema26_now"]
    rsi_now = ind["rsi_now"]

    # 当前持仓方向
    dif_direction = "📗金叉" if ind["dif_now"] > ind["dea_now"] else "📕死叉"
    ema_direction = "📗EMA12>26" if ema12_now > ema26_now else "📕EMA12<26"

    sig1 = _zhonglian_strategy1(ind)
    sig2 = _zhonglian_strategy2(ind)

    return {
        "date": latest_date,
        "price": round(ind["close_now"], 2),
        "change_pct": round((ind["close_now"] / ind["close_prev"] - 1) * 100, 2),
        "volume": int(latest["volume"]),
        "indicators": {
            "MACD_DIF": round(ind["dif_now"], 4),
            "MACD_DEA": round(ind["dea_now"], 4),
            "MACD_state": dif_direction,
            "EMA12": round(ema12_now, 2),
            "EMA26": round(ema26_now, 2),
            "EMA_state": ema_direction,
            "RSI14": round(rsi_now, 1),
        },
        "signals": {
            "strategy1": {
                "name": sig1["name"],
                "buy": sig1["buy"],
                "sell": sig1["sell"],
                "rsi_filter": sig1["rsi_filter"],
                "desc": f"MACD{'金叉' if ind['macd_bull'] else '状态'} + RSI{round(rsi_now,1)} {'<50 ✅买入条件' if (ind['macd_bull'] and rsi_now < 50) else '❌'}"
            },
            "strategy2": {
                "name": sig2["name"],
                "buy": sig2["buy"],
                "sell": sig2["sell"],
                "sell_event": sig2["sell_event"],
                "below_ema26": sig2["below_ema26"],
                "desc": f"MACD金叉:{ind['macd_bull']} EMA12>26:{ema12_now > ema26_now} RSI<60:{rsi_now < 60} 卖出信号:{sig2['sell']}"
            }
        }
    }


def execute_trade_strategy1(state, signals):
    """策略1执行交易 - MACD+RSI<50"""
    s = state["strategy1"]
    sig = signals["signals"]["strategy1"]
    price = signals["price"]
    dt = signals["date"]

    action = None
    msg = None

    if sig["buy"] and not s["position"]:
        # 买入
        capital_before = s["capital"]
        fee = capital_before * COMMISSION
        available = capital_before - fee
        shares = int(available / (price * (1 + SLIPPAGE)) / 100) * 100
        if shares >= 100:
            cost = shares * price * (1 + SLIPPAGE)
            fee2 = cost * COMMISSION
            s["capital"] -= (cost + fee2)
            s["shares"] = shares
            s["position"] = True
            s["entry_price"] = price
            s["entry_date"] = dt
            action = "BUY"
            append_trade({
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "data_date": dt, "strategy": "strategy1", "strategy_name": s["name"],
                "action": "BUY", "fill_price": price, "shares": shares,
                "capital_before": round(capital_before, 2),
                "cost_total": round(cost + fee2, 2), "fee1": round(fee, 2), "fee2": round(fee2, 2),
                "capital_after": round(s["capital"], 2),
            })
            msg = f"🟢 **策略1 {s['name']} 买入信号**\n价格: ¥{price} | 数量: {shares}股\n理由: MACD金叉 + RSI<50底部区域"

    elif sig["sell"] and s["position"]:
        # 卖出
        shares_closed = s["shares"]
        entry_price_used = s["entry_price"]
        entry_date_used = s["entry_date"]
        capital_before = s["capital"]
        sell_value = shares_closed * price * (1 - SLIPPAGE)
        fee = sell_value * COMMISSION
        net = sell_value - fee
        pnl = net - shares_closed * entry_price_used * (1 + SLIPPAGE)
        pnl_pct = round((pnl / (shares_closed * entry_price_used)) * 100, 2)
        hold_days = (datetime.strptime(dt, "%Y-%m-%d") - datetime.strptime(entry_date_used, "%Y-%m-%d")).days if entry_date_used else 0
        s["capital"] += net
        s["shares"] = 0
        s["position"] = False
        emoji = "🟢" if pnl > 0 else "🔴"
        action = "SELL"
        append_trade({
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "data_date": dt, "strategy": "strategy1", "strategy_name": s["name"],
            "action": "SELL", "fill_price": price, "shares_closed": shares_closed,
            "entry_price": entry_price_used, "entry_date": entry_date_used,
            "net_proceeds": round(net, 2), "pnl": round(pnl, 2), "pnl_pct": pnl_pct,
            "hold_days": hold_days, "capital_before": round(capital_before, 2),
            "capital_after": round(s["capital"], 2),
        })
        msg = f"{emoji} **策略1 {s['name']} 卖出信号**\n价格: ¥{price} | 盈亏: {pnl_pct}% | 持仓: {hold_days}天"

    return action, msg, state

def execute_trade_strategy2(state, signals):
    """策略2执行交易 - 综合最优"""
    s = state["strategy2"]
    sig = signals["signals"]["strategy2"]
    price = signals["price"]
    dt = signals["date"]

    action = None
    msg = None

    if sig["buy"] and not s["position"]:
        capital_before = s["capital"]
        fee = capital_before * COMMISSION
        available = capital_before - fee
        shares = int(available / (price * (1 + SLIPPAGE)) / 100) * 100
        if shares >= 100:
            cost = shares * price * (1 + SLIPPAGE)
            fee2 = cost * COMMISSION
            s["capital"] -= (cost + fee2)
            s["shares"] = shares
            s["position"] = True
            s["entry_price"] = price
            s["entry_date"] = dt
            action = "BUY"
            append_trade({
                "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "data_date": dt, "strategy": "strategy2", "strategy_name": s["name"],
                "action": "BUY", "fill_price": price, "shares": shares,
                "capital_before": round(capital_before, 2),
                "cost_total": round(cost + fee2, 2), "fee1": round(fee, 2), "fee2": round(fee2, 2),
                "capital_after": round(s["capital"], 2),
            })
            indicators = signals["indicators"]
            msg = f"🟢 **策略2 {s['name']} 买入信号**\n价格: ¥{price} | 数量: {shares}股\nEMA12({indicators['EMA12']}) > EMA26({indicators['EMA26']}) RSI({indicators['RSI14']})<60"

    elif sig["sell"] and s["position"]:
        shares_closed = s["shares"]
        entry_price_used = s["entry_price"]
        entry_date_used = s["entry_date"]
        capital_before = s["capital"]
        sell_value = shares_closed * price * (1 - SLIPPAGE)
        fee = sell_value * COMMISSION
        net = sell_value - fee
        pnl = net - shares_closed * entry_price_used * (1 + SLIPPAGE)
        pnl_pct = round((pnl / (shares_closed * entry_price_used)) * 100, 2)
        hold_days = (datetime.strptime(dt, "%Y-%m-%d") - datetime.strptime(entry_date_used, "%Y-%m-%d")).days if entry_date_used else 0
        s["capital"] += net
        s["shares"] = 0
        s["position"] = False
        emoji = "🟢" if pnl > 0 else "🔴"
        action = "SELL"
        append_trade({
            "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "data_date": dt, "strategy": "strategy2", "strategy_name": s["name"],
            "action": "SELL", "fill_price": price, "shares_closed": shares_closed,
            "entry_price": entry_price_used, "entry_date": entry_date_used,
            "net_proceeds": round(net, 2), "pnl": round(pnl, 2), "pnl_pct": pnl_pct,
            "hold_days": hold_days, "capital_before": round(capital_before, 2),
            "capital_after": round(s["capital"], 2),
        })
        msg = f"{emoji} **策略2 {s['name']} 卖出信号**\n价格: ¥{price} | 盈亏: {pnl_pct}% | 持仓: {hold_days}天"
        # 说明卖出原因
        sig_desc = ""
        if signals["indicators"]["MACD_state"] == "📕死叉":
            sig_desc += "MACD死叉 "
        if price < signals["indicators"]["EMA26"]:
            sig_desc += f"跌破EMA26({signals['indicators']['EMA26']})"
        if sig_desc:
            msg += f"\n理由: {sig_desc}"

    return action, msg, state

def calc_portfolio_value(state, price):
    """计算总资产"""
    v1 = state["strategy1"]["capital"] + (state["strategy1"]["shares"] * price if state["strategy1"]["position"] else 0)
    v2 = state["strategy2"]["capital"] + (state["strategy2"]["shares"] * price if state["strategy2"]["position"] else 0)
    return round(v1 + v2, 2)

def main():
    try:
        # 获取最新数据（多源降级：新浪 -> 东财 -> baostock，2026-10-11 接入降级链）
        df = fetch_daily_qfq()
        if len(df) < 120:
            raise Exception(f"可用K线不足 120 根（实际 {len(df)}），指标不可信")
    except Exception as e:
        print(json.dumps({"error": f"数据获取失败: {e}"}, ensure_ascii=False))
        return

    signals = check_signals(df)
    state = load_state()
    prev_signals = state.get("last_signal_date")

    # 最新数据日期
    today_str = datetime.now().strftime("%Y-%m-%d")
    data_date = signals["date"]
    
    actions = []
    msgs = []
    has_new = False

    # 只在有数据更新时才执行交易
    if data_date != state.get("last_signal_date") and data_date <= today_str:
        state["last_signal_date"] = data_date
        
        # 策略1
        a1, m1, state = execute_trade_strategy1(state, signals)
        if a1:
            actions.append(("strategy1", a1))
            msgs.append(m1)
            has_new = True

        # 策略2
        a2, m2, state = execute_trade_strategy2(state, signals)
        if a2:
            actions.append(("strategy2", a2))
            msgs.append(m2)
            has_new = True

        # 计算总资产
        total_val = calc_portfolio_value(state, signals["price"])
        initial_total = CAPITAL * 2  # 两个策略各10万
        total_return = round((total_val - initial_total) / initial_total * 100, 2)

        # 构建输出
        output = {
            "date": today_str,
            "data_date": data_date,
            "price": signals["price"],
            "price_change": signals["change_pct"],
            "volume": signals["volume"],
            "indicators": signals["indicators"],
            "signals": signals["signals"],
            "has_new_signal": has_new,
            "actions": actions,
            "messages": msgs,
            "portfolio": {
                "strategy1": {
                    "position": state["strategy1"]["position"],
                    "entry_price": state["strategy1"]["entry_price"],
                    "entry_date": state["strategy1"]["entry_date"],
                    "capital": round(state["strategy1"]["capital"], 2),
                    "shares": state["strategy1"]["shares"],
                    "value": round(state["strategy1"]["capital"] + (state["strategy1"]["shares"] * signals["price"] if state["strategy1"]["position"] else 0), 2),
                },
                "strategy2": {
                    "position": state["strategy2"]["position"],
                    "entry_price": state["strategy2"]["entry_price"],
                    "entry_date": state["strategy2"]["entry_date"],
                    "capital": round(state["strategy2"]["capital"], 2),
                    "shares": state["strategy2"]["shares"],
                    "value": round(state["strategy2"]["capital"] + (state["strategy2"]["shares"] * signals["price"] if state["strategy2"]["position"] else 0), 2),
                },
                "total_value": total_val,
                "total_return_pct": total_return,
            }
        }
    else:
        output = {
            "date": today_str,
            "data_date": data_date,
            "price": signals["price"],
            "has_new_signal": False,
            "note": "无新数据更新",
            "portfolio": {
                "strategy1": {
                    "position": state["strategy1"]["position"],
                    "entry_price": state["strategy1"]["entry_price"],
                    "entry_date": state["strategy1"]["entry_date"],
                    "capital": round(state["strategy1"]["capital"], 2),
                    "shares": state["strategy1"]["shares"],
                },
                "strategy2": {
                    "position": state["strategy2"]["position"],
                    "entry_price": state["strategy2"]["entry_price"],
                    "entry_date": state["strategy2"]["entry_date"],
                    "capital": round(state["strategy2"]["capital"], 2),
                    "shares": state["strategy2"]["shares"],
                },
                "total_value": calc_portfolio_value(state, signals["price"]),
            }
        }

    # 保存状态
    save_state(state)
    
    # 输出JSON（给agent解析用）
    print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
    
    # 输出摘要格式
    print("=====ZHONGLIAN_MONITOR_BRIEF=====")
    if msgs:
        for m in msgs:
            print(m)
    
    # 每日持仓状态简报
    s1 = state["strategy1"]
    s2 = state["strategy2"]
    s1_status = "📗持仓中" if s1["position"] else "📕空仓"
    s2_status = "📗持仓中" if s2["position"] else "📕空仓"
    s1_entry = f"¥{s1['entry_price']}({s1['entry_date']})" if s1["position"] else "-"
    s2_entry = f"¥{s2['entry_price']}({s2['entry_date']})" if s2["position"] else "-"
    print(f"\n📊 **中联重科盯盘简报 {today_str}**")
    print(f"当前价: ¥{signals['price']} ({signals['change_pct']:+.2f}%)")
    print(f"MACD: {signals['indicators']['MACD_state']} | RSI: {signals['indicators']['RSI14']} | EMA12/26: {signals['indicators']['EMA_state']}")
    print(f"策略1(MACD+RSI): {s1_status} {s1_entry}")
    print(f"策略2(综合最优): {s2_status} {s2_entry}")
    pp = output.get("portfolio", {})
    if "total_return_pct" in pp:
        print(f"总资产: ¥{pp['total_value']:,.2f} (总收益: {pp['total_return_pct']:+.2f}%)")
    print("=====ZHONGLIAN_MONITOR_END=====")

    # 🔧 自推送到 Telegram（绕过 gateway 的 sendRichMessage TLS 问题）
    try:
        from send_telegram import send_message
        # 只在有新信号或显式要求时推送，避免 noise
        # 这里构建一个简报发送
        brief_lines = []
        if msgs:
            for m in msgs:
                brief_lines.append(m)
        s1 = state["strategy1"]
        s2 = state["strategy2"]
        s1_status = "📗持仓中" if s1["position"] else "📕空仓"
        s2_status = "📗持仓中" if s2["position"] else "📕空仓"
        s1_entry = f"¥{s1['entry_price']}({s1['entry_date']})" if s1["position"] else "-"
        s2_entry = f"¥{s2['entry_price']}({s2['entry_date']})" if s2["position"] else "-"
        brief_lines.append(f"\n📊 **中联重科盯盘简报 {today_str}**")
        brief_lines.append(f"当前价: ¥{signals['price']} ({signals['change_pct']:+.2f}%)")
        brief_lines.append(f"MACD: {signals['indicators']['MACD_state']} | RSI: {signals['indicators']['RSI14']} | EMA12/26: {signals['indicators']['EMA_state']}")
        brief_lines.append(f"策略1(MACD+RSI): {s1_status} {s1_entry}")
        brief_lines.append(f"策略2(综合最优): {s2_status} {s2_entry}")
        pp = output.get("portfolio", {})
        if "total_return_pct" in pp:
            brief_lines.append(f"总资产: ¥{pp['total_value']:,.2f} (总收益: {pp['total_return_pct']:+.2f}%)")
        brief_text = "\n".join(brief_lines)
        resp = send_message(brief_text, parse_mode="")
        if isinstance(resp, dict) and resp.get("ok"):
            _mid = (resp.get('result') or {}).get('message_id', '?') if isinstance(resp.get('result'), dict) else '?'
            print(f"✅ Telegram 推送成功: message_id={_mid}")
        else:
            print(f"❌ Telegram 推送失败: {resp}", file=sys.stderr)
    except Exception as e:
        print(f"❌ Telegram 推送异常: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
