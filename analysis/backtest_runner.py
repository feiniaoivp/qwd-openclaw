#!/usr/bin/env python3
"""
Backtest Runner: Reusable backtest engine for main workspace
Can be imported by quant-research system
"""
import os, sys, json, warnings, time
from datetime import datetime
from typing import Dict, List, Optional, Any

import pandas as pd
import numpy as np

warnings.filterwarnings("ignore")

# Add workspace to path
WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
sys.path.insert(0, WORKSPACE)
sys.path.insert(0, os.path.join(WORKSPACE, "analysis"))

# Import data router
from analysis.data_layer.router import DataRouter

# ========== Config ==========
START_CAPITAL = 1_000_000
COMMISSION = 0.0003
SLIPPAGE = 0.001
BACKTEST_START = "2026-01-01"
DATA_START = "2025-07-01"

# Load watchlist from main workspace
from analysis.fib_extension_scan import WATCHLIST
WATCHLIST_DICT = {code: (info if isinstance(info, str) else info.get('name', '')) for code, info in WATCHLIST.items()}


def calc_ma(series, window):
    return series.rolling(window=window).mean()


def calc_macd(close, fast=12, slow=26, signal=9):
    ema_fast = close.ewm(span=fast, adjust=False).mean()
    ema_slow = close.ewm(span=slow, adjust=False).mean()
    dif = ema_fast - ema_slow
    dea = dif.ewm(span=signal, adjust=False).mean()
    macd_bar = 2 * (dif - dea)
    return dif, dea, macd_bar


def calc_rsi(close, window=14):
    delta = close.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.rolling(window=window, min_periods=window).mean()
    avg_loss = loss.rolling(window=window, min_periods=window).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi


def calc_atr(high, low, close, window=14):
    tr = pd.concat([
        high - low,
        (high - close.shift()).abs(),
        (low - close.shift()).abs()
    ], axis=1).max(axis=1)
    atr = tr.rolling(window=window).mean()
    return atr


def calc_ema(series, window):
    return series.ewm(span=window, adjust=False).mean()


def calc_bollinger(close, window=20, num_std=2):
    ma = close.rolling(window=window).mean()
    std = close.rolling(window=window).std()
    upper = ma + num_std * std
    lower = ma - num_std * std
    return upper, ma, lower


# ========== Strategy Signal Generators ==========

def strategy_ema_cross(df, params):
    """EMA Cross: EMA12/26 crossover"""
    df = df.copy()
    fast = params.get('ema_fast', 12)
    slow = params.get('ema_slow', 26)
    df["EMA_F"] = calc_ema(df["close"], fast)
    df["EMA_S"] = calc_ema(df["close"], slow)
    df["signal"] = 0
    # Ensure we have valid EMA values before generating signals
    valid = df["EMA_F"].notna() & df["EMA_S"].notna()
    df.loc[valid & (df["EMA_F"] > df["EMA_S"]) & (df["EMA_F"].shift(1) <= df["EMA_S"].shift(1)), "signal"] = 1
    df.loc[valid & (df["EMA_F"] < df["EMA_S"]) & (df["EMA_F"].shift(1) >= df["EMA_S"].shift(1)), "signal"] = -1
    return df


def strategy_macd(df, params):
    """MACD crossover"""
    df = df.copy()
    fast = params.get('macd_fast', 12)
    slow = params.get('macd_slow', 26)
    sig = params.get('macd_signal', 9)
    dif, dea, macd_bar = calc_macd(df["close"], fast, slow, sig)
    df["MACD_DIF"] = dif
    df["MACD_DEA"] = dea
    df["MACD_BAR"] = macd_bar
    df["signal"] = 0
    df.loc[(df["MACD_DIF"] > df["MACD_DEA"]) & (df["MACD_DIF"].shift(1) <= df["MACD_DEA"].shift(1)), "signal"] = 1
    df.loc[(df["MACD_DIF"] < df["MACD_DEA"]) & (df["MACD_DIF"].shift(1) >= df["MACD_DEA"].shift(1)), "signal"] = -1
    return df


