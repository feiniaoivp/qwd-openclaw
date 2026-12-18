#!/usr/bin/env python3
"""cron 外层超时预算门禁（2026-12-18）。

问题族：外层 cron timeoutSeconds < 内层 pipeline 最坏路径预算 → scheduler SIGTERM
掐掉仍在正常推进的内层任务（表现为 "command stopped by signal SIGTERM"，
零产出、零取证）。这是本仓「同一脚本链内多层 subprocess 超时必须单调不减」
铁律在 cron 层的延伸：外层 ≥ 内层最坏路径之和。

判定维度（AST，不用文本正则定位）：
  H1  内层预算合计 > 外层 timeoutSeconds        → HIGH（会被掐）
  H2  外层未设 timeoutSeconds（走默认预算）     → HIGH（command 默认 10min /
                                                    agentTurn 默认 60min watchdog）
  H3  外层 timeoutSeconds < 内层单个最大 timeout → HIGH（外层 < 内层）
  W1  外层余量 < 10%                           → WARN（余量过薄）

内层预算来源：
  - analysis/weekly_full_pipeline.py 的 main() 内所有 run_script(..., timeout=N)
    （AST 提取，含 resume 分支条件调用）
  - analysis/weekly_full_pipeline.py 的 _resume_universe_refresh() 内
    run_script("universe_weekly_refresh.py", timeout=N)
  - analysis/universe_weekly_refresh.py 的 STEP_TIMEOUTS 合计（universe 自身内层）

外层预算来源：openclaw cron list --json 的 payload.timeoutSeconds。

退出码：0=过（可能有 WARN），1=HIGH 违规。
"""

import ast
import json
import os
import subprocess
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

PIPELINE = os.path.join(WORKSPACE, "analysis", "weekly_full_pipeline.py")
UNIVERSE = os.path.join(WORKSPACE, "analysis", "universe_weekly_refresh.py")

# cron job id → (展示名, 该 job 会跑的 pipeline 模式)
#   full   : 全量 weekly_full_pipeline.py（weekly-backtest-pipeline）
#   resume : --resume latest（weekly-pipeline-resume）
TARGET_JOBS = {
    "881e53b6-1eac-4dc6-a9cc-da4b9c19fbaa": "weekly-pipeline-resume",
    "a16aa771-1816-4112-a90e-0913c6481faf": "weekly-backtest-pipeline",
}

# scheduler 默认预算（见 docs/automation/cron-jobs/how-it-works.md:26）
DEFAULT_COMMAND_TIMEOUT_S = 600      # command job 默认 10 分钟
DEFAULT_AGENT_TURN_TIMEOUT_S = 3600  # isolated/detached agent-turn 默认 60 分钟 watchdog


def _run_script_timeouts(fn_name):
    """AST 提取指定函数内所有 run_script(..., timeout=N) 的 timeout 之和与最大值。

    只认 keyword timeout= 的常量实参；位置实参形式的 timeout（默认值 600）不计入
    （调用点未显式声明 → 用默认值，仍会真实占用外层预算，故保守计入 600）。
    """
    src = open(PIPELINE, encoding="utf-8").read()
    tree = ast.parse(src)
    fn = None
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == fn_name:
            fn = node
            break
    if fn is None:
        return None, None, 0
    total = 0
    mx = 0
    count = 0
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        name = getattr(f, "attr", None) or getattr(f, "id", None)
        if name != "run_script":
            continue
        count += 1
        to = None
        for kw in node.keywords:
            if kw.arg == "timeout" and isinstance(kw.value, ast.Constant) \
                    and isinstance(kw.value.value, (int, float)):
                to = int(kw.value.value)
        if to is None:
            to = 600  # run_script 默认 timeout=600
        total += to
        mx = max(mx, to)
    return total, mx, count


def _universe_inner_budget():
    """universe_weekly_refresh.py 自身内层预算（STEP_TIMEOUTS 合计）。"""
    src = open(UNIVERSE, encoding="utf-8").read()
    tree = ast.parse(src)
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for t in node.targets:
                if isinstance(t, ast.Name) and t.id == "STEP_TIMEOUTS":
                    if isinstance(node.value, ast.Dict):
                        vals = [v.value for v in node.value.values
                                if isinstance(v, ast.Constant) and isinstance(v.value, (int, float))]
                        return sum(vals), len(vals)
    return None, 0


