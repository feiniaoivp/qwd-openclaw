#!/usr/bin/env python3
"""电力出海 8股 趋势跟踪 历史期对比（09-04 / 10-06 / 11-01）"""
import csv

files = {
    '09-04': 'analysis/backtest/power_overseas/backtest_summary_20260904_235401.csv',
    '10-06A': 'analysis/backtest/power_overseas/backtest_summary_20261006_153513.csv',
    '10-06B': 'analysis/backtest/power_overseas/backtest_summary_20261006_154303.csv',
    '11-01': 'analysis/backtest/power_overseas/backtest_summary_20261101_060009.csv',
}

results = {}
names = {}
for label, path in files.items():
    tf = {}
    with open(path, encoding='utf-8-sig') as f:
        for r in csv.DictReader(f):
            if r['strategy'] == 'trend_following':
                tf[r['symbol']] = (float(r['total_return']), float(r['sharpe']), float(r['max_drawdown']))
                names[r['symbol']] = r['name']
    results[label] = tf

print('=========== 电力出海 8股 趋势跟踪 历史期对比 ===========')
print(f'{"股票":<10} {"期":<7} {"收益%":>8} {"夏普":>6} {"回撤%":>7}')
print('-' * 44)
for s in ['600089', '600406', '000400', '601179', '600312', '002028', '002270', '002130']:
    n = names.get(s, s)
    for label in ['09-04', '10-06A', '11-01']:
        r = results[label].get(s, (0, 0, 0))
        print(f'{n:<10} {label:<7} {r[0]:>7.1f} {r[1]:>6.2f} {r[2]:>6.1f}')
    print()