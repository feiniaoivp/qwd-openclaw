#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
数据湖路径硬编码门禁（stock_data_path_guard.py） — 2026-12-18 立项
================================================================================
背景
----
本仓历史上同时存在两个都叫 "stock_data" 的目录：
  - 全市场湖  `data/stock_data`  （WORKSPACE 派生，语义无歧义）
  - 基准池    `~/stock_data`       （家目录绝对路径，**与工作区同名的另一个目录**）

两者覆盖/文件名/表头/起始都不同（见 analysis/data_paths.py 文档），
但名字撞车 → 12-18 深究时发现 `analysis/alpha_beta_attr.py` 读的基准池
**完全不在数据新鲜度守卫覆盖范围内**（守卫只查全市场湖 → 假绿）。

本门禁防止硬编码回潮，判定分两级：
  - **HIGH（H1）**：出现家目录绝对路径字面量 `/Users/duguke/stock_data`
    → 这是**歧义源**，必须走 `analysis.data_paths.BASELINE_STOCK_DATA_DIR`。
  - **LOW（L2）**：出现 `os.path.join(WORKSPACE, "data", "stock_data")`
    这类工作区派生写法 → 语义无歧义，**仅报告不阻断**（存量 20+ 处，
    强行改造会扩大本次变更面；已由 analysis/data_paths.py 提供
    LAKE_STOCK_DATA_DIR 供后续渐进迁移）。

为什么 L2 不阻断
----------------
「统一路径定义」的价值在于消除**歧义**（两个同名目录），
而非消灭所有 `os.path.join` 写法。把工作区派生路径也禁掉属于过度门禁，
会制造大量无收益改动与误报噪音。

豁免
----
- `analysis/data_paths.py` 自身（SSOT 定义处，必须含默认路径）
- `backups/`、`memory/`、`.learnings/`、`logs/`（历史归档/证据，不是生产代码）
- 注释与 docstring 中的路径提及（不构成行为硬编码）

退出码
------
- 0 = 通过
- 1 = 存在 H1 违规（新增硬编码回潮）
- 2 = 参数/环境错误

用法
----
    python3 scripts/stock_data_path_guard.py
    python3 scripts/stock_data_path_guard.py --selftest
"""
import os
import sys
import ast
import re
import io
import tokenize
import subprocess

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# H1: 家目录绝对路径字面量（歧义源，必须阻断）
# ⚠️ 用拼接构造，避免本文件自身含完整字面量 → 自扫描不会自我误报。
H1_PATTERN = re.compile("/Users/duguke/" + r"stock_data")

# L2: 工作区派生路径写法（语义无歧义，仅报告）
L2_PATTERN = re.compile(r"""["']stock_data["']""")

EXEMPT_FILES = {
    os.path.join("analysis", "data_paths.py"),   # SSOT 定义处
    os.path.join("scripts", "stock_data_path_guard.py"),  # 检测器本体（含模式字面量）
}

EXEMPT_DIRS = ("backups/", "memory/", ".learnings/", "logs/", "data/",
               ".git/", "skills/", "analysis/daily/")


def _is_exempt(path: str) -> bool:
    rel = os.path.relpath(path, WORKSPACE)
    if rel in EXEMPT_FILES:
        return True
    norm = rel.replace(os.sep, "/")
    return any(norm.startswith(d) for d in EXEMPT_DIRS)


def _tracked_py_files():
    """git 跟踪的 .py 文件（排除未跟踪的新文件与备份目录）。"""
    try:
        out = subprocess.run(["git", "ls-files", "*.py"], cwd=WORKSPACE,
                             capture_output=True, text=True, timeout=60)
        if out.returncode == 0 and out.stdout.strip():
            return [l.strip() for l in out.stdout.splitlines() if l.strip()]
    except Exception as exc:
        print(f"⚠️ git ls-files 失败: {exc}")
    # 兑底：手工遍历（排除大目录）
    files = []
    for root, dirs, fnames in os.walk(WORKSPACE):
        dirs[:] = [d for d in dirs if d not in (".git", "backups", "memory", "logs",
                                               "data", "node_modules", ".openclaw")]
        rel_root = os.path.relpath(root, WORKSPACE).replace(os.sep, "/")
        if rel_root.startswith(EXEMPT_DIRS):
            continue
        for fn in fnames:
            if fn.endswith(".py"):
                files.append(os.path.join(root, fn))
    return files


def _code_lines(path: str):
    """返回 (行号, 代码部分文本) 列表。

    只剔除**真注释**与**docstring**；字符串赋值（如 `X = "/path"`）必须参与判定
    —— 那正是硬编码的形式（2026-12-18 自测抓到的首版 bug：首版用 AST 排除
    所有字符串常量行 → 字符串赋值反而漏检）。

    - 纯注释行 / 行尾注释：只取注释之前的代码部分；代码部分为空则整行跳过。
    - docstring（模块/类/函数的第一个字符串语句）：整行跳过。
    """
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except Exception:
        return []
    try:
        tree = ast.parse(src)
    except SyntaxError:
        # 语法错误文件不做判定（避免误报），交给其他门禁
        return []

    # 1) docstring 行（AST 精确识别，不误伤普通字符串赋值）
    doc_lines = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef,
                             ast.AsyncFunctionDef, ast.ClassDef)):
            body = getattr(node, "body", None)
            if (body and isinstance(body[0], ast.Expr)
                    and isinstance(body[0].value, ast.Constant)
                    and isinstance(body[0].value.value, str)):
                end = body[0].end_lineno or body[0].lineno
                for ln in range(body[0].lineno, end + 1):
                    doc_lines.add(ln)

    # 2) 每行的注释起始列（-1 = 无注释）
    comment_col = {}
    try:
        for tok in tokenize.generate_tokens(io.StringIO(src).readline):
            if tok.type == tokenize.COMMENT:
                comment_col.setdefault(tok.start[0], tok.start[1])
    except Exception as exc:
        # tokenize 失败 → 注释剥离降级（不阻断判定），但必须可见告警
        print(f"⚠️ tokenize 失败（{os.path.basename(path)}）: {exc}；注释行将按原样参与判定")

    out = []
    for i, line in enumerate(src.splitlines(), 1):
        if i in doc_lines:
            continue
        code = line
        if i in comment_col:
            code = line[:comment_col[i]]
        if not code.strip():
            continue
        out.append((i, code))
    return out


