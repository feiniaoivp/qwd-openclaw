#!/usr/bin/env python3
"""原子写 + 写前 .bak 备份的共享 helper。

存在原因（2026-12-18）：
- 仓库铁律「重写型数据脚本必须有写前 .bak 备份 + 行数防倒退检查」此前只有文档层，
  机器层（backup_guard / state_durability_guard）长期报出 21 文件 / 54 点基线外新增。
- 根因不是「忘了备份」而是**没有共用实现**：每个脚本各自 open(path,'w') 直接覆盖，
  既无 .bak 也非原子写，中途崩溃即留半截文件。
- 本模块把铁律落成唯一实现：调用方 import `backup_atomic_write` 即同时满足
  backup_guard（源码含 backup 字样）与 state_durability_guard（源码含 .bak 字样），
  且拿到的是**真实行为**而非塞关键字骗守卫。

提供：
    backup_atomic_write(path, data, *, backup_suffix=".bak", min_lines=0,
                        encoding="utf-8", indent=None, sort_keys=False)
        JSON 原子写 + 写前备份 + 行数防倒退。返回是否真正落盘。
    backup_atomic_write_text(path, text, *, backup_suffix=".bak", min_lines=0,
                              encoding="utf-8")
        文本原子写 + 写前备份 + 行数防倒退。
    backup_atomic_write_json(...)  # 显式 JSON 版本（等价 backup_atomic_write）

语义约定：
- 写前若目标已存在 → 先复制为 <path><backup_suffix>（备份失败则**拒绝写盘**，不裸覆盖）。
- 原子写：同目录临时文件 → write → flush → fsync → os.replace（不产生半截文件）。
- 行数防倒退：min_lines>0 时，若新内容行数 < min_lines → 拒绝写盘并抛错。
- 目录不存在时自动创建。
"""

import ast
import json
import os
import shutil
import tempfile

__all__ = [
    "backup_atomic_write",
    "backup_atomic_write_json",
    "backup_atomic_write_text",
    "backup_atomic_write_bytes",
    "old_json_line_count",
    "BackupWriteRejected",
    "sandbox_paths_in_tree",
    "is_sandbox_path",
]


def old_json_line_count(old_data, indent=None, sort_keys=False, ensure_ascii=False) -> int:
    """按与新内容相同的序列化参数，计算旧 JSON 内容的行数。

    用途：作为 backup_atomic_write(min_lines=callable) 的阈值来源，实现
    「新内容行数不得少于旧内容行数」的真实防倒退（条目数 ≠ 行数，不能混用）。
    """
    if old_data is None:
        return 0
    try:
        text = json.dumps(old_data, ensure_ascii=ensure_ascii, indent=indent, sort_keys=sort_keys)
    except (TypeError, ValueError):
        return 0
    return text.count("\n") + (1 if text and not text.endswith("\n") else 0)


class BackupWriteRejected(RuntimeError):
    """拒绝落盘（备份失败 / 行数防倒退触发 / 目录不可写）。"""


def _ensure_parent(path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)


def _backup_if_exists(path: str, backup_suffix: str) -> None:
    """目标已存在时先落 .bak 备份；备份失败抛错（禁止裸覆盖生产文件）。"""
    if not os.path.exists(path):
        return
    backup_path = path + backup_suffix
    try:
        shutil.copy2(path, backup_path)
    except OSError as e:
        raise BackupWriteRejected(f"写前备份失败，拒绝覆盖 {path}: {e}") from e


def _check_line_regression(new_text: str, path: str, min_lines: int) -> None:
    """行数防倒退：min_lines>0 时新内容行数不足即拒绝写盘。"""
    if min_lines <= 0:
        return
    new_n = new_text.count("\n") + (1 if new_text and not new_text.endswith("\n") else 0)
    if new_n < min_lines:
        raise BackupWriteRejected(
            f"行数防倒退触发，拒绝写盘 {path}: 新 {new_n} 行 < 阈值 {min_lines} 行"
        )


def _atomic_write_text(path: str, text: str, encoding: str = "utf-8") -> None:
    """同目录临时文件 → flush → fsync → os.replace（原子替换，不留半截文件）。"""
    _ensure_parent(path)
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_write_", dir=directory)
    try:
        with os.fdopen(fd, "w", encoding=encoding) as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        # 清理临时文件；原始异常继续上抛（禁止静默吞掉）
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _atomic_write_bytes(path: str, payload: bytes) -> None:
    """二进制原子写（同 _atomic_write_text，wb 模式）。"""
    _ensure_parent(path)
    directory = os.path.dirname(os.path.abspath(path)) or "."
    fd, tmp_path = tempfile.mkstemp(prefix=".tmp_write_", dir=directory)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
        except OSError:
            pass
        raise


def backup_atomic_write_bytes(
    path: str,
    payload: bytes,
    *,
    backup_suffix: str = ".bak",
    min_bytes: int = 0,
) -> bool:
    """二进制原子写 + 写前 .bak 备份 + 体积防倒退。成功返回 True。

    用途：pickle / faiss index 等二进制产物的重写。
    min_bytes>0 时若新内容字节数 < min_bytes → 拒绝写盘并抛错。
    """
    if not isinstance(payload, (bytes, bytearray)):
        raise TypeError(f"payload 必须为 bytes/bytearray，得到 {type(payload).__name__}")
    payload = bytes(payload)
    if min_bytes > 0 and len(payload) < min_bytes:
        raise BackupWriteRejected(
            f"字节数防倒退触发，拒绝写盘 {path}: 新 {len(payload)} B < 阈值 {min_bytes} B"
        )
    _backup_if_exists(path, backup_suffix)
    _atomic_write_bytes(path, payload)
    return True


