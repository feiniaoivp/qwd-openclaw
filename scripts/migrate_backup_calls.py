#!/usr/bin/env python3
"""AST 定位的 backup_atomic_write 迁移器（2026-12-18）。

用途：把 N 个生产脚本里的「open(path,'w') + json.dump(...)」重写型写点
迁到共享 helper `analysis.safe_write.backup_atomic_write`，
使 backup_guard / state_durability_guard 同时满足，且拿到真实行为
（写前 .bak + 原子写 + 行数防倒退），而不是塞关键字骗守卫。

铁律遵守（AGENTS.md「批量代码改写禁止文本正则定位」）：
1. 插入点用 **AST 语义定位**（顶层结构 + end_lineno），不用文本正则命中；
2. 改写后做 **顶层结构保序对照**；
3. 做 **行数算术验证**（只做减法：删 N 行、加 M 行，净变化可解释）；
4. 每文件改前留 `.bak`（自身即备份），可回滚。

安全设计：默认 dry-run；--apply 才落盘。改完逐文件 py_compile + import 冒烟由调用方验证。

唯一性声明（2026-12-18）：本脚本是**备份写点迁移的唯一工具**。
原文本正则版 `scripts/apply_backup_fixes.py`（仅覆盖 4 文件、无原子写/无语法自检）
已归档至 `backups/tools-archive/apply_backup_fixes.py.archived-20261218`，
理由与能力对比见 `backups/tools-archive/README-20261218.md`。
禁止再新建第二份同职工具。
"""

import argparse
import ast
import os
import shutil
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def _is_json_dump(node):
    # with 体里的 json.dump(...) 是 ast.Expr 包装的 ast.Call → 必须解包
    if isinstance(node, ast.Expr):
        node = node.value
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "dump"
        and isinstance(node.func.value, ast.Name)
        and node.func.value.id == "json"
    )


def _open_write_mode(node):
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
            and node.func.id == "open"):
        return False
    if len(node.args) < 2:
        return False
    mode = node.args[1]
    return isinstance(mode, ast.Constant) and mode.value == "w"


def find_write_sites(tree):
    """找出可迁移的写点：
    - 形态 A：`with open(PATH, 'w', ...) as f: json.dump(DATA, f, ...)`
    - 形态 B：`json.dump(DATA, open(PATH, 'w'), ...)`
    返回 [(kind, with_stmt_node_or_None, open_node, dump_node, path_expr, data_expr, indent)]
    """
    sites = []
    for node in ast.walk(tree):
        if isinstance(node, ast.With):
            for item in node.items:
                call = item.context_expr
                if not _open_write_mode(call):
                    continue
                # with 体里必须有 json.dump(..., f)
                target_name = None
                if isinstance(item.optional_vars, ast.Name):
                    target_name = item.optional_vars.id
                dump = None
                for stmt in node.body:
                    if not _is_json_dump(stmt):
                        continue
                    dcall = stmt.value if isinstance(stmt, ast.Expr) else stmt
                    if len(dcall.args) < 2:
                        continue
                    second = dcall.args[1]
                    if (target_name and isinstance(second, ast.Name)
                            and second.id == target_name):
                        dump = dcall
                        break
                if dump is None:
                    continue
                # 严格：with 体必须**只有** 这一条 json.dump（多语句则需手工处理）
                if len(node.body) != 1:
                    continue
                sites.append({
                    "kind": "with",
                    "with_node": node,
                    "open_node": call,
                    "dump_node": dump,
                    "path": call.args[0],
                    "data": dump.args[0],
                    "dump_kw": dump.keywords,
                    "indent": node.col_offset,
                })
            # 形态 C：`with open(PATH,'w') as f: f.write(TEXT)` → 文本写
            for item in node.items:
                call = item.context_expr
                if not _open_write_mode(call):
                    continue
                target_name = None
                if isinstance(item.optional_vars, ast.Name):
                    target_name = item.optional_vars.id
                if not target_name or len(node.body) != 1:
                    continue
                stmt = node.body[0]
                if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)):
                    continue
                wcall = stmt.value
                if not (isinstance(wcall.func, ast.Attribute) and wcall.func.attr == "write"):
                    continue
                if not (isinstance(wcall.func.value, ast.Name)
                        and wcall.func.value.id == target_name):
                    continue
                if not wcall.args:
                    continue
                sites.append({
                    "kind": "text",
                    "with_node": node,
                    "open_node": call,
                    "dump_node": stmt,
                    "path": call.args[0],
                    "data": wcall.args[0],
                    "dump_kw": [],
                    "indent": node.col_offset,
                })
        elif _is_json_dump(node):
            # 形态 B：json.dump(DATA, open(PATH,'w'), ...)
            call = node.value if isinstance(node, ast.Expr) else node
            if len(call.args) < 2:
                continue
            inner = call.args[1]
            if not _open_write_mode(inner):
                continue
            sites.append({
                "kind": "inline",
                "with_node": None,
                "open_node": inner,
                "dump_node": call,
                "path": inner.args[0],
                "data": call.args[0],
                "dump_kw": call.keywords[1:],
                "indent": node.col_offset,
            })
    return sites


