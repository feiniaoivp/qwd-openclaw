#!/usr/bin/env python3
"""对比本周实战交易与回测信号匹配度"""
import json

# 1. 本周交易的股票 + 策略映射
with open('data/adaptive_strategy_map.json') as f:
    strategy_map = json.load(f)

traded = {
    '600584': ('长电科技', 'BUY', '2026-11-30'),
    '688981': ('中芯国际', 'SELL', '2026-12-01'),
    '002335': ('科华数据', 'BUY', '2026-12-01'),
    '300124': ('汇川技术', 'BUY', '2026-12-02'),
}

print('=== 本周交易股票的策略映射 ===')
for code, (name, action, date) in traded.items():
    info = strategy_map.get(code, {})
    strat = info.get('strategy', info.get('best_strategy', '?')) if isinstance(info, dict) else info
    print(f'  {code} {name}: 策略={strat}')

# 2. 查看交易流水中的实际信号类型/来源
print('\n=== 本周交易流水详情 ===')
with open('data/portfolio_sim_trades.json') as f:
    trades = json.load(f)
for t in trades:
    if str(t.get('date', '')).startswith(('2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04', '2026-12-05')):
        print(f'  {t.get("date")} {t.get("symbol")} {t.get("action")} {t.get("shares")}股 @ {t.get("price")} | 信号={t.get("signal", t.get("reason", t.get("strategy", "?")))}')