def _cron_jobs():
    out = subprocess.run(["openclaw", "cron", "list", "--json"],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise RuntimeError(f"openclaw cron list 失败 rc={out.returncode}: {out.stderr[:200]}")
    return json.loads(out.stdout).get("jobs", [])


def _judge(kind, outer, worst, inner_max):
    """纯判定函数（便于 --selftest 直接构造对抗样例）。

    返回 (highs, warns, detail_lines)。
    """
    highs = []
    warns = []
    lines = []
    if outer is None:
        eff = DEFAULT_COMMAND_TIMEOUT_S if kind == "command" else DEFAULT_AGENT_TURN_TIMEOUT_S
        highs.append(f"H2 未设 timeoutSeconds（默认 {eff}s）")
        lines.append(f"    ❌ H2: 未设 timeoutSeconds → 用 scheduler 默认预算 {eff}s")
        return highs, warns, lines
    if outer < worst:
        highs.append(f"H1 外层 {outer}s < 内层最坏 {worst}s（缺口 {worst-outer}s）")
        lines.append(f"    ❌ H1: 外层 {outer}s < 内层最坏 {worst}s → 缺口 {worst-outer}s")
    else:
        pct = (outer - worst) / worst * 100 if worst else 0
        lines.append(f"    ✅ H1 通过：余量 {outer-worst}s ({pct:.1f}%)")
        if pct < 10:
            warns.append(f"W1 余量仅 {pct:.1f}%")
            lines.append(f"    ⚠️ W1: 余量不足 10%（{pct:.1f}%）")
    if outer < inner_max:
        highs.append(f"H3 外层 {outer}s < 内层最大单步 {inner_max}s")
        lines.append(f"    ❌ H3: 外层 {outer}s < 内层最大单步 {inner_max}s")
    else:
        lines.append("    ✅ H3 通过（外层 ≥ 内层最大单步）")
    return highs, warns, lines


def _selftest():
    """对抗自测：判定函数必须能抓到每类违规，且对合法样例不误报。"""
    cases = [
        # (kind, outer, worst, inner_max, 期望命中关键词列表)
        ("command", 3600, 15150, 2700, ["H1"]),        # 欠账：外层 < 内层最坏
        ("agentTurn", None, 12450, 1800, ["H2"]),       # 未设 timeout → 默认 60min
        ("command", 1000, 2000, 3000, ["H1", "H3"]),    # 外层 < 内层最大单步
        ("command", 16200, 15150, 2700, []),            # 合法（余量 6.9% → 只 WARN）
        ("agentTurn", 13200, 12450, 1800, []),          # 合法
        ("command", 0, 15150, 2700, ["H1"]),            # 0 = 关闭超时，不等于通过
    ]
    fails = 0
    for kind, outer, worst, inner_max, expect in cases:
        highs, warns, _ = _judge(kind, outer, worst, inner_max)
        joined = " ".join(highs)
        ok = all(k in joined for k in expect) and \
            (not expect) == (not highs)
        status = "PASS" if ok else "FAIL"
        if not ok:
            fails += 1
        print(f"  [{status}] kind={kind} outer={outer} worst={worst} "
              f"inner_max={inner_max} → highs={highs} warns={warns}")
    # 真实内层预算提取非零（防止 AST 提取静默返回 0 → 门禁恒绿）
    total, mx, n = _run_script_timeouts("main")
    if not total or not n:
        print(f"  [FAIL] AST 提取内层预算异常：total={total} n={n}")
        fails += 1
    else:
        print(f"  [PASS] AST 提取内层预算：{n} 个 run_script，合计 {total}s，最大 {mx}s")
    print(f"\n{'✅ selftest 通过' if fails == 0 else f'❌ selftest 失败 {fails} 项'}")
    return 0 if fails == 0 else 1


def main():
    args = sys.argv[1:]
    if "--selftest" in args:
        return _selftest()

    full_total, full_max, full_n = _run_script_timeouts("main")
    resume_total, resume_max, resume_n = _run_script_timeouts("main")
    uni_total, uni_n = _universe_inner_budget()

    if full_total is None:
        print(f"❌ 读不到 {PIPELINE} 的 main()")
        return 1

    # _resume_universe_refresh 内 universe 补救的 timeout
    src = open(PIPELINE, encoding="utf-8").read()
    tree = ast.parse(src)
    uni_recovery_timeout = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == "_resume_universe_refresh":
            for c in ast.walk(node):
                if isinstance(c, ast.Call):
                    f = c.func
                    nm = getattr(f, "attr", None) or getattr(f, "id", None)
                    if nm == "run_script":
                        for kw in c.keywords:
                            if kw.arg == "timeout" and isinstance(kw.value, ast.Constant):
                                uni_recovery_timeout = int(kw.value.value)

    # resume 最坏路径 = main() 内全部 run_script（resume 模式下跳过的是上次成功的慢步骤，
    # 最坏情况 = 全部失败需全重跑）+ universe 补救
    resume_worst = resume_total + uni_recovery_timeout
    full_worst = full_total

    print("=" * 72)
    print("🔍 cron 外层超时预算门禁")
    print("=" * 72)
    print(f"pipeline main() run_script 调用数 = {full_n}，内层预算合计 = {full_total}s "
          f"(最大单步 {full_max}s)")
    print(f"universe 补救外层 timeout = {uni_recovery_timeout}s"
          f"（universe 自身内层 STEP_TIMEOUTS 合计 = {uni_total}s）")
    print(f"→ 全量最坏路径   = {full_worst}s ({full_worst/60:.1f} min)")
    print(f"→ resume 最坏路径 = {resume_worst}s ({resume_worst/60:.1f} min)")
    print()

    try:
        jobs = {j["id"]: j for j in _cron_jobs()}
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ 读 cron 列表失败：{e}")
        return 1

    highs = []
    warns = []
    for jid, label in TARGET_JOBS.items():
        job = jobs.get(jid)
        if job is None:
            warns.append(f"{label}: job 不存在（可能已删）")
            continue
        payload = job.get("payload") or {}
        kind = payload.get("kind")
        outer = payload.get("timeoutSeconds")
        worst = resume_worst if "resume" in label else full_worst
        inner_max = resume_max if "resume" in label else full_max
        if "resume" in label:
            inner_max = max(inner_max, uni_recovery_timeout)
        print(f"--- {label} ({jid}) ---")
        print(f"    kind={kind} 外层 timeoutSeconds={outer} 内层最坏={worst}s "
              f"内层最大单步={inner_max}s")
        h, w, lines = _judge(kind, outer, worst, inner_max)
        for ln in lines:
            print(ln)
        for x in h:
            highs.append(f"{label}: {x}")
        for x in w:
            warns.append(f"{label}: {x}")
        print()

    if highs:
        print("=" * 72)
        print(f"❌ 发现 {len(highs)} 项 HIGH 违规：")
        for h in highs:
            print(f"   - {h}")
        print("=" * 72)
        return 1
    print("=" * 72)
    print("✅ cron 外层超时预算门禁通过")
    if warns:
        print(f"（{len(warns)} 项 WARN）")
        for w in warns:
            print(f"   - {w}")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
