p = '/tmp/trade_plan_2026-11-23.md'
s = open(p).read()
s = s.replace('-11%%', '-11%').replace('2%%', '2%').replace('80%%', '80%')
s = s.replace('维度osi', '维度')
s = s.replace('（§不大于 4 仅用于原状）', '（§4 候选全部作废，本周仅执行 §3）')
open(p, 'w').write(s)
print('len', len(s), 'dbl', s.count('%%'), 'osi', s.count('osi'))