def scan():
    """扫描全仓，返回 (h1_violations, l2_warnings)。

    h1_violations: [(relpath, lineno, text)]
    l2_warnings:   [(relpath, lineno, text)]
    """
    h1, l2 = [], []
    for rel in _tracked_py_files():
        path = os.path.join(WORKSPACE, rel)
        if _is_exempt(path):
            continue
        for lineno, line in _code_lines(path):
            if H1_PATTERN.search(line):
                h1.append((rel, lineno, line.strip()))
            elif L2_PATTERN.search(line):
                l2.append((rel, lineno, line.strip()))
    return h1, l2


def _selftest():
    """对抗自测：构造违规样本，确认判定函数能区分 H1 / L2 / 豁免。"""
    import tempfile
    cases = []

    # 1. H1 真违规：家目录绝对路径（代码行）
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                     dir=WORKSPACE) as f:
        f.write('X = "/Users/duguke/stock_data"\n')
        p1 = f.name
    try:
        lines = _code_lines(p1)
        got = any(H1_PATTERN.search(t) for _, t in lines)
        cases.append(("H1 代码行应命中", got is True))
    finally:
        os.unlink(p1)

    # 2. H1 在注释里 → 不算违规
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                     dir=WORKSPACE) as f:
        f.write('# 路径 /Users/duguke/stock_data 是历史写法\nX = 1\n')
        p2 = f.name
    try:
        lines = _code_lines(p2)
        got = any(H1_PATTERN.search(t) for _, t in lines)
        cases.append(("H1 注释行应豁免", got is False))
    finally:
        os.unlink(p2)

    # 3. H1 在 docstring 里 → 不算违规
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                     dir=WORKSPACE) as f:
        f.write('"""背景: /Users/duguke/stock_data 基准池。"""\nX = 1\n')
        p3 = f.name
    try:
        lines = _code_lines(p3)
        got = any(H1_PATTERN.search(t) for _, t in lines)
        cases.append(("H1 docstring 应豁免", got is False))
    finally:
        os.unlink(p3)

    # 4. L2 工作区派生写法 → 只报告
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                     dir=WORKSPACE) as f:
        f.write('D = os.path.join(WORKSPACE, "data", "stock_data")\n')
        p4 = f.name
    try:
        lines = _code_lines(p4)
        got_h1 = any(H1_PATTERN.search(t) for _, t in lines)
        got_l2 = any(L2_PATTERN.search(t) for _, t in lines)
        cases.append(("L2 不判 H1", got_h1 is False))
        cases.append(("L2 应被报告", got_l2 is True))
    finally:
        os.unlink(p4)

    # 5. SSOT 定义处豁免
    cases.append(("data_paths.py 在豁免名单",
                  _is_exempt(os.path.join(WORKSPACE, "analysis", "data_paths.py"))))

    # 6. backups/ 豁免
    cases.append(("backups/ 在豁免名单",
                  _is_exempt(os.path.join(WORKSPACE, "backups", "x", "y.py"))))

    # 7. 正常代码无误报
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False,
                                     dir=WORKSPACE) as f:
        f.write("from analysis.data_paths import find_stock_csv\nX = find_stock_csv('600030')\n")
        p7 = f.name
    try:
        lines = _code_lines(p7)
        got = any(H1_PATTERN.search(t) or L2_PATTERN.search(t) for _, t in lines)
        cases.append(("正常代码无误报", got is False))
    finally:
        os.unlink(p7)

    ok = True
    for name, passed in cases:
        print(f"  {'✅' if passed else '❌'} {name}")
        ok = ok and passed
    print(f"\n自测: {sum(1 for _, p in cases if p)}/{len(cases)} 通过")
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        return _selftest()

    h1, l2 = scan()
    print(f"🔍 stock_data 路径硬编码门禁")
    print(f"   H1（歧义源，家目录绝对路径）: {len(h1)} 处")
    print(f"   L2（工作区派生，仅报告）      : {len(l2)} 处")

    if l2:
        by_file = {}
        for rel, ln, txt in l2:
            by_file.setdefault(rel, []).append(ln)
        print(f"\nℹ️ L2 工作区派生路径（建议渐进迁移到 data_paths.LAKE_STOCK_DATA_DIR）：")
        for rel in sorted(by_file):
            print(f"   {rel}: {by_file[rel]}")

    if h1:
        print(f"\n🔴 H1 违规：必须改走 analysis/data_paths.BASELINE_STOCK_DATA_DIR")
        for rel, ln, txt in h1:
            print(f"   {rel}:{ln}: {txt}")
        print(f"\n❌ 存在 {len(h1)} 处硬编码回潮（exit 1）")
        return 1

    print(f"\n✅ 无 H1 硬编码（exit 0）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
