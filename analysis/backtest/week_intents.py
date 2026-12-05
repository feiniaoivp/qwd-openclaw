#!/usr/bin/env python3
"""查看 11-30 / 12-01 意向队列中的科华/汇川条目"""
import json

for fname in ['2026-11-30_intents.json', '2026-12-01_intents.json']:
    path = f'data/runtime/trade_intents/{fname}'
    print(f'===== {fname} =====')
    with open(path) as f:
        d = json.load(f)
    print(f'  类型: {type(d).__name__}')
    if isinstance(d, dict):
        print(f'  keys: {list(d.keys())[:20]}')
        for k, v in d.items():
            if isinstance(v, list):
                for item in v:
                    sym = item.get('symbol', item.get('_symbol', '')) if isinstance(item, dict) else ''
                    action = item.get('action', item.get('intent', {}).get('action', '')) if isinstance(item, dict) else ''
                    status = item.get('status', item.get('intent', {}).get('status', '')) if isinstance(item, dict) else ''
                    print(f'    {sym} {action} status={status}')
    elif isinstance(d, list):
        for e in d:
            sym = e.get('symbol', '')
            intent = e.get('intent', {})
            print(f'    {sym} {intent.get("action")} status={intent.get("status")} reason={str(intent.get("reason"))[:40]}')
    print()