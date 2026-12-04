#!/usr/bin/env python3
"""电力出海 8股：买入持有 vs 趋势跟踪 资金曲线可视化（PingFang SC 中文字体）"""
import json
import datetime as dt
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# 显式指定 PingFang SC 中文字体（本机已确认安装）
plt.rcParams['font.sans-serif'] = ['PingFang SC', 'Hiragino Sans GB', 'Arial Unicode MS', 'Heiti SC']
plt.rcParams['axes.unicode_minus'] = False

with open('analysis/backtest/power_overseas/backtest_detail_20261101_060009.json') as f:
    d = json.load(f)

codes = ['600089', '600406', '000400', '601179', '600312', '002028', '002270', '002130']

start = dt.datetime(2022, 11, 10)
end = dt.datetime(2026, 11, 1)
years = (end - start).days / 365.25
tf_eq = d['002270']['trend_following']['equity_curve']
n = len(tf_eq)
dates = [start + (end - start) * i / n for i in range(n)]

# 买入持有年化
bh_end_nav = {}
for c in codes:
    tr = d[c]['buy_hold']['total_return']
    bh_ann = (1 + tr / 100) ** (1 / years) - 1
    bh_end_nav[c] = (100000 * (1 + tr / 100), bh_ann)

fig, axes = plt.subplots(2, 4, figsize=(20, 10))
fig.suptitle('电力出海 8股：趋势跟踪 vs 买入持有 资金曲线（2022-11 → 2026-11）', fontsize=16, fontweight='bold')

for idx, code in enumerate(codes):
    ax = axes[idx // 4][idx % 4]
    tf = d[code]['trend_following']
    eq = tf['equity_curve']
    tf_ann = tf['annual_return']

    ax.plot(dates, eq, label=f'趋势跟踪 年化{tf_ann:.1f}%', color='#d62728', lw=2)
    bh_nav, bh_ann = bh_end_nav[code]
    ax.axhline(y=bh_nav, color='#1f77b4', ls='--', lw=1.5,
               label=f'买入持有 年化{bh_ann*100:.1f}%')

    ax.set_title(f'{d[code]["name"]} ({code})', fontsize=12, fontweight='bold')
    ax.set_ylabel('净值')
    ax.legend(loc='best', fontsize=8)
    ax.grid(True, alpha=0.3)
    ax.xaxis.set_major_formatter(mdates.DateFormatter('%y'))
    ax.xaxis.set_major_locator(mdates.YearLocator())

plt.tight_layout(rect=[0, 0, 1, 0.96])
plt.savefig('analysis/backtest/power_overseas_curves.png', dpi=150)
print('图表已保存: analysis/backtest/power_overseas_curves.png')