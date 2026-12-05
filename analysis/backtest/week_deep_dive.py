#!/usr/bin/env python3
"""深究：AUTO-EXECUTOR 排队机制 vs 人工计划协调缺失"""
import json, os, glob

WORKSPACE = '/Users/duguke/.openclaw/workspace'

print('=========== 1. AUTO-EXECUTOR 排队机制源码 ===========')
# 查找 auto_executor 源码
for path in [os.path.join(WORKSPACE, 'analysis', 'auto_executor.py')]:
    if os.path.exists(path):
        with open(path) as f:
            src = f.read()
        # 找排队/消费/取消逻辑
        import re
        print(f'文件: {path} ({len(src.splitlines())} 行)')
        # 找 key 函数
        for kw in ['consume_pending', 'queue', 'cancel', 'FILLED', 'BLOCKED', 'SUPERSEDED']:
            lines = [i for i, l in enumerate(src.splitlines(), 1) if kw.lower() in l.lower()]
            if lines:
                print(f'  [{kw}] 行号: {lines[:10]}')
    else:
        print(f'文件不存在: {path}')

print()
print('=========== 2. 检查是否存在「人工计划覆盖排队信号」通道 ===========')
# 搜索交易计划文件是否有关联 auto_executor 的机制
for pat in ['trade_plan', 'execution_audit']:
    files = glob.glob(os.path.join(WORKSPACE, 'analysis', 'daily', f'*{pat}*.md'))
    print(f'  {pat} 文件数: {len(files)}')
    # 检查最近的文件是否提到 auto_executor / cancel / 排队
    if files:
        latest = sorted(files)[-1]
        with open(latest) as f:
            content = f.read()
        for kw in ['auto_executor', 'cancel', '排队', '队列', 'AUTO_EXECUTOR']:
            if kw.lower() in content.lower():
                print(f'    {latest} 含关键词: {kw}')

print()
print('=========== 3. 科华/汇川买入时的仓位约束核验 ===========')
# 12-01 买科华时总资产 2698272，单股上限 = 0.3 * 2700000 * 1.5? 需确认
# 激进模式 core_single_cap=0.3, 参考总本金 2700000
core_cap = 0.3
ref_capital = 2700000
max_core_single = core_cap * ref_capital
print(f'core 单股上限(参考本金270万×30%): ¥{max_core_single:,.0f}')
print(f'科华买入市值: 1200股 × 24.39 = ¥{1200*24.39:,.0f}')
print(f'汇川买入市值: 500股 × 55.28 = ¥{500*55.28:,.0f}')
print('→ 均远低于单股上限，未违反仓位约束')