def render_call(site, helper="backup_atomic_write"):
    """生成替换调用文本。形态 C（文本写）用 backup_atomic_write_text。"""
    path_src = ast.unparse(site["path"])
    data_src = ast.unparse(site["data"])
    if site.get("kind") == "text":
        return f"backup_atomic_write_text({path_src}, {data_src})"
    parts = [path_src, data_src]
    kwmap = {kw.arg: kw.value for kw in site["dump_kw"] if kw.arg}
    # indent / sort_keys：默认值与 json.dump 一致（None / False），只在显式出现时传
    for kw in ("indent", "sort_keys"):
        if kw in kwmap:
            parts.append(f"{kw}={ast.unparse(kwmap[kw])}")
    # ensure_ascii：json.dump 默认 True，helper 默认 False → 必须显式传，否则中文输出字节会变
    if "ensure_ascii" in kwmap:
        parts.append(f"ensure_ascii={ast.unparse(kwmap['ensure_ascii'])}")
    else:
        parts.append("ensure_ascii=True")
    return f"{helper}({', '.join(parts)})"


def ensure_sys_path_template(src, module_path="analysis/safe_write.py"):
    """确保脚本顶部有 sys.path 样板（AGENTS.md 强制模板），否则 from analysis.* 导入会失败。

    返回 (new_src, changed, inserted_lines)。已存在则不动。
    """
    tree = ast.parse(src)
    # 样板存在性检测：只要已做 sys.path.insert 即视为已有（比变量名检测更贴合真实语义，
    # 且能识别别名形式 `_WORKSPACE` / `_os` / `_sys`——这是 2026-12-18 踩到的真 bug：
    # bs_session.py 已有别名样板，变量名检测未认出 → 迁移器又插一份裸 os/sys → NameError）
    has_bootstrap = "sys.path.insert" in src
    if has_bootstrap:
        return src, False, 0
    # 插到文件最前（docstring 之后）：样板自带 import os/sys → 必定早于任何依赖，
    # 不会出现「WORKSPACE = os.getenv(...) 执行时 os 尚未导入」的 NameError。
    lines = src.splitlines(keepends=True)
    insert_at = 0
    try:
        mod = ast.parse(src)
        if mod.body and isinstance(mod.body[0], ast.Expr) \
                and isinstance(mod.body[0].value, ast.Constant) \
                and isinstance(mod.body[0].value.value, str):
            insert_at = max(insert_at, mod.body[0].end_lineno)
    except SyntaxError:
        pass
    # shebang / 编码声明必须在首行
    for i, ln in enumerate(lines[:2]):
        if ln.startswith("#!") or ln.startswith("# -*-"):
            insert_at = max(insert_at, i + 1)
    boot = (
        "import os\n"
        "import sys\n"
        "\n"
        "WORKSPACE = os.getenv(\"WORKSPACE\", \"/Users/duguke/.openclaw/workspace\")\n"
        "for _p in (WORKSPACE, os.path.join(WORKSPACE, \"analysis\")):\n"
        "    if _p not in sys.path:\n"
        "        sys.path.insert(0, _p)\n"
        "\n"
    )
    # ⚠️ 2026-12-18 真 bug 修复（router.py NameError: name 'os' is not defined）：
    #   旧逻辑：文件已有 `import os` 时删掉样板的 `import os`，
    #   但样板可能插在 `import os` **之前**（router.py: 样板 L12，`import os` L18）
    #   → WORKSPACE = os.getenv(...) 执行时 os 未定义 → 模块级 NameError。
    #   修法：样板**永远自带** import os / import sys（重复 import 无害、幂等），
    #   且插到文件最前（docstring 之后）→ 必然早于任何其它顶层代码。
    boot_lines_list = boot.splitlines(keepends=True)
    inserted = len(boot_lines_list)
    lines.insert(insert_at, "".join(boot_lines_list))
    return "".join(lines), True, inserted


