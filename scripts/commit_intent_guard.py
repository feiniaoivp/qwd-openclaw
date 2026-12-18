#!/usr/bin/env python3
"""提交集意图门禁（RC=3 promote 结构性修复）

背景
----
`git.targeted-commit-swept-prestaged` 同主题「提交集超出意图」已第 3 次实证
（2026-11-05 索引连坐 13 文件 / 2026-12-18 00:30 误卷 28 文件 /
2026-12-19 00:39 `git commit -- <paths>` 绕过暂存区卷走同文件他人未暂存 hunk）。

根因
----
`git commit -- <paths>` 的 git 语义 = 「提交工作区中这些路径的**当前内容**，
**绕过暂存区**」。它看似是「路径限定」，实则是「工作区路径级快照提交」——
同文件他人未暂存的改动会被一并卷入。本仓多会话并行（同一文件常有多人改动），
该写法是**误卷的直接成因**，不能作为防法。

本门禁（第 2 层防线）
--------------------
静态扫描仓库内**可执行**的 git 提交调用，检出：
  H1  路径式提交：`git commit ... -- <path>`（绕过暂存区，危险）
  H2  `git commit -a` / `--all`（自动暂存所有已跟踪文件改动，含他人改动）
  H3  `git add -A` / `git add .`（自动暂存全仓，含他人改动）
  H4  `git commit --amend`（改写已发布历史，多会话并行下高危）

棘轮模式：存量仅报告（历史债务不阻断），**新增违规才 fail**，
避免误伤本仓大量历史脚本。基线存 `data/commit_intent_baseline.json`。

用法
----
  python3 scripts/commit_intent_guard.py             # 实跑（exit 1 = 有新增违规）
  python3 scripts/commit_intent_guard.py --selftest  # 对抗性自测
  python3 scripts/commit_intent_guard.py --baseline  # 固化当前存量违规为基线（慎用）
"""
import json
import os
import re
import subprocess
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
BASELINE = os.path.join(WORKSPACE, "data", "commit_intent_baseline.json")

# 扫描范围：仓库内脚本/文档（排除 .git / node_modules / 数据产物目录）
SCAN_DIRS = ["scripts", "analysis", "agents", "memory", ".learnings"]
SCAN_EXT = {".py", ".sh", ".bash", ".zsh", ".md", ".json", ".yaml", ".yml"}
SKIP_DIR_PARTS = {".git", "node_modules", "__pycache__", ".venv", "venv",
                  "data/runtime", "backups", "logs"}

# 危险模式定义：(违规 id, 正则, 说明)
# 注意：正则只做「粗筛」，命中后再做行内语义排除（见 _is_real_violation）。
VIOLATION_PATTERNS = [
    ("H1_path_commit",
     re.compile(r"\bgit\s+commit\b[^\n;&|]*?\s--\s+\S"),
     "路径式提交 `git commit -- <paths>`：绕过暂存区，提交工作区当前内容，会卷入同文件他人未暂存改动"),
    ("H2_commit_all",
     re.compile(r"\bgit\s+commit\b[^\n;&|]*?(?:-a\b|--all\b)"),
     "`git commit -a/--all`：自动暂存所有已跟踪文件改动（含他人改动）"),
    ("H3_add_all",
     re.compile(r"\bgit\s+add\b[^\n;&|]*?(?:-A\b|--all\b|[\"']?\.[\"']?(?:\s|$))"),
     "`git add -A/--all/.`：自动暂存全仓（含他人改动）"),
    ("H4_amend",
     re.compile(r"\bgit\s+commit\b[^\n;&|]*?--amend\b"),
     "`git commit --amend`：改写已发布历史，多会话并行下高危"),
]

# 语义排除：命中但实际安全的行（示例 / 负面示范 / 已在禁用清单里）
NEGATIVE_CONTEXT = (
    "禁用", "禁止", "不要", "不得", "严禁", "❌", "反例", "反面",
    "wrong", "bad", "never", "avoid", "should not", "don't",
)


def _git_files():
    """列出仓库内受版本控制的文件 + 未跟踪的新文件（git ls-files --others --exclude-standard）。

    必须包含未跟踪文件：新建脚本还没 git add 时就可能含违规写法，
    只扫受控文件会漏掉「即将提交的新文件」——这是最需要拦截的场景。
    """
    tracked, untracked = [], []
    try:
        out = subprocess.run(
            ["git", "-C", WORKSPACE, "ls-files"],
            capture_output=True, text=True, timeout=60,
        )
        if out.returncode == 0 and out.stdout.strip():
            tracked = [l for l in out.stdout.splitlines() if l.strip()]
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ git ls-files 失败: {e}")
    try:
        out2 = subprocess.run(
            ["git", "-C", WORKSPACE, "ls-files", "--others", "--exclude-standard"],
            capture_output=True, text=True, timeout=60,
        )
        if out2.returncode == 0 and out2.stdout.strip():
            untracked = [l for l in out2.stdout.splitlines() if l.strip()]
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ git ls-files --others 失败: {e}")
    return tracked + untracked


