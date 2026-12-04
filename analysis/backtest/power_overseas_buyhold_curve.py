#!/usr/bin/env python3
"""电力出海 8股 买入持有 equity curve 分析（时间收益曲线）"""
import json
import datetime as dt

with open('analysis/backtest/power_overseas/backtest_detail_20261101_060009.json') as f:
    d = json.load(f)

codes = ['600089', '600406', '000400', '601179', '600312', '002028', '002270', '002130']
print('=== 电力出海 8股 买入持有 equity curve ===')
print(f'{"股票":<10} {"期末净值":>8} {"总收益%":>8} {"年化%":>7}')
print('-' * 40)

for code in codes:
    bh = d[code]['buy_hold']
    name = d[code]['name']
    eq = bh['equity_curve']
    print(f'{name:<10} {eq[-1]:>8.0f} {bh["total_return"]:>7.1f}% {bh["annual_return"]:>6.1f}%')

print('\n=== 华明装备(002270) 买入持有 时间收益曲线采样 ===')
bh_hm = d['002270']['buy_hold']
eq = bh_hm['equity_curve']
n = len(eq)
start = dt.datetime(2022, 11, 10)
end = dt.datetime(2026, 11, 1)
step = (end - start) / n
print('日期       | 净值     | 累计收益%')
print('-' * 34)
for i in [0, int(n*0.25), int(n*0.5), int(n*0.75), n-1]:
    date = (start + step * i).date()
    nav = eq[i]
    ret = (nav / 100000 - 1) * 100
    print(f'{date} | {nav:>7.0f} | {ret:>+6.1f}%')