def ensure_import(src, module="analysis.safe_write", names=None):
    """若缺少 import 则在最后一个顶层 import 之后插入；返回 (new_src, changed)。"""
    if names is None:
        names = ("backup_atomic_write",)
    tree = ast.parse(src)
    already = False
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module == module:
            got = {a.name for a in node.names}
            if set(names).issubset(got):
                already = True
    if already:
        return src, False
    last_import_end = 0
    boot_end = 0
    for node in tree.body:
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            last_import_end = max(last_import_end, node.end_lineno or node.lineno)
        # 识别 sys.path 样板：含 sys.path.insert 的顶层 for/if/assign 区间
        node_src = ast.unparse(node)
        if "sys.path" in node_src:
            boot_end = max(boot_end, node.end_lineno or node.lineno)
        # WORKSPACE 变量赋值也必须在 import 之前（import 需要 WORKSPACE 已定义）
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id in ("WORKSPACE", "_WORKSPACE"):
                    boot_end = max(boot_end, node.end_lineno or node.lineno)
    lines = src.splitlines(keepends=True)
    stmt = f"from {module} import {', '.join(names)}\n"
    # import 必须排在 sys.path 样板**之后**（否则脚本模式 ModuleNotFoundError）
    insert_at = max(last_import_end, boot_end)
    lines.insert(insert_at, stmt)
    return "".join(lines), True


