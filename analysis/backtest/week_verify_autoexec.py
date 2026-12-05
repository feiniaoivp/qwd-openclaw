#!/usr/bin/env python3
"""受控验证：AUTO-EXECUTOR 是否检查当日人工交易计划的禁买/禁卖"""
import os, sys, json, tempfile

WORKSPACE = '/Users/duguke/.openclaw/workspace'
for _p in (WORKSPACE, os.path.join(WORKSPACE, 'analysis')):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 只读检查 executor 源码中是否引用任何「交易计划/禁买/禁卖」机制
src_path = os.path.join(WORKSPACE, 'analysis', 'auto_executor.py')
with open(src_path) as f:
    src = f.read()

print('=== 检查 executor 源码是否引用「人工交易计划」机制 ===')
key_terms = {
    'trade_plan': 'trade_plan 文件引用',
    '禁买': '禁买关键词',
    '禁卖': '禁卖关键词',
    'no_buy': 'no_buy 开关',
    'daily_plan': 'daily_plan 引用',
    'buy_budget': 'buy_budget 预算',
}
found_any = False
for term, label in key_terms.items():
    n = src.count(term)
    if n > 0:
        found_any = True
        print(f'  ✅ 命中 [{term}]: {n} 处')
    else:
        print(f'  ❌ 未命中 [{term}] ({label})')

print()
print('=== 结论 ===')
if not found_any:
    print('🔴 executor 源码中【完全不存在】任何对「人工交易计划/禁买/禁卖/预算」的引用')
    print('→ 坐实：AUTO-EXECUTOR 排队消费逻辑与人工交易计划零耦合，计划无法取消排队信号')
else:
    print('✅ executor 源码中找到了相关引用，需进一步定位')