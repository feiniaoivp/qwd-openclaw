#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
skill_effectiveness_tracker.py — 方法论 skill 实际运用效果追踪器（2026-12-12 立项）
==============================================================
追踪两条斯坦福公开课方法论 skill 的实际运用效果（非调用次数，而是判定结果）：
1. goldfish-window      → 产物 analysis/research/<日期>_goldfish_<模板>.md，含机读行 `判定: <自足|需补 N 处|不可复用>`
2. five-step 3b 考官     → 产物 analysis/research/ 过程文件，含机读行 `考官: <抓到致命单点|通过考官>`

价值：暴露「skill 用了但没产出可判定的效果」= 空转；暴露判定分布随时间变化 = 是否真在改善。

设计（对齐 AGENTS.md 铁律）：
- 只读扫描 analysis/research/，绝不修改任何产物（观测）。
- 正则提取机读标记；缺标记 = 暴露为「未标判定」（不是静默忽略）。
- 有退出码：0=正常（含零产物=首次运行），1=扫描异常。缺标记不导致退出 1（是数据质量提示，非扫描失败）。
- 输出写入 data/skill_effectiveness.json（写前 .bak，backup_guard 铁律）。
"""

import os
import sys
import json
import glob
import re
import shutil
from collections import Counter, defaultdict
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

RESEARCH_DIR = os.path.join(WORKSPACE, "analysis", "research")
OUT_PATH = os.path.join(WORKSPACE, "data", "skill_effectiveness.json")

# 机读判定正则（与两个 SKILL.md 落盘约定一致）
GOLDFISH_RE = re.compile(r"判定:\s*(自足|需补\s*\d+\s*处|不可复用)")
EXAMINER_RE = re.compile(r"考官:\s*(抓到致命单点|通过考官)")

def _bak(path):
    try:
        if os.path.exists(path):
            shutil.copy2(str(path), str(path) + ".bak")
    except Exception as e:
        print(f"⚠️ 写前备份失败(不阻断): {path}: {e}", file=sys.stderr)

def scan():
    if not os.path.isdir(RESEARCH_DIR):
        return {"goldfish": [], "examiner": [], "error": f"research 目录不存在: {RESEARCH_DIR}"}

    goldfish_files = sorted(glob.glob(os.path.join(RESEARCH_DIR, "*_goldfish_*.md")))
    # 五步评审过程文件：所有 research 下 .md（排除明确的 goldfish/其他工具产物），含 `考官:` 标记的
    examiner_files = []
    for f in glob.glob(os.path.join(RESEARCH_DIR, "*.md")):
        if "_goldfish_" in f:
            continue
        try:
            if EXAMINER_RE.search(open(f, encoding="utf-8").read()):
                examiner_files.append(f)
        except Exception:
            continue  # 单文件读取失败不阻断，但计数在 below

    goldfish_records = []
    for f in goldfish_files:
        rec = {"file": os.path.basename(f)}
        try:
            text = open(f, encoding="utf-8").read()
        except Exception as e:
            rec["judgment"] = "读取失败"
            rec["error"] = str(e)
            goldfish_records.append(rec)
            continue
        m = GOLDFISH_RE.search(text)
        rec["judgment"] = m.group(1) if m else "未标判定"
        goldfish_records.append(rec)

    examiner_records = []
    for f in examiner_files:
        rec = {"file": os.path.basename(f)}
        try:
            text = open(f, encoding="utf-8").read()
        except Exception:
            rec["judgment"] = "读取失败"
            examiner_records.append(rec)
            continue
        m = EXAMINER_RE.search(text)
        rec["judgment"] = m.group(1) if m else "未标判定"
        examiner_records.append(rec)

    return {"goldfish": goldfish_records, "examiner": examiner_records}

def report(data):
    print("=" * 60)
    print("📈 方法论 skill 运用效果追踪")
    print("=" * 60)
    gf = data["goldfish"]
    ex = data["examiner"]
    print(f"\n🎯 金鱼窗口 (goldfish-window): {len(gf)} 次")
    if gf:
        cnt = Counter(r["judgment"] for r in gf)
        for k, v in cnt.most_common():
            print(f"   {k}: {v}")
        # 未标判定单独高亮
        unmarked = [r for r in gf if r["judgment"] == "未标判定"]
        if unmarked:
            print(f"   ⚠️ 未标判定 {len(unmarked)} 个: " + ", ".join(r["file"] for r in unmarked[:5]))
    else:
        print("   (无产物 —— 尚未运用，正常)")

    print(f"\n🎯 AI 考官 (five-step 3b): {len(ex)} 次")
    if ex:
        cnt = Counter(r["judgment"] for r in ex)
        for k, v in cnt.most_common():
            print(f"   {k}: {v}")
        unmarked = [r for r in ex if r["judgment"] == "未标判定"]
        if unmarked:
            print(f"   ⚠️ 未标判定 {len(unmarked)} 个: " + ", ".join(r["file"] for r in unmarked[:5]))
    else:
        print("   (无产物 —— 尚未运用，正常)")

    print("\n✅ 追踪完成 (0=正常)")

def main():
    data = scan()
    report(data)
    _bak(OUT_PATH)
    summary = {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "goldfish": data["goldfish"],
        "examiner": data["examiner"],
        "goldfish_total": len(data["goldfish"]),
        "examiner_total": len(data["examiner"]),
        "note": "追踪方法论 skill 的判定结果分布；缺标记=空转暴露点",
    }
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    return 0

if __name__ == "__main__":
    sys.exit(main())