def migrate_file(rel_path, apply=False, helper="backup_atomic_write"):
    path = os.path.join(WORKSPACE, rel_path)
    with open(path, "r", encoding="utf-8") as f:
        src = f.read()
    tree = ast.parse(src, filename=rel_path)
    sites = find_write_sites(tree)
    if not sites:
        return {"file": rel_path, "changed": False, "reason": "无可迁移写点", "sites": 0}

    lines = src.splitlines(keepends=True)
    # 收集要替换的行区间（1-based，含端点）
    replacements = []
    for s in sites:
        if s["kind"] in ("with", "text"):
            with_n = s["with_node"]
            start = with_n.lineno
            end = with_n.end_lineno
            replacements.append((start, end, s))
        else:
            d = s["dump_node"]
            replacements.append((d.lineno, d.end_lineno, s))

    # 去重 + 排序（按起始行倒序替换，避免行号漂移）
    seen = set()
    uniq = []
    for r in sorted(replacements, key=lambda x: x[0]):
        key = (r[0], r[1])
        if key in seen:
            continue
        seen.add(key)
        uniq.append(r)

    # 语义自检：path 与 data 不得指向同一表达式（除非源码本来如此）
    for s in sites:
        p_src = ast.unparse(s["path"])
        d_src = ast.unparse(s["data"])
        if p_src == d_src:
            return {"file": rel_path, "changed": False,
                    "reason": (f"语义异常：path 与 data 指向同一表达式 `{p_src}`"
                               f"（疑似变量泄漏，迁移器 bug，拒绝落盘）"),
                    "sites": len(uniq)}

    out = []
    idx = 0  # 0-based 游标
    removed = 0
    replaced_lines = 0
    for start, end, s in uniq:
        out.extend(lines[idx:start - 1])
        pad = " " * s["indent"]
        call = render_call(s, helper=helper)
        out.append(f"{pad}{call}\n")
        idx = end
        removed += (end - start + 1)
        replaced_lines += 1
    out.extend(lines[idx:])

    new_src = "".join(out)
    new_src, boot_changed, boot_lines = ensure_sys_path_template(new_src)
    needed = {"backup_atomic_write"}
    if any(s.get("kind") == "text" for s in sites):
        needed.add("backup_atomic_write_text")
    new_src, imp_changed = ensure_import(new_src, names=sorted(needed))

    # 顶层结构保序对照：顶层节点类型序列必须一致（允许数量变化，因为 with→expr 是嵌套变化，
    # 但顶层 def/class 序列必须完全一致）
    def top_signature(src_text):
        t = ast.parse(src_text)
        return [
            (type(n).__name__, getattr(n, "name", None))
            for n in t.body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]

    before_sig = top_signature(src)
    after_sig = top_signature(new_src)
    if before_sig != after_sig:
        return {"file": rel_path, "changed": False,
                "reason": f"顶层结构保序对照失败: {before_sig} != {after_sig}", "sites": len(uniq)}

    old_lines = len(src.splitlines())
    new_lines = len(new_src.splitlines())
    delta = new_lines - old_lines
    # 行数算术自检：Δ 必须能被「写点删行 + import(+1) + sys.path 样板(+10)」完全解释
    #   删行数 = 被替换区间总行数 - 替换行数（每个写点变成 1 行）
    #   预期 Δ = -removed_lines + replaced_lines + imp_lines + boot_lines
    imp_lines = 1 if imp_changed else 0
    # boot_lines 由 ensure_sys_path_template 直接回报（不做文本反推）
    expected_delta = -(removed - replaced_lines) + imp_lines + boot_lines
    if delta != expected_delta:
        return {"file": rel_path, "changed": False,
                "reason": (f"行数算术异常：旧 {old_lines} 行 → 新 {new_lines} 行 (Δ{delta})，"
                           f"预期 Δ{expected_delta}（删写点 -{removed - replaced_lines} + import {imp_lines} + 样板 {boot_lines}）"),
                "sites": len(uniq)}

    # 语法自检：新源码必须能 parse（防形态 C 产生非法 with 残留）
    try:
        ast.parse(new_src, filename=rel_path)
    except SyntaxError as e:
        return {"file": rel_path, "changed": False,
                "reason": f"迁移后语法错误（拒绝落盘）：{e}", "sites": len(uniq)}

    # 导入顺序自检：from analysis.safe_write import 必须出现在 sys.path 插入**之后**
    if imp_changed:
        try:
            mod = ast.parse(new_src, filename=rel_path)
            boot_line = None
            imp_line = None
            for node in mod.body:
                if "sys.path.insert" in ast.unparse(node):
                    boot_line = node.end_lineno or node.lineno
                if (isinstance(node, ast.ImportFrom)
                        and node.module == "analysis.safe_write"):
                    imp_line = node.lineno
            if boot_line is not None and imp_line is not None and imp_line < boot_line:
                return {"file": rel_path, "changed": False,
                        "reason": (f"导入顺序错误：safe_write import 在行 {imp_line}，"
                                   f"早于 sys.path 样板（行 {boot_line}）→ 脚本模式会 ModuleNotFoundError"),
                        "sites": len(uniq)}
        except SyntaxError:
            pass

    if not apply:
        return {"file": rel_path, "changed": False, "dry_run": True, "sites": len(uniq),
                "old_lines": old_lines, "new_lines": new_lines, "delta": delta,
                "removed": removed, "import_changed": imp_changed,
                "bootstrap_changed": boot_changed}

    # 备份后落盘（原子）
    shutil.copy2(path, path + ".bak.pre-migrate")
    tmp = path + ".tmp_migrate"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(new_src)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return {"file": rel_path, "changed": True, "sites": len(uniq),
            "old_lines": old_lines, "new_lines": new_lines, "delta": delta,
            "removed": removed, "import_changed": imp_changed,
            "bootstrap_changed": boot_changed}


def main():
    ap = argparse.ArgumentParser(description="AST 定位的 backup_atomic_write 迁移器")
    ap.add_argument("files", nargs="+", help="相对路径（analysis/xxx.py 或 scripts/xxx.py）")
    ap.add_argument("--apply", action="store_true", help="真正落盘（默认 dry-run）")
    args = ap.parse_args()
    rc = 0
    for rel in args.files:
        try:
            r = migrate_file(rel, apply=args.apply)
        except (SyntaxError, OSError) as e:
            print(f"❌ {rel}: {e}")
            rc = 1
            continue
        if r.get("changed"):
            print(f"✅ {rel}: 迁移 {r['sites']} 写点，行 {r['old_lines']}→{r['new_lines']} (Δ{r['delta']})")
        elif r.get("dry_run"):
            print(f"🔍 {rel}: dry-run {r['sites']} 写点，行 {r['old_lines']}→{r['new_lines']} (Δ{r['delta']})")
        else:
            print(f"⏭️  {rel}: {r.get('reason')}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
