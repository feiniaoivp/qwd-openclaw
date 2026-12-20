#!/usr/bin/env python3
"""analysis/safe_write.py 契约自测（对抗式）。

覆盖：
1. 基本 JSON 原子写成功
2. 写前 .bak 备份内容与旧文件一致
3. 行数防倒退触发 → 拒绝写盘且**原文件不变**
4. 备份失败（目录只读）→ 拒绝写盘（不裸覆盖）
5. 原子性：写过程中不留 .tmp_write_ 残留
6. min_lines callable（旧内容动态阈值）
7. 目标不存在时不产生 .bak
"""

import json
import os
import shutil
import stat
import sys
import tempfile

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis.safe_write import (  # noqa: E402
    BackupWriteRejected,
    backup_atomic_write,
    backup_atomic_write_text,
    old_json_line_count,
)


def main() -> int:
    fails = []

    def check(cond, label):
        if cond:
            print(f"  ✅ {label}")
        else:
            print(f"  ❌ {label}")
            fails.append(label)

    with tempfile.TemporaryDirectory() as td:
        # 1) 基本原子写
        p1 = os.path.join(td, "a.json")
        backup_atomic_write(p1, {"k": 1}, indent=2)
        check(json.load(open(p1, encoding="utf-8")) == {"k": 1}, "1 基本原子写成功")
        check(
            not any(f.startswith(".tmp_write_") for f in os.listdir(td)),
            "5 写后无 .tmp_write_ 残留",
        )
        check(
            not os.path.exists(p1 + ".bak"),
            "7 目标首次不存在时不产生 .bak",
        )

        # 2) 写前备份内容 == 旧文件内容
        backup_atomic_write(p1, {"k": 2}, indent=2)
        old = json.load(open(p1 + ".bak", encoding="utf-8"))
        check(old == {"k": 1}, "2 写前 .bak 内容与旧文件一致")
        check(json.load(open(p1, encoding="utf-8")) == {"k": 2}, "2b 新内容已落盘")

        # 3) 行数防倒退 → 拒绝写盘且原文件不变
        #    语义：min_lines = 「新内容至少要有多少行」。旧 5 行、新 3 行 → 倒退 → 拒绝。
        p3 = os.path.join(td, "c.json")
        backup_atomic_write(p3, {"a": 1, "b": 2, "c": 3}, indent=2)
        before = open(p3, encoding="utf-8").read()
        old_lines = before.count("\n") + (1 if not before.endswith("\n") else 0)
        check(old_lines == 5, f"3-0 旧文件行数=5（实测 {old_lines}）")
        try:
            backup_atomic_write(p3, {"a": 1}, indent=2, min_lines=old_lines)
            check(False, "3 行数防倒退应拒绝写盘")
        except BackupWriteRejected:
            check(True, "3 行数防倒退触发抛 BackupWriteRejected")
        check(open(p3, encoding="utf-8").read() == before, "3b 拒绝后原文件内容不变")

        # 6) min_lines callable（旧内容动态阈值）
        #    阈值必须是「行数」而非条目数 → 用 old_json_line_count 按同 indent 重算旧内容行数。
        p6 = os.path.join(td, "d.json")
        backup_atomic_write(p6, {"x": 1, "y": 2}, indent=2)
        try:
            backup_atomic_write(p6, {"x": 1}, indent=2,
                                min_lines=lambda old: old_json_line_count(old, indent=2))
            check(False, "6 callable 阈值应拒绝写盘（旧 5 行 → 新 3 行 → 倒退）")
        except BackupWriteRejected:
            check(True, "6 callable min_lines 生效")
        backup_atomic_write(p6, {"x": 1, "y": 2, "z": 3}, indent=2,
                            min_lines=lambda old: old_json_line_count(old, indent=2))
        check(True, "6b callable 阈值满足时正常写盘")
        # 6c 反例文档化：用旧**条目数**当阈值会漏放倒退（新 3 行 vs 阈值 3 → 3<3 不成立 → 写盘）
        #     故 callable 阈值语义必须用 old_json_line_count（行数），不能用 len(old)。
        #     这里断言「误用会漏放」这一事实成立（防止有人误以为 len(old) 也安全）。
        leaked = False
        try:
            backup_atomic_write(p6, {"x": 1}, indent=2,
                                min_lines=lambda old: len(old) if isinstance(old, dict) else 0)
            leaked = True
        except BackupWriteRejected:
            pass
        check(leaked, "6c 反例坐实：条目数阈值会漏放倒退（故必须用行数阈值）")
        # 恢复内容供后续断言
        backup_atomic_write(p6, {"x": 1, "y": 2, "z": 3}, indent=2)
        check(json.load(open(p6, encoding="utf-8")) == {"x": 1, "y": 2, "z": 3},
              "6d 内容已恢复")

        # 4) 备份失败 → 拒绝写盘
        sub = os.path.join(td, "ro")
        os.makedirs(sub, exist_ok=True)
        p4 = os.path.join(sub, "e.json")
        backup_atomic_write(p4, {"k": 1}, indent=2)
        os.chmod(sub, stat.S_IRUSR | stat.S_IXUSR)  # 只读目录
        try:
            backup_atomic_write(p4, {"k": 2}, indent=2)
            check(False, "4 备份失败应拒绝写盘")
        except BackupWriteRejected:
            check(True, "4 备份失败抛 BackupWriteRejected")
        except PermissionError:
            check(True, "4 备份失败抛 PermissionError（目录只读）")
        os.chmod(sub, stat.S_IRWXU)
        check(json.load(open(p4, encoding="utf-8")) == {"k": 1}, "4b 备份失败后原文件未变")

        # 文本版
        p7 = os.path.join(td, "f.txt")
        backup_atomic_write_text(p7, "hello\nworld\n")
        backup_atomic_write_text(p7, "new\n")
        check(open(p7 + ".bak", encoding="utf-8").read() == "hello\nworld\n",
              "8 文本版 .bak 内容正确")

    print()
    if fails:
        print(f"❌ selftest 失败 {len(fails)} 项：{fails}")
        return 1
    print("✅ selftest 通过：8/8 契约项")
    return 0


if __name__ == "__main__":
    sys.exit(main())
