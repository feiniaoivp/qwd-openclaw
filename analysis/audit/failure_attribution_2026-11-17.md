# 🔬 失败归因报告 (2026-11-17)

- 扫描审计条目: 27 | 成交流水: 3
- 被拦截信号: **7** | 亏损平仓: **2** (合计 -2,318.73)

## 拦截点分布
| 守卫 | 次数 |
|:---|---:|
| tier | 7 |
| dedup | 1 |

## 案例明细
- 🚫 中金公司(601995) 买入→持有 [macd] 拦截: tier | regime: buy_mult=0.4
- 🚫 亿纬锂能(300014) 卖出→持有 [bull_trend] 拦截: tier | regime: buy_mult=0.4
- 🚫 天齐锂业(002466) 卖出→持有 [ema_obv] 拦截: tier | regime: buy_mult=0.4
- 🚫 应流股份(603308) 卖出→持有 [ema_obv] 拦截: tier | regime: buy_mult=0.4
- 🚫 金力永磁(300748) 卖出→持有 [kdj_cci] 拦截: tier | regime: buy_mult=0.4
- 🚫 巨化股份(600160) 卖出→持有 [ema_obv] 拦截: tier, dedup | regime: buy_mult=0.4
- 🚫 中信金属(601061) 卖出→持有 [ema_obv] 拦截: tier | regime: buy_mult=0.4
- 🔻 巨化股份(600160) 亏损平仓 -6.63% [ema_obv] ¥-1,921 | 
- 🔻 恒生电子(600570) 亏损平仓 -6.17% [ema_adaptive_vol] ¥-398 | 斐波止盈 1.0 (30%)