def strategy_kdj_cci(df, params):
    """KDJ + CCI simplified (using RSI + MACD as proxy)"""
    df = df.copy()
    dif, dea, macd_bar = calc_macd(df["close"])
    df["MACD_DIF"] = dif
    df["MACD_DEA"] = dea
    df["RSI"] = calc_rsi(df["close"], 14)
    df["signal"] = 0
    # MACD crossover + RSI filter
    buy = (df["MACD_DIF"] > df["MACD_DEA"]) & (df["MACD_DIF"].shift(1) <= df["MACD_DEA"].shift(1)) & (df["RSI"] < 70)
    sell = (df["MACD_DIF"] < df["MACD_DEA"]) & (df["MACD_DIF"].shift(1) >= df["MACD_DEA"].shift(1)) | (df["RSI"] > 80)
    df.loc[buy, "signal"] = 1
    df.loc[sell, "signal"] = -1
    return df


def strategy_ema_obv(df, params):
    """EMA + OBV (using volume-weighted EMA as proxy)"""
    df = df.copy()
    fast = params.get('ema_fast', 12)
    slow = params.get('ema_slow', 26)
    df["EMA_F"] = calc_ema(df["close"], fast)
    df["EMA_S"] = calc_ema(df["close"], slow)
    # Volume trend
    df["VOL_MA"] = df["volume"].rolling(20).mean()
    df["VOL_RATIO"] = df["volume"] / df["VOL_MA"]
    df["signal"] = 0
    buy = (df["EMA_F"] > df["EMA_S"]) & (df["EMA_F"].shift(1) <= df["EMA_S"].shift(1)) & (df["VOL_RATIO"] > 1.2)
    sell = (df["EMA_F"] < df["EMA_S"]) & (df["EMA_F"].shift(1) >= df["EMA_S"].shift(1))
    df.loc[buy, "signal"] = 1
    df.loc[sell, "signal"] = -1
    return df


def strategy_bollinger(df, params):
    """Bollinger Band mean reversion"""
    df = df.copy()
    window = params.get('bb_window', 20)
    num_std = params.get('bb_std', 2)
    upper, middle, lower = calc_bollinger(df["close"], window, 2)
    df["BB_UPPER"] = upper
    df["BB_MIDDLE"] = middle
    df["BB_LOWER"] = lower
    df["signal"] = 0
    # Buy at lower band, sell at upper band
    buy = df["close"] <= df["BB_LOWER"]
    sell = df["close"] >= df["BB_UPPER"]
    df.loc[buy, "signal"] = 1
    df.loc[sell, "signal"] = -1
    return df


def strategy_turtle(df, params):
    """Turtle breakout (20-day high/low)"""
    df = df.copy()
    entry_window = params.get('entry_window', 20)
    exit_window = params.get('exit_window', 10)
    df["HIGH_20"] = df["high"].rolling(entry_window).max()
    df["LOW_10"] = df["low"].rolling(exit_window).min()
    df["signal"] = 0
    df.loc[df["close"] > df["HIGH_20"].shift(1), "signal"] = 1
    df.loc[df["close"] < df["LOW_10"].shift(1), "signal"] = -1
    return df


def strategy_ema_adaptive_vol(df, params):
    """EMA with adaptive volatility (ATR-based position sizing)"""
    df = df.copy()
    fast = params.get('ema_fast', 12)
    slow = params.get('ema_slow', 26)
    df["EMA_F"] = calc_ema(df["close"], fast)
    df["EMA_S"] = calc_ema(df["close"], slow)
    df["ATR"] = calc_atr(df["high"], df["low"], df["close"], 14)
    df["signal"] = 0
    df.loc[(df["EMA_F"] > df["EMA_S"]) & (df["EMA_F"].shift(1) <= df["EMA_S"].shift(1)), "signal"] = 1
    df.loc[(df["EMA_F"] < df["EMA_S"]) & (df["EMA_F"].shift(1) >= df["EMA_S"].shift(1)), "signal"] = -1
    return df


