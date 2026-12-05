#!/usr/bin/env python3
"""受控验证：P0 修复方案 `_plan_blocks_signal` 是否可行（tmpdir 隔离，零污染）

构造 3 个场景：
1. 当日计划「禁买」，标的不在例外清单 → 应 BLOCK（返回 True）
2. 当日计划「禁买」，标的存在例外清单 → 应放行（返回 False）
3. 当日无交易计划文件 → 应放行（返回 False）
"""
import os
import tempfile
import re

WORKSPACE = '/Users/duguke/.openclaw/workspace'
tmp = tempfile.mkdtemp(prefix='plan_verify_')

# ── 候选实现（不写生产，仅测试用）──
def _parse_exception_list(content):
    """从计划正文提取「例外授权目标」的股票代码集合。
    例：`目标：中芯国际（688981）、中信特钢（000708）` → {'688981','000708'}"""
    codes = set()
    # 匹配「（6位数字代码）」或「(6位数字代码)」
    for m in re.finditer(r'[（(](\d{6})[)）]', content):
        codes.add(m.group(1))
    return codes


def _plan_blocks_signal(sym, today_str, content):
    """核心判据：计划含禁买 → 该标的不在例外清单则 BLOCK。
    简化：内容已传入（测试直接构造），生产版读文件。"""
    if '禁买' not in content and '预算 ¥0' not in content:
        return False
    # 例外清单
    exceptions = _parse_exception_list(content)
    return sym not in exceptions


# ── 测试用例 ──
scenarios = [
    {
        'name': 'S1: 计划禁买 + 科华不在例外 → 应 BLOCK',
        'sym': '002335',  # 科华数据
        'content': '预算 ¥0（禁买）。例外授权目标：中芯国际（688981）、中信特钢（000708）',
        'expect_block': True,
    },
    {
        'name': 'S2: 计划禁买 + 中芯在例外 → 应放行',
        'sym': '688981',  # 中芯国际
        'content': '预算 ¥0（禁买）。例外授权目标：中芯国际（688981）、中信特钢（000708）',
        'expect_block': False,
    },
    {
        'name': 'S3: 无禁买计划 → 应放行',
        'sym': '002335',
        'content': '新开仓计划：目标 汇川技术（300124）',
        'expect_block': False,
    },
]

print('=== P0 修复方案受控验证 ===')
print(f'(tmpdir: {tmp}, 不写生产)\n')
all_pass = True
for s in scenarios:
    got = _plan_blocks_signal(s['sym'], '2026-12-05', s['content'])
    ok = got == s['expect_block']
    all_pass = all_pass and ok
    status = '✅' if ok else '❌'
    print(f'{status} {s["name"]}')
    print(f'   预期 block={s["expect_block"]} | 实测 block={got}')

print()
if all_pass:
    print('🎉 3/3 场景全部通过 — P0 修复方案可行')
else:
    print('🔴 有场景未通过 — 方案需调整')

print(f'\n例外清单解析复验：')
print(f'  "中芯国际（688981）" → {_parse_exception_list("中芯国际（688981）、中信特钢（000708）")}')