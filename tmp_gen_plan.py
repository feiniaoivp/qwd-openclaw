import json, re

B = '/Users/duguke/.openclaw/workspace/'
D = 'analysis/daily/'
cs = json.load(open(B + D + '2026-11-20_close_scan.json'))
st = json.load(open(B + 'data/portfolio_sim_state.json'))
cm = json.load(open(B + 'data/adaptive_strategy_map.json'))
dual_txt = open(B + D + '2026-11-23_dual.md').read()
pre = open(B + D + '2026-11-23_premarket_report.md').read()
recon = open(B + D + '2026-11-20_reversal.md').read()
sim = open(B + D + '2026-11-23_next_day_sim.md').read()

d = {s['symbol']: s for s in cs['stocks']}

acts = {}
for sec in re.split(r'\n### ', dual_txt):
    m = re.match(r'.*?\((\d{6})\)', sec)
    if not m:
        continue
    sym = m.group(1)
    a = re.search(r'030裁决\*\*: (\S+?)(?: \(置信度(\d+)%|\s*$)', sec, re.S)
    reason = re.search(r'理由: (.+)', sec)
    stop = re.search(r'止损: ¥([\d.]+)', sec)
    acts[sym] = {'action': a.group(1) if a else None,
                 'conf': a.group(2) if a else None,
                 'reason': reason.group(1).strip() if reason else None,
                 'stop': (stop.group(1) if stop else None)}

# premarket BUY signals (JSON block)
buys = []
for m in re.finditer(r'"symbol": "(\d{6})",\s*"name": "([^"]+)",\s*"action": "BUY",\s*"reason": "([^"]+)"', pre):
    buys.append((m.group(1), m.group(2), m.group(3)))

eq_cash = sum(v.get('cash', 0) for v in st['positions'].values())
eq_mv = sum(v['shares'] * v['_last_close'] for v in st['positions'].values() if v.get('shares'))

print('EQ', round(eq_cash, 2), round(eq_mv, 2), round(eq_cash + eq_mv, 2))
print('BUYS', len(buys))
for b in buys:
    m = re.search(r'现价¥([\d.]+).*参考止损¥([\d.]+)\((-?\d+)%\).*参考支撑¥([\d.]+)', b[2])
    print(b[0], b[1], m.groups() if m else b[2][:80], '| dual', acts.get(b[0]))
print('--- holdings act')
for k in ['688981', '000708', '600660', '600570']:
    print(k, acts.get(k))
print('--- reversal head')
print(recon[:600])
print('--- sim head')
print(sim[:400])