def _iter_scan_targets():
    """产出 (relpath, abspath, content) —— 只扫受控文件，避免扫巨型数据产物。"""
    for rel in _git_files():
        if any(part in SKIP_DIR_PARTS for part in rel.split("/")):
            continue
        ext = os.path.splitext(rel)[1]
        if ext not in SCAN_EXT:
            continue
        if not (rel.startswith(tuple(SCAN_DIRS + ["AGENTS.md", "SOUL.md", "USER.md"]))):
            continue
        abspath = os.path.join(WORKSPACE, rel)
        if not os.path.isfile(abspath):
            continue
        try:
            with open(abspath, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ 读取失败 {rel}: {e}")
            continue
        yield rel, abspath, content


def _is_doc_reference(rel: str) -> bool:
    """文档叙述 vs 真实执行：.md 里对写法的描述/引用不算违规行。"""
    return os.path.splitext(rel)[1] in {".md", ".markdown"}


def _is_comment_line(line: str) -> bool:
    """注释行内的引用不算真实执行（无论 .py 还是 .sh）。"""
    s = line.strip()
    if not s:
        return False
    if s.startswith("#"):
        return True
    # 行尾注释（前置代码 + # ...）：若 # 之后才有违规命令 → 注释
    # 保守处理：只有当 # 之前不存在可执行命令前缀时才算注释
    hash_pos = s.find("#")
    if hash_pos > 0:
        before = s[:hash_pos].strip()
        # before 里若已含 git 提交/add 命令 → 是真执行
        if re.search(r"\bgit\s+(commit|add)\b", before):
            return False
        return True
    return False


def _is_real_violation(rel: str, line: str, vid: str) -> bool:
    """行内语义排除：负面示例 / 禁用清单里提到的不算真实违规。"""
    low = line.lower()
    if any(tok.lower() in low for tok in NEGATIVE_CONTEXT):
        return False
    if _is_doc_reference(rel):
        return False
    if _is_comment_line(line):
        return False
    # 门禁自身（自指）排除
    if rel.endswith("commit_intent_guard.py"):
        return False
    return True


def scan():
    """扫描仓库，返回 {violation_id: [ {file, line_no, line, snippet} ]}"""
    findings = {}
    for rel, _abspath, content in _iter_scan_targets():
        for lineno, line in enumerate(content.splitlines(), 1):
            for vid, pat, _desc in VIOLATION_PATTERNS:
                if pat.search(line) and _is_real_violation(rel, line, vid):
                    findings.setdefault(vid, []).append({
                        "file": rel,
                        "line_no": lineno,
                        "line": line.strip()[:200],
                        "snippet": _desc,
                    })
    return findings


def load_baseline():
    if not os.path.exists(BASELINE):
        return {"violations": {}, "created_at": "", "note": "initial baseline"}
    try:
        with open(BASELINE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 基线读取失败，按空基线处理: {e}")
        return {"violations": {}, "created_at": "", "note": "unreadable"}


def save_baseline(baseline):
    """原子写 + .bak 备份（重写型数据脚本铁律）。"""
    os.makedirs(os.path.dirname(BASELINE), exist_ok=True)
    bak = BASELINE + ".bak"
    if os.path.exists(BASELINE):
        with open(BASELINE, "rb") as f:
            data = f.read()
        with open(bak, "wb") as f:
            f.write(data)
    tmp = BASELINE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(baseline, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, BASELINE)


def _key(item):
    return f"{item['file']}:{item['line_no']}:{item['line']}"


def check(findings=None):
    findings = findings if findings is not None else scan()
    baseline = load_baseline()
    base_v = baseline.get("violations", {})

    new_violations = []
    for vid, items in findings.items():
        base_keys = set(base_v.get(vid, []))
        for it in items:
            if _key(it) not in base_keys:
                new_violations.append((vid, it))

    # 基线里已消失的项 → 顺带清理（棘轮只增不减，但已修复项不该永久占基线）
    stale = []
    for vid, keys in base_v.items():
        cur_keys = {_key(i) for i in findings.get(vid, [])}
        for k in keys:
            if k not in cur_keys:
                stale.append((vid, k))

    return findings, new_violations, stale, baseline


def selftest():
    """对抗性自测：正例必须命中，反例必须不命中。"""
    cases = [
        # (should_flag, line, expect_vid_or_None)
        (True,  "git commit -- analysis/foo.py", "H1_path_commit"),
        (True,  "git commit -m 'msg' -- analysis/foo.py data/bar.json", "H1_path_commit"),
        (True,  "git commit -a", "H2_commit_all"),
        (True,  "git commit --all -m x", "H2_commit_all"),
        (True,  "git add -A", "H3_add_all"),
        (True,  "git add .", "H3_add_all"),
        (True,  "git add \".\"", "H3_add_all"),
        (True,  "git add \".\" analysis/foo.py", "H3_add_all"),
        (True,  "git commit --amend --no-edit", "H4_amend"),
        # 反例：负面示范 / 禁用清单 / 正常写法
        (False, "❌ 禁用 `git commit -- <paths>`：绕过暂存区", None),
        (False, "禁止使用 git commit -- <paths> 路径式提交", None),
        (False, "git commit -m 'docs: update readme'", None),
        (False, "git add -- analysis/foo.py", None),
        (False, "git status --porcelain", None),
        (False, "# 规约：提交时用 git add -- <paths> 再普通 git commit", None),
    ]
    passed = failed = 0
    for should_flag, line, expect_vid in cases:
        hit = None
        for vid, pat, _d in VIOLATION_PATTERNS:
            if pat.search(line) and _is_real_violation("scripts/example.sh", line, vid):
                hit = vid
                break
        ok = (hit is not None) == should_flag and (hit == expect_vid if should_flag else True)
        if ok:
            passed += 1
        else:
            failed += 1
            print(f"  ❌ FAIL: {line!r} → hit={hit} expect={expect_vid}")
    # 文档引用专项：.md 里的引用不应算违规
    doc_cases = [
        "第 3 次实证机制 = `git commit -- <paths>` **绕过暂存区**",
        "❌ 禁用 `git commit -- <paths>`",
        "正确做法：先 git add -- <paths> 再普通 git commit",
    ]
    for line in doc_cases:
        hit = None
        for vid, pat, _d in VIOLATION_PATTERNS:
            if pat.search(line) and _is_real_violation(".learnings/ERRORS.md", line, vid):
                hit = vid
                break
        if hit is None:
            passed += 1
        else:
            failed += 1
            print(f"  ❌ FAIL(doc): {line!r} → hit={hit}")
    # 注释行专项：.py/.sh 注释里的引用不应算违规
    comment_cases = [
        ("    # 关键：12-19 第 3 次实证直接暴露原防法本身有害 —— `git commit -- <paths>` 的 git 语义", False),
        ("# git commit -- <paths> 是禁用写法", False),
        ("git commit -m 'x' -- a.py  # 这行是真执行", True),
    ]
    for line, expect_flag in comment_cases:
        hit = None
        for vid, pat, _d in VIOLATION_PATTERNS:
            if pat.search(line) and _is_real_violation("analysis/example.py", line, vid):
                hit = vid
                break
        ok = (hit is not None) == expect_flag
        if ok:
            passed += 1
        else:
            failed += 1
            print(f"  ❌ FAIL(comment): {line!r} → hit={hit} expect_flag={expect_flag}")
    print(f"{'✅' if failed == 0 else '❌'} 提交集意图门禁自测: {passed}/{len(cases)+len(doc_cases)+len(comment_cases)} 通过")
    return 0 if failed == 0 else 1


def _selftest_rebaseline():
    """rebaseline() 自测：写入 → 读取 → 新增违规仍被识别（不写生产基线）。"""
    import shutil
    import tempfile
    tmpdir = tempfile.mkdtemp(prefix="cig_baseline_")
    orig_baseline = BASELINE
    try:
        globals()["BASELINE"] = os.path.join(tmpdir, "baseline.json")
        fake_findings = {
            "H1_path_commit": [{"file": "scripts/x.sh", "line_no": 7,
                                "line": "git commit -- a.py", "snippet": "x"}],
            "H3_add_all": [{"file": "scripts/y.sh", "line_no": 9,
                            "line": "git add -A", "snippet": "y"}],
        }
        saved_scan = globals()["scan"]
        globals()["scan"] = lambda: fake_findings
        try:
            rc = rebaseline()
        finally:
            globals()["scan"] = saved_scan
        ok = (rc == 0)
        bl = load_baseline()
        ok = ok and set(bl.get("violations", {})) == {"H1_path_commit", "H3_add_all"}
        ok = ok and len(bl["violations"]["H1_path_commit"]) == 1
        # 基线键 = file:line_no:line
        ok = ok and bl["violations"]["H1_path_commit"][0] == "scripts/x.sh:7:git commit -- a.py"
        # 固化后：同键违规不再算「新增」
        _f, new_v, _s, _b = check(findings=fake_findings)
        ok = ok and len(new_v) == 0
        # 新增违规（不同键）仍必须报红
        changed = {"H1_path_commit": fake_findings["H1_path_commit"] + [
            {"file": "scripts/z.sh", "line_no": 3,
             "line": "git commit -- b.py", "snippet": "z"}]}
        _f, new_v2, _s, _b = check(findings=changed)
        ok = ok and len(new_v2) == 1
        print(f"{'✅' if ok else '❌'} rebaseline 自测: {'通过' if ok else '失败'}")
        return 0 if ok else 1
    finally:
        globals()["BASELINE"] = orig_baseline
        shutil.rmtree(tmpdir, ignore_errors=True)


def main():
    if "--selftest" in sys.argv:
        rc = selftest()
        if rc != 0:
            return rc
        return _selftest_rebaseline()

    if "--baseline" in sys.argv:
        return rebaseline()

    findings, new_violations, stale, baseline = check()

    print("🚦 提交集意图门禁 (commit_intent_guard.py)")
    for vid, items in sorted(findings.items()):
        desc = next((d for v, _p, d in VIOLATION_PATTERNS if v == vid), "")
        print(f"  - {vid}: {len(items)} 处 | {desc}")

    if stale:
        print(f"\n🧹 基线中已修复的 {len(stale)} 项将从基线移除")
        # 只在无新增违规时更新基线，避免吞没新问题
        if not new_violations:
            for vid, k in stale:
                if k in baseline.get("violations", {}).get(vid, []):
                    baseline["violations"][vid].remove(k)
            for vid in list(baseline.get("violations", {})):
                if not baseline["violations"][vid]:
                    del baseline["violations"][vid]
            baseline["updated_at"] = _now()
            save_baseline(baseline)

    if not new_violations:
        print("✅ 无基线外新增违规（存量仅报告）")
        return 0

    print(f"\n🔴 发现 {len(new_violations)} 处基线外新增违规提交写法：")
    for vid, it in new_violations:
        print(f"  [{vid}] {it['file']}:{it['line_no']}")
        print(f"      {it['line']}")
        print(f"      → {it['snippet']}")
    print("\n正确做法：")
    print("  1) git restore --staged .  或  git reset        # 清空暂存区")
    print("  2) git add -- <我的路径>                       # 只 add 我的")
    print("  3) git diff --cached --stat                    # 核对暂存区 == 意图")
    print("  4) git commit                                  # 普通提交（不带路径参数）")
    print("  同文件多人并行改动：git apply --cached 只暂存自己的 hunk")
    return 1


def _now():
    from datetime import datetime
    return datetime.now().isoformat(timespec="seconds")


def rebaseline():
    """把当前全部违规固化为基线（存量债务不再阻断，新增仍会 fail）。

    对齐兄弟门禁惯例（sensitive_file_tripwire --baseline /
    backup_guard --update-baseline）：人工核对当前违规确属历史存量、
    确认无需立即整改时，用本入口固化，避免开发者在无正规路径时手改基线 JSON。

    注意：基线只记「键 = file:line_no:line」，代码一旦改动（行号/内容变化）
    旧键即失效 → 同一违规会被重新报红。这是刻意的（变更需重新人工核对）。
    """
    findings = scan()
    baseline = {
        "violations": {vid: [_key(it) for it in items]
                       for vid, items in findings.items() if items},
        "created_at": _now(),
        "updated_at": _now(),
        "note": "rebaseline via --baseline（人工核对存量后固化）",
    }
    total = sum(len(v) for v in baseline["violations"].values())
    save_baseline(baseline)
    print("🚦 提交集意图门禁 · 基线固化")
    for vid, keys in sorted(baseline["violations"].items()):
        print(f"  - {vid}: {len(keys)} 处")
    if total == 0:
        print("✅ 当前无存量违规，已写入空基线")
    else:
        print(f"✅ 已固化 {total} 处存量违规为基线（新增违规仍会 fail）")
    print(f"   基线文件: {BASELINE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
