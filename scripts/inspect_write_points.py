#!/usr/bin/env python3
"""AST 提取指定文件的重写型写点（json.dump / open(...,'w')）及其上下文形态。

用于盘点 21 个 backup_guard 违规文件的真实写点形态，
决定迁移方案（哪些可自动迁移、哪些需手工改造）。
"""

import ast
import os
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def classify(node, src_lines):
    """给一个违规 AST 节点分类其上下文形态。"""
    forms = []
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "dump":
        if isinstance(node.func.value, ast.Name) and node.func.value.id == "json":
            # json.dump 的第一个参数 = 数据
            data = ast.unparse(node.args[0]) if node.args else "?"
            # 第二个参数是什么
            second = ast.unparse(node.args[1]) if len(node.args) > 1 else "<none>"
            forms.append(f"json.dump(data={data[:70]}, file={second[:60]})")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "open":
        if len(node.args) >= 2:
            mode = node.args[1]
            if isinstance(mode, ast.Constant) and mode.value == "w":
                path = ast.unparse(node.args[0])[:70]
                # 父节点判定：在 with 里还是在表达式里
                forms.append(f"open(path={path}, 'w')")
    return forms


def parent_map(tree):
    p = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            p[child] = parent
    return p


def context_of(node, parents):
    """判断节点的上下文：with-stmt / assign / expr-stmt / call-arg。"""
    par = parents.get(node)
    chain = []
    cur = node
    for _ in range(4):
        par = parents.get(cur)
        if par is None:
            break
        if isinstance(par, ast.With):
            chain.append("with")
            break
        if isinstance(par, ast.Assign):
            chain.append("assign")
            break
        if isinstance(par, ast.Expr):
            chain.append("expr-stmt")
            break
        if isinstance(par, ast.Call):
            chain.append("call-arg")
        cur = par
    return ">".join(chain) if chain else "unknown"


def main():
    files = sys.argv[1:]
    for rel in files:
        path = os.path.join(WORKSPACE, rel)
        if not os.path.exists(path):
            print(f"### {rel} —— 文件不存在")
            continue
        src = open(path, encoding="utf-8").read()
        try:
            tree = ast.parse(src, filename=rel)
        except SyntaxError as e:
            print(f"### {rel} —— 语法错误: {e}")
            continue
        unparsed = ast.unparse(tree)
        exempt = (".bak" in unparsed or "shutil.copy" in unparsed
                  or "backup" in unparsed.lower())
        parents = parent_map(tree)
        lines = src.splitlines()
        hits = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            is_json_dump = (isinstance(node.func, ast.Attribute)
                            and node.func.attr == "dump"
                            and isinstance(node.func.value, ast.Name)
                            and node.func.value.id == "json")
            is_open_w = (isinstance(node.func, ast.Name) and node.func.id == "open"
                         and len(node.args) >= 2
                         and isinstance(node.args[1], ast.Constant)
                         and node.args[1].value == "w")
            if is_json_dump or is_open_w:
                hits.append((node.lineno, node, is_json_dump))
        print(f"### {rel} —— 违规点 {len(hits)}，文件级豁免={exempt}")
        for ln, node, is_dump in sorted(hits):
            snippet = lines[ln - 1].strip()[:110]
            forms = classify(node, lines)
            print(f"  L{ln} [{'json.dump' if is_dump else 'open-w'}] ctx={context_of(node, parents)}")
            print(f"      {snippet}")
            for f in forms:
                print(f"      → {f}")
        print()


if __name__ == "__main__":
    main()