STRATEGY_GENERATORS = {
    "ema_cross": strategy_ema_cross,
    "macd": strategy_macd,
    "kdj_cci": strategy_kdj_cci,
    "ema_obv": strategy_ema_obv,
    "bollinger": strategy_bollinger,
    "turtle": strategy_turtle,
    "ema_adaptive_vol": strategy_ema_adaptive_vol,
}


def load_stock_data(code: str, name: str, router: DataRouter) -> Optional[pd.DataFrame]:
    """Load stock data using DataRouter"""
    try:
        df = router.get_daily(code, name, start_date=DATA_START.replace("-", ""))
        if df is None or len(df) < 60:
            return None
        # Ensure column names
        df = df.rename(columns={
            "date": "date", "open": "open", "close": "close",
            "high": "high", "low": "low", "volume": "volume",
            "amount": "amount",
        })
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date").reset_index(drop=True)
        df["code"] = code
        df["name"] = name
        return df
    except Exception as e:
        print(f"  ⚠️ {name}({code}) 数据获取失败: {e}")
        return None


def run_backtest_single(df_strat, code, name, strategy_name, params):
    """Run backtest on single stock"""
    df = df_strat.copy()
    df = df[df["date"] >= BACKTEST_START].reset_index(drop=True)
    if len(df) < 20:
        return None
    
    capital = START_CAPITAL
    shares = 0
    trades = []
    in_position = False
    entry_price = 0
    daily_values = []
    
    # Risk params
    stop_loss = params.get('stop_loss', 0.12)
    trailing_stop = params.get('trailing_stop', 0.10)
    use_trailing = params.get('use_trailing', True)
    highest_price = 0
    
    for i, row in df.iterrows():
        price = row["close"]
        dt = row["date"]
        sig = row["signal"]
        
        # 买入
        if sig == 1 and not in_position:
            cost = capital
            fee = cost * COMMISSION
            available = cost - fee
            shares_buy = int(available / (price * (1 + SLIPPAGE)) / 100) * 100
            if shares_buy >= 100:
                actual_cost = shares_buy * price * (1 + SLIPPAGE)
                actual_fee = actual_cost * COMMISSION
                capital -= (actual_cost + actual_fee)
                shares = shares_buy
                in_position = True
                entry_price = price
                highest_price = price
                trades.append({
                    "date": dt.strftime("%Y-%m-%d"),
                    "type": "BUY",
                    "price": round(price, 2),
                    "shares": shares_buy,
                    "value": round(actual_cost + actual_fee, 2),
                    "fee": round(actual_fee, 2)
                })
        # 卖出
        elif sig == -1 and in_position:
            sell_value = shares * price * (1 - SLIPPAGE)
            fee = sell_value * COMMISSION
            capital += (sell_value - fee)
            entry_cost = shares * entry_price * (1 + SLIPPAGE)
            entry_fee = trades[-1].get("fee", 0) if trades else 0
            pnl = (sell_value - fee) - (entry_cost + entry_fee)
            trades.append({
                "date": dt.strftime("%Y-%m-%d"),
                "type": "SELL",
                "price": round(price, 2),
                "shares": shares,
                "value": round(sell_value - fee, 2),
                "pnl": round(pnl, 2),
                "pnl_pct": round((pnl / entry_cost) * 100, 2) if entry_cost else 0
            })
            shares = 0
            in_position = False
            highest_price = 0
        
        # Trailing stop
        if in_position and use_trailing:
            if price > highest_price:
                highest_price = price
            trailing_stop = highest_price * (1 - params.get('trailing_pct', 0.10))
            if price <= trailing_stop:
                sell_value = shares * price * (1 - SLIPPAGE)
                fee = sell_value * COMMISSION
                capital += (sell_value - fee)
                entry_cost = shares * entry_price * (1 + SLIPPAGE)
                entry_fee = trades[-1].get("fee", 0) if trades else 0
                pnl = (sell_value - fee) - (entry_cost + entry_fee)
                trades.append({
                    "date": dt.strftime("%Y-%m-%d"),
                    "type": "SELL(追踪止损)",
                    "price": round(price, 2),
                    "shares": shares,
                    "value": round(sell_value - fee, 2),
                    "pnl": round(pnl, 2),
                    "pnl_pct": round((pnl / entry_cost) * 100, 2) if entry_cost else 0
                })
                shares = 0
                in_position = False
                highest_price = 0
        
        # Hard stop loss
        if in_position and entry_price > 0:
            if (price - entry_price) / entry_price <= -params.get('stop_loss', 0.12):
                sell_value = shares * price * (1 - SLIPPAGE)
                fee = sell_value * COMMISSION
                capital += (sell_value - fee)
                entry_cost = shares * entry_price * (1 + SLIPPAGE)
                entry_fee = trades[-1].get("fee", 0) if trades else 0
                pnl = (sell_value - fee) - (entry_cost + entry_fee)
                trades.append({
                    "date": dt.strftime("%Y-%m-%d"),
                    "type": "SELL(硬止损)",
                    "price": round(price, 2),
                    "shares": shares,
                    "value": round(sell_value - fee, 2),
                    "pnl": round(pnl, 2),
                    "pnl_pct": round((pnl / entry_cost) * 100, 2) if entry_cost else 0
                })
                shares = 0
                in_position = False
                highest_price = 0
        
        total_value = capital + (shares * price) if shares > 0 else capital
        daily_values.append({"date": dt, "total_value": total_value})
    
    # 期末平仓
    if in_position and len(df) > 0:
        last_row = df.iloc[-1]
        price = last_row["close"]
        sell_value = shares * price * (1 - SLIPPAGE)
        fee = sell_value * COMMISSION
        capital += (sell_value - fee)
        entry_cost = shares * entry_price * (1 + SLIPPAGE)
        entry_fee = trades[-1].get("fee", 0) if trades else 0
        pnl = (sell_value - fee) - (entry_cost + entry_fee)
        trades.append({
            "date": last_row["date"].strftime("%Y-%m-%d"),
            "type": "SELL(期末)",
            "price": round(price, 2),
            "shares": shares,
            "value": round(sell_value - fee, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round((pnl / entry_cost) * 100, 2) if entry_cost else 0
        })
        shares = 0
    
    final_value = capital
    
    # 计算指标
    total_return = (final_value - START_CAPITAL) / START_CAPITAL * 100
    sell_trades = [t for t in trades if t["type"].startswith("SELL")]
    win_trades = [t for t in sell_trades if t.get("pnl", 0) > 0]
    loss_trades = [t for t in sell_trades if t.get("pnl", 0) < 0]
    total_trades = len(sell_trades)
    win_rate = (len(win_trades) / total_trades * 100) if total_trades > 0 else 0
    
    daily_df = pd.DataFrame(daily_values)
    if len(daily_df) > 0:
        daily_df["peak"] = daily_df["total_value"].cummax()
        daily_df["drawdown"] = (daily_df["total_value"] - daily_df["peak"]) / daily_df["peak"] * 100
        max_dd = daily_df["drawdown"].min()
    else:
        max_dd = 0
    
    trading_days = len(df)
    years = trading_days / 252
    if years > 0 and final_value > 0 and START_CAPITAL > 0:
        annual_return = ((final_value / START_CAPITAL) ** (1 / years) - 1) * 100
    else:
        annual_return = 0
    
    if len(daily_df) > 1:
        daily_df["daily_return"] = daily_df["total_value"].pct_change()
        excess_returns = daily_df["daily_return"].dropna() - (0.025 / 252)
        if excess_returns.std() > 0:
            sharpe = np.sqrt(252) * excess_returns.mean() / excess_returns.std()
        else:
            sharpe = 0
    else:
        sharpe = 0
    
    avg_win = np.mean([t.get("pnl_pct", 0) for t in win_trades]) if win_trades else 0
    avg_loss = np.mean([t.get("pnl_pct", 0) for t in loss_trades]) if loss_trades else 0
    
    return {
        "code": code,
        "name": name,
        "strategy": "custom",
        "total_return_pct": round(total_return, 2),
        "annual_return_pct": round(annual_return, 2),
        "max_drawdown_pct": round(max_dd, 2),
        "sharpe_ratio": round(sharpe, 3),
        "total_trades": total_trades,
        "win_trades": len(win_trades),
        "loss_trades": len(loss_trades),
        "win_rate_pct": round(win_rate, 2),
        "avg_win_pct": round(avg_win, 2),
        "avg_loss_pct": round(avg_loss, 2),
        "final_capital": round(final_value, 2),
        "profit_loss": round(final_value - START_CAPITAL, 2),
    }


def run_backtest(strategy_name: str, params: Dict, stock_codes: List[str] = None) -> Dict:
    """
    Main entry point for running backtest
    
    Args:
        strategy_name: One of ema_cross, macd, kdj_cci, ema_obv, bollinger, turtle, ema_adaptive_vol
        params: Strategy parameters dict
        stock_codes: List of stock codes to test (default: all from WATCHLIST)
    
    Returns:
        Dict with aggregated metrics and per-stock details
    """
    print(f"🧪 Running backtest: {strategy_name} on {len(stock_codes or WATCHLIST_DICT)} stocks...")
    
    if strategy_name not in STRATEGY_GENERATORS:
        raise ValueError(f"Unknown strategy: {strategy_name}. Available: {list(STRATEGY_GENERATORS.keys())}")
    
    generator = STRATEGY_GENERATORS[strategy_name]
    router = DataRouter()
    
    codes = stock_codes or list(WATCHLIST_DICT.keys())
    
    all_results = []
    for code in codes:
        name = WATCHLIST_DICT.get(code, code)
        df = load_stock_data(code, name, router)
        if df is None or len(df) < 60:
            continue
        try:
            df_strat = generator(df, params)
            # Ensure signal column exists
            if 'signal' not in df_strat.columns:
                print(f"  ⚠️ {name}({code}): Strategy generator did not create signal column, skipping")
                continue
            result = run_backtest_single(df_strat, code, name, strategy_name, params)
            if result:
                all_results.append(result)
        except Exception as e:
            print(f"  ❌ {name}({code}): Generator error: {e}")
            continue
    
    if not all_results:
        return {"status": "failed", "error": "No valid results"}
    
    # Aggregate
    avg_return = np.mean([r["total_return_pct"] for r in all_results])
    avg_annual = np.mean([r["annual_return_pct"] for r in all_results])
    avg_max_dd = np.mean([r["max_drawdown_pct"] for r in all_results])
    avg_sharpe = np.mean([r["sharpe_ratio"] for r in all_results])
    avg_win_rate = np.mean([r["win_rate_pct"] for r in all_results])
    total_trades = sum(r["total_trades"] for r in all_results)
    positive = sum(1 for r in all_results if r["total_return_pct"] > 0)
    
    return {
        "status": "completed",
        "strategy": strategy_name,
        "params": params,
        "stocks_tested": len(all_results),
        "metrics": {
            "avg_return": round(avg_return, 2),
            "avg_annual": round(avg_annual, 2),
            "avg_max_dd": round(avg_max_dd, 2),
            "avg_sharpe": round(avg_sharpe, 3),
            "avg_win_rate": round(avg_win_rate, 2),
            "total_trades": total_trades,
            "positive_count": positive,
            "total_stocks": len(all_results),
        },
        "details": all_results,
    }


if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        strategy = sys.argv[1]
        params = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
        result = run_backtest(strategy, params)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        # Default test
        result = run_backtest("ema_cross", {"ema_fast": 12, "ema_slow": 26})
        print(json.dumps(result, ensure_ascii=False, indent=2))