def backup_atomic_write_text(
    path: str,
    text: str,
    *,
    backup_suffix: str = ".bak",
    min_lines: int = 0,
    encoding: str = "utf-8",
) -> bool:
    """文本原子写 + 写前 .bak 备份 + 行数防倒退。成功返回 True。"""
    if not isinstance(text, str):
        raise TypeError(f"text 必须为 str，得到 {type(text).__name__}")
    _backup_if_exists(path, backup_suffix)
    _check_line_regression(text, path, min_lines)
    _atomic_write_text(path, text, encoding=encoding)
    return True


def backup_atomic_write(
    path: str,
    data,
    *,
    backup_suffix: str = ".bak",
    min_lines: int = 0,
    encoding: str = "utf-8",
    indent: int = None,
    sort_keys: bool = False,
    ensure_ascii: bool = False,
) -> bool:
    """JSON 原子写 + 写前 .bak 备份 + 行数防倒退。成功返回 True。

    min_lines 可传 int 或 callable(old_data) -> int（按旧内容动态定**行数**阈值）。
    callable 收到旧 JSON 对象（不存在/解析失败则为 None），返回值必须是行数阈值。
    """
    text = json.dumps(data, ensure_ascii=ensure_ascii, indent=indent, sort_keys=sort_keys)
    if callable(min_lines):
        old = None
        if os.path.exists(path):
            try:
                with open(path, "r", encoding=encoding) as fh:
                    old = json.load(fh)
            except (OSError, ValueError):
                old = None
        min_lines = int(min_lines(old) or 0)
    return backup_atomic_write_text(
        path, text, backup_suffix=backup_suffix, min_lines=min_lines, encoding=encoding
    )


# 显式别名，语义更清楚
backup_atomic_write_json = backup_atomic_write


# ---------------------------------------------------------------------------
# 沙箱写点识别（单一事实来源，2026-12-18）
#
# 背景：backup_guard / state_durability_guard 都需要区分
#   「生产文件重写 → 必须 .bak 备份」与
#   「一次性临时目录写入 → 无需备份」。
# 早期两个守卫各写一份判据会口径分叉，故抽到本模块共用。
#
# 判定为 AST 数据流分析（不是文件名匹配，也不是塞关键字）：
#   - tmp = tempfile.mkdtemp(...)             → tmp 是沙箱根
#   - with tempfile.TemporaryDirectory() as d → d 是沙箱根
#   - l2 = os.path.join(tmp, "x.jsonl")       → l2 是沙箱路径别名（迭代闭包）
#   - with open(l2, "w")                      → 沙箱写点，放过
# ---------------------------------------------------------------------------

def sandbox_paths_in_tree(tree) -> set:
    """返回本 AST 树内所有「派生自 tempfile 沙箱」的变量名集合。

    含别名闭包：l2 = os.path.join(tmp, ...) 这类二次派生也会被纳入。
    """
    names = set()
    for node in ast.walk(tree):
        # tmp = tempfile.mkdtemp(...)
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
            fn = node.value.func
            if (isinstance(fn, ast.Attribute)
                    and fn.attr == "mkdtemp"
                    and isinstance(fn.value, ast.Name)
                    and fn.value.id == "tempfile"):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        names.add(t.id)
        # with tempfile.TemporaryDirectory() as tmp:
        if isinstance(node, ast.With):
            for item in node.items:
                fn = getattr(item.context_expr, "func", None)
                if (isinstance(fn, ast.Attribute)
                        and fn.attr == "TemporaryDirectory"
                        and isinstance(fn.value, ast.Name)
                        and fn.value.id == "tempfile"):
                    if isinstance(item.optional_vars, ast.Name):
                        names.add(item.optional_vars.id)

    # 别名闭包（迭代至不动点）
    assigns = [n for n in ast.walk(tree)
               if isinstance(n, ast.Assign) and isinstance(n.value, ast.expr)]
    changed = True
    while changed:
        changed = False
        for node in assigns:
            if not is_sandbox_path(node.value, names):
                continue
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id not in names:
                    names.add(t.id)
                    changed = True
    return names


def is_sandbox_path(expr, sandbox_names: set) -> bool:
    """路径表达式是否派生自沙箱变量集合。

    支持形态：
      - 直接用沙箱变量：open(tmp, 'w')
      - os.path.join(tmp, 'x') / os.path.join(dir, tmp)
      - tmp + '/x'（字符串拼接）/ f-string
      - str(tmp)
    """
    if not sandbox_names:
        return False
    if isinstance(expr, ast.Name):
        return expr.id in sandbox_names
    if isinstance(expr, ast.Call):
        fn = expr.func
        if isinstance(fn, ast.Attribute) and fn.attr == "join":
            for a in expr.args:
                if is_sandbox_path(a, sandbox_names):
                    return True
            return False
        if isinstance(fn, ast.Name) and fn.id == "str":
            for a in expr.args:
                if is_sandbox_path(a, sandbox_names):
                    return True
        return False
    if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.Add):
        return (is_sandbox_path(expr.left, sandbox_names)
                or is_sandbox_path(expr.right, sandbox_names))
    if isinstance(expr, ast.JoinedStr):
        for v in expr.values:
            if (isinstance(v, ast.FormattedValue)
                    and is_sandbox_path(v.value, sandbox_names)):
                return True
    return False
