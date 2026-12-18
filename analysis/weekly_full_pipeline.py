#!/usr/bin/env python3
"""
周回测全流水线运行器（含 030 自动微调）
===========================================
整合：单窗口回测 → 参数调优 → 跨周期验证 → 调参差异榜 → 赛后验证 → 030自动微调 → Telegram推送

运行方式：python3 analysis/weekly_full_pipeline.py
建议：将此脚本作为 command cron 运行，避免 agentTurn LLM 超时问题
"""

import os
import sys
import json
import glob
import subprocess
import time
from datetime import datetime
from typing import List, Dict, Any

# 网络兜底：进程级 socket 默认超时（防数据源挂起导致永久阻塞）
try:
    from analysis.net_guard import install_default_timeout as _install_net_timeout
    _install_net_timeout()
except ImportError:
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
    from analysis.net_guard import install_default_timeout as _install_net_timeout
    _install_net_timeout()

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
ANALYSIS_DIR = os.path.join(WORKSPACE, "analysis")
DATA_DIR = os.path.join(WORKSPACE, "data")
# 拦截冲突日志目录（步骤 0_audit / 简报第七节共用；与 auto_executor.py 写入方同源）
CONFLICTS_DIR_G = os.path.join(WORKSPACE, "data", "runtime", "plan_conflicts")

# 确保目录存在
os.makedirs(ANALYSIS_DIR, exist_ok=True)
os.makedirs(DATA_DIR, exist_ok=True)


def _emit_dual_output(text: str):
    """双版本输出：纯文本给 Telegram + Markdown 给 WebChat/存档。"""
    today = datetime.now().strftime("%Y-%m-%d")
    daily_dir = os.path.join(ANALYSIS_DIR, "daily")
    os.makedirs(daily_dir, exist_ok=True)
    # 1) 纯文本版（Telegram 用）
    tg_path = os.path.join(daily_dir, f"{today}_brief.txt")
    # 2) Markdown 版（WebChat/存档用）
    md_path = os.path.join(daily_dir, f"{today}_brief.md")
    try:
        with open(tg_path, "w", encoding="utf-8") as f:
            f.write(text)
        # Markdown 版：把 " · " 分隔的表格行转成合法 Markdown 表格
        md_rows = []
        for ln in text.splitlines():
            if " · " in ln:
                cells = [c.strip() for c in ln.split(" · ")]
                md_rows.append("| " + " | ".join(cells) + " |")
            else:
                md_rows.append(ln)
        md_body = "\n".join(md_rows)
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_body)
    except Exception as e:
        print(f"[weekly pipeline] 双版本输出失败: {e}")


def run_script(script: str, args: List[str] = None, timeout: int = 600) -> Dict[str, Any]:
    """运行脚本并返回结果

    2026-11-04 接入 gate_runner 开关：脚本在 config/system_manifest.json 登记且其
    category 被临时禁用（config/gate_overrides.json 带 TTL）时，跳过并显式留痕。
    未登记脚本不受影响（默认启用）；开关异常 fail-open（不禁用、照跑）。
    """
    # ── 门禁开关检查（fail-open：任何异常都不阻断流水线）──
    rel_script = script if script.startswith("scripts/") else f"scripts/{os.path.basename(script)}"
    try:
        from scripts.gate_runner import gate_enabled_for
        enabled, reason = gate_enabled_for(rel_script)
        if not enabled:
            print(f"\n⏸️ {script} 已临时禁用，跳过（{reason}）")
            return {"success": True, "stdout": f"[gate_runner] SKIPPED: {reason}",
                    "stderr": "", "elapsed": 0, "skipped_by_gate_runner": True}
    except Exception as _e:
        print(f"⚠️ gate_runner 开关检查失败（fail-open 照跑）: {_e}")

    cmd = [sys.executable, os.path.join(ANALYSIS_DIR, script)]
    if args:
        cmd.extend(args)
    
    print(f"\n{'='*60}")
    print(f"🚀 运行: {' '.join(cmd)}")
    print(f"{'='*60}")
    
    start = time.time()
    try:
        result = subprocess.run(
            cmd,
            cwd=WORKSPACE,
            capture_output=True,
            text=True,
            timeout=timeout
        )
        elapsed = time.time() - start
        
        if result.returncode == 0:
            print(f"✅ {script} 完成 ({elapsed:.1f}s)")
            return {"success": True, "stdout": result.stdout, "stderr": result.stderr, "elapsed": elapsed}
        else:
            print(f"❌ {script} 失败 ({elapsed:.1f}s): {result.stderr[:200]}")
            return {"success": False, "stdout": result.stdout, "stderr": result.stderr, "elapsed": elapsed}
    except subprocess.TimeoutExpired:
        print(f"⏱️ {script} 超时 ({timeout}s)")
        return {"success": False, "stdout": "", "stderr": f"Timeout after {timeout}s", "elapsed": timeout}
    except Exception as e:
        print(f"💥 {script} 异常: {e}")
        return {"success": False, "stdout": "", "stderr": str(e), "elapsed": 0}


RESUME_SKIP_KEYS = {"backtest", "param_tune", "validate", "dsr_audit",
                    "param_signal_diff", "param_evaluate_backup", "param_evaluate", "auto_adjust"}

# 🔴 2026-12-18 部署点③：universe 周更补救路径
# 缘起：universe_weekly_refresh.py 在检测到 baostock 并发抢占时，会写
#   summary["steps"]["aborted"] = "concurrent_baostock_conflict_at_basic|liq"
# 并在输出里明写"等 weekly-backtest-pipeline 跑完后由 weekly-pipeline-resume 补跑"
# ——但 **resume 流程里从来没有这条补跑路径**（设计意图与实现分叉）。
# 12-12 那次事故因此永远不会被自动补救，只留下 error 状态。
#
# 设计约束：
# 1) universe 周更产出物是独立文件 data/universe/weekly_refresh_log.json，
#    **不混入** weekly_pipeline_*.json 的 steps —— 否则会污染 resume 的
#    "慢步骤失败"语义（universe 是独立数据源刷新，不是回测慢步骤）。
# 2) 只认「近 2 天内 + 明确失败/aborted」的记录，不捡 ancient record。
# 3) 补跑是 **有条件的**：仅当记录显示失败或 aborted 时才拉起，且仅跑一次。
# 4) 补跑失败不阻断 pipeline（失败仅告警），符合本仓「门禁/补救失败仅告警」惯例。
_UNIVERSE_LOG = os.path.join(DATA_DIR, "universe", "weekly_refresh_log.json")


def _universe_refresh_needs_recovery(max_age_days: int = 2):
    """判断 universe 周更是否需要补救跑（返回 (needs, reason, record)）。

    判定条件（全部满足才补跑）：
      - 存在 data/universe/weekly_refresh_log.json
      - 记录日期在 max_age_days 天内（防止拾 ancient record 全量重拉）
      - steps 里有明确的失败/aborted 标记：
          * "aborted" 键存在（并发抢占 baostock 会话导致提前结束）
          * 任一 step 的 rc!=0（形如 "rc=124"/"rc=1"）
    """
    if not os.path.exists(_UNIVERSE_LOG):
        return False, "无 universe 周更记录", None
    try:
        with open(_UNIVERSE_LOG, encoding="utf-8") as f:
            rec = json.load(f)
    except Exception as e:  # noqa: BLE001
        return False, f"universe 记录解析失败（不补跑）: {e}", None
    if not isinstance(rec, dict):
        return False, "universe 记录格式异常", None
    # 日期判定：记录形如 "2026-12-18 07:50"
    raw_date = str(rec.get("date", ""))
    try:
        rec_date = datetime.strptime(raw_date.split()[0], "%Y-%m-%d")
    except Exception:  # noqa: BLE001
        return False, f"universe 记录日期无法解析: {raw_date!r}", None
    age_days = (datetime.now() - rec_date).days
    if age_days > max_age_days:
        return False, f"universe 记录 {rec_date:%Y-%m-%d} 已超 {max_age_days} 天，不补跑", rec
    steps = rec.get("steps", {}) or {}
    if not isinstance(steps, dict):
        return False, "universe steps 格式异常", rec
    aborted = steps.get("aborted")
    if aborted:
        return True, f"universe 周更被中止: {aborted}", rec
    bad = []
    for k, v in steps.items():
        s = str(v)
        if s.startswith("rc=") and s[3:] != "0":
            bad.append(f"{k}={s}")
        elif s.startswith("error"):
            bad.append(f"{k}={s}")
    if bad:
        return True, f"universe 周更存在失败步骤: {', '.join(bad)}", rec
    return False, f"universe 周更全部成功（{raw_date}），无需补跑", rec


def _resume_universe_refresh():
    """在 resume 模式下补跑 universe 周更（2026-12-18 部署点③）。

    仅在 _universe_refresh_needs_recovery() 判定需要时才跑；失败仅告警不阻断。
    超时预算：universe 周更自身 STEP_TIMEOUTS 合计 2400s，加 10% 余量 → 2700s
    （与 cron universe-weekly-refresh 的 timeoutSeconds 2700 一致）。
    """
    needs, reason, _rec = _universe_refresh_needs_recovery()
    if not needs:
        print(f"ℹ️  universe 周更无需补跑：{reason}")
        return {"success": True, "skipped": True, "reason": reason}
    print(f"\n{'='*60}")
    print(f"🔁 universe 周更补救模式（{reason}）")
    print(f"{'='*60}")
    r = run_script("universe_weekly_refresh.py", timeout=2700)
    if r.get("success"):
        print("✅ universe 周更补跑完成")
    else:
        # 补救失败不阻断 pipeline（失败仅告警），但必须留可见痕迹。
        print(f"⚠️ universe 周更补跑失败（不阻断流水线）：{(r.get('stderr') or '')[:300]}")
    return r



def _load_resume_record():
    """--resume [latest|path]（2026-10-11 #7）：读上次周流水线记录，只补跑失败的慢步骤。
    仅认 2 天内的记录（防止捡到 ancient record 全量重跑）；无待补跑项返回 'clean'
    （主流程优雅退出，不重推简报）。门禁与简报永远重跑，不在 RESUME_SKIP_KEYS 内。"""
    if "--resume" not in sys.argv:
        return None
    idx = sys.argv.index("--resume")
    target = (sys.argv[idx + 1] if idx + 1 < len(sys.argv) and not sys.argv[idx + 1].startswith("-")
              else "latest")
    if target == "latest":
        import glob as _g
        files = sorted(_g.glob(os.path.join(DATA_DIR, "weekly_pipeline_*.json")))
        path = files[-1] if files else None
    else:
        path = target if os.path.isabs(target) else os.path.join(DATA_DIR, target)
    if not path or not os.path.exists(path):
        print(f"⚠️ --resume: 找不到运行记录 {path}，退出（补跑仅在有记录时工作）")
        return "clean"
    try:
        with open(path, encoding="utf-8") as f:
            rec = json.load(f)
    except Exception as e:  # noqa: BLE001
        print(f"⚠️ --resume: 记录解析失败 {e}，退出")
        return "clean"
    rec_date = rec.get("date", "")
    try:
        age_days = (datetime.now() - datetime.strptime(rec_date, "%Y-%m-%d")).days
    except Exception:  # noqa: BLE001
        age_days = 99
    if age_days > 2:
        print(f"⚠️ --resume: 最新记录 {rec_date} 已超 2 天，退出（避免拾旧记录全量重跑）")
        return "clean"
    failed = [k for k, v in rec.get("steps", {}).items()
              if not v.get("success") and k in RESUME_SKIP_KEYS]
    if not failed:
        print("✅ --resume: 上次运行慢步骤全部成功，无需补跑，退出")
        return "clean"
    print(f"🔁 --resume 补跑模式（{os.path.basename(path)}），重跑: {failed}；门禁+简报照常")
    rec["_resumed_failed"] = failed
    return rec


def _resume_skip(key, resume_record):
    """补跑模式下该慢步骤上次成功 → 返回跳过伪结果；否则 None 照常执行。"""
    if not resume_record or resume_record == "clean":
        return None
    if key in resume_record.get("_resumed_failed", []):
        return None  # 失败步骤要重跑
    if resume_record.get("steps", {}).get(key, {}).get("success"):
        return {"success": True, "stdout": "", "stderr": "skipped(resume: 上次成功)",
                "elapsed": 0, "skipped": True}
    return None  # 上次也没跑成 → 重跑


def main():
    # 2026-10-11(#7): 补跑模式——沿用原运行日产物路径（validation/backtest/简报都按原日期找）
    resume_record = _load_resume_record()
    results = {}
    if resume_record == "clean":
        # 🔴 2026-12-18 部署点③：universe 周更补救**独立于** pipeline 慢步骤。
        # 原逻辑在此直接 return 0 —— 但 universe 周更（12-12 那次被 SIGTERM
        # 中止的任务）根本不写 weekly_pipeline_*.json，所以「慢步骤全成功」
        # 与「universe 被中止」可以同时成立 → 补救路径永远不会被触达。
        # 现在：先看 universe 是否需要补跑，需要则补跑，随后仍优雅退出。
        uni_r = _resume_universe_refresh()
        if uni_r.get("success") and not uni_r.get("skipped"):
            print("🔁 universe 周更已补跑完成，无待补跑项，退出")
        else:
            print(f"🔚 无待补跑项，退出（周末补跑 job 仅在有失败慢步骤时工作）")
        return 0
    today = datetime.now().strftime("%Y-%m-%d")
    run_date = today
    # 2026-10-11(#7) 注：补跑模式不改造日期——重跑步骤按自然运行日写最新产物，
    # 被跳过步骤沿用上次的旧日期产物；下游消费靠 latest 回退（见 3b/简报）。
    if resume_record is not None:
        print(f"🔁 补跑模式：重跑失败慢步骤并写新日期产物，成功步骤跳过")
        # 🔴 2026-12-18 部署点③：universe 周更补救（独立数据源，不进 steps）
        uni_r = _resume_universe_refresh()
        results["universe_refresh"] = uni_r
    print(f"\n📅 周回测全流水线启动 (run={run_date})")

    # 步骤 0: sys.path 样板门禁（2026-09-19 新增）
    # 先用最快最便宜的方式抓“脚本模式会崩”的文件，避免白跑后面的长任务。
    # 背景：同类坑已踩 2 次（08-23、09-19），故固化为机器门禁。
    print("\n🚦 步骤 0/8: sys.path 样板门禁 (script_path_guard.py)")
    r = run_script("../scripts/script_path_guard.py", timeout=120)
    results["path_guard"] = r
    if not r["success"]:
        print("⚠️ sys.path 样板门禁未通过（详见上方违规清单），本次运行可能受影响...")

    # 步骤 0b: 技能供应链静态扫描（2026-09-19 新增，纯静态秒级）
    # 旧 bash 版逐文件调用 grep/file（≈3800 次进程启动）会卡死，已于 09-19 重写为
    # 单进程 Python 版并加 --offline；否则无法接入自动化。
    print("\n🛡️ 步骤 0b/8: 技能供应链静态扫描 (skill_supply_scan.py --offline)")
    r = run_script("../scripts/skill_supply_scan.py", ["--offline", "--quiet"], timeout=120)
    results["skill_scan"] = r
    if not r["success"]:
        print("⚠️ 供应链扫描发现致命高危，请人工核查（不阻断流水线）...")

    # 步骤 0c: 关注池口径一致性门禁（2026-09-27 新增）
    # 背景：曾出现「代码已是35只、文档还写27只」的静默不一致，人工按旧清单误判。
    # 仅在写回映射前校验，失败仅告警不阻断（防误伤主流程）。
    # 步骤 0b: 命令型 Cron 真实性审计 (cron_truth_guard.py)
    # 缘起：2026-09-29/10-06/10-22 发现 lastStatus=ok 的 Fake OK 假成功
    # 逻辑：调度 OK 必须对应产物 (mtime/非空) 存在，否则报红 (不阻断流水线)
    # 先跑门禁自身对抗自测（2026-10-23 补）：自测不过则本次审计结果不可信
    print("\n🚦 步骤 0b/9: Cron 真实性审计 (cron_truth_guard.py)")
    r = run_script("../scripts/cron_truth_guard.py", ["--selftest"], timeout=60)
    results["cron_truth_selftest"] = r
    if not r["success"]:
        print("⚠️ cron_truth_guard 自测失败，本次审计结果不可信，需人工核查（不阻断流水线）...")
    r = run_script("../scripts/cron_truth_guard.py", timeout=120)
    results["cron_truth"] = r
    if not r["success"]:
        print("⚠️ 发现 Cron 任务静默失效 (Fake OK)，调度 OK 但无真实产物更新 (不阻断流水线)...")

    # 步骤 0c: 关注池口径一致性门禁（2026-09-27 新增）
    # 背景：曾出现「代码已是35只、文档还写27只」的静默不一致，人工按旧清单误判。
    # 仅在写回映射前校验，失败仅告警不阻断（防误伤主流程）。
    print("\n🚦 步骤 0c/9: 关注池口径一致性门禁 (strategy_map_guard.py)")
    r = run_script("../scripts/strategy_map_guard.py", ["--quiet"], timeout=120)
    results["map_guard"] = r
    if not r["success"]:
        print("⚠️ 关注池口径不一致（见上方），请人工核对文档/映射（不阻断流水线）...")

    # 步骤 0d: 市场数据引用验证门禁（2026-09-28 新增）
    # 背景：曾出现「编造 9/27 成交额 1.45 万亿、北向 8129 亿」的先写后验事故。
    # 强制验证：引用日期为交易日、来源在授权清单、字段匹配。
    # 注：周六 06:00 运行时当天 dual 日报尚未生成，固定 today 路径会因"文件不存在"误报
    # （10-03、10-10 两轮均如此）。门禁意图是验证"最新日报"，故取 daily/ 下最新的
    # *_dual.md；仅当 daily/ 无任何 dual 文件时才回退 today 路径（此时报错合理）。
    _dual_files = sorted(glob.glob(os.path.join(ANALYSIS_DIR, "daily", "*_dual.md")), reverse=True)
    _dual_report = _dual_files[0] if _dual_files else os.path.join(ANALYSIS_DIR, "daily", f"{today}_dual.md")
    print("\n🚦 步骤 0d/9: 市场数据引用验证门禁 (verify_market_data.py)")
    r = run_script("../scripts/verify_market_data.py", ["--report", _dual_report], timeout=60)
    results["market_data_verify"] = r
    if not r["success"]:
        print("⚠️ 最新日报存在未验证的市场数据引用（见上方），请人工核对（不阻断流水线）...")

    # 步骤 0e: 数据新鲜度门禁（2026-09-28 新增）
    # 背景：日报「现价」实为上一交易日收盘（上游 baostock/新浪日K 滞后），
    # 报告未标注数据日期 → 消费方静默使用滞后数据（前视偏差）。
    print("\n🚦 步骤 0e/9: 数据新鲜度门禁 (data_freshness_guard.py)")
    r = run_script("../scripts/data_freshness_guard.py", ["--quiet"], timeout=60)
    results["data_freshness"] = r
    if not r["success"]:
        print("⚠️ 日报数据新鲜度未通过（见上方），请人工核查数据日期标注（不阻断流水线）...")

    # 步骤 0e2: 台账新数据量门禁（2026-12-06 周度自省新增；缘起 12-04 NAV 状态回滚 +
    # market_health 47 天断供 + 数据湖假成功——全部在 cron 全绿之下发生）
    # 与 0e 互补：0e 查「日期新鲜」，本步查「新数据量/追加单调性」，抓静默停摆与回滚。
    print("\n🚦 步骤 0e2/9: 台账新数据量门禁 (ledger_volume_guard.py)")
    r = run_script("../scripts/ledger_volume_guard.py", ["--quiet"], timeout=60)
    results["ledger_volume"] = r
    if not r["success"]:
        print("⚠️ 台账新数据量未通过（见上方），可能静默停摆/回滚，请人工核查（不阻断流水线）...")

    # 步骤 0e3: stock_data 路径硬编码门禁（2026-12-18 新增）
    # 背景：本仓历史上同时存在两个都叫 "stock_data" 的目录（工作区全市场湖 +
    # 家目录基准池），名字撞车 → alpha_beta_attr 读的真实数据源长期不在
    # 新鲜度守卫覆盖范围内（假绿）。本步防硬编码回潮，H1 家目录绝对路径 = exit 1。
    print("\n🚦 步骤 0e3/9: stock_data 路径硬编码门禁 (stock_data_path_guard.py)")
    r = run_script("../scripts/stock_data_path_guard.py", timeout=60)
    results["stock_data_path"] = r
    if not r["success"]:
        print("⚠️ 检测到 stock_data 路径硬编码回潮（见上方），请改走 analysis/data_paths.py（不阻断流水线）...")

    # 步骤 0e4: 脚本 --help 早返回门禁（2026-12-18 新增）
    # 背景：refresh_stock_data.py 原先无 argparse → `--help` 被忽略 → 真跑生产刷新
    # 并真实改写了基准池 CSV（16 只更新到 12-18、37 只到 12-17、900925 到 07-17）。
    # 族群排查发现 5 个消费方脚本同病（fill_missing_stock_csv / chip_distribution_study /
    # run_analysis / analyze_all_stocks / market_breadth_scan）。本门禁防止回潮。
    print("\n🚦 步骤 0e4/9: 脚本 --help 早返回门禁 (help_smoke_guard.py)")
    r = run_script("../scripts/help_smoke_guard.py", timeout=300)
    results["help_smoke"] = r
    if not r["success"]:
        print("⚠️ 检测到脚本忽略 --help 并真跑生产任务（见上方），请在副作用前加 --help 早返回（不阻断流水线）...")

    # 步骤 0e5: universe 周更补救路径契约门禁（2026-12-18 新增）
    # 背景：universe_weekly_refresh.py 在 baostock 并发抢占时明写「等 weekly-pipeline-resume
    # 补跑」，但 resume 流程里从无此路径（设计意图与实现分叉）→ 12-12 事故永不自动补救。
    # 本门禁锁住补救判定逻辑（不真跑周更，仅测判定分支）。
    print("\n🚦 步骤 0e5/9: universe 周更补救契约门禁 (universe_resume_guard.py)")
    r = run_script("../scripts/universe_resume_guard.py", timeout=120)
    results["universe_resume"] = r
    if not r["success"]:
        print("⚠️ universe 周更补救判定逻辑回归（见上方），补救路径可能失效（不阻断流水线）...")

    # 步骤 0e6: cron 外层超时预算门禁（2026-12-18 新增）
    # 背景：weekly-backtest-pipeline（agentTurn，60min watchdog）与 weekly-pipeline-resume
    # （command，timeout=3600s）的外层预算都远小于内层 pipeline 最坏路径
    # （12450s / 15150s）→ scheduler SIGTERM 掐掉仍在正常推进的内层任务，
    # 表现为 "command stopped by signal SIGTERM"、零产出零取证。
    # 本门禁按 AST 提取内层预算，与 cron 外层 timeoutSeconds 对比（失败仅告警不阻断）。
    print("\n🚦 步骤 0e6/9: cron 外层超时预算门禁 (cron_timeout_budget_guard.py)")
    r = run_script("../scripts/cron_timeout_budget_guard.py", timeout=120)
    results["cron_timeout_budget"] = r
    if not r["success"]:
        print("⚠️ cron 外层超时预算 < 内层最坏路径（见上方），scheduler 会 SIGTERM 掐断内层任务"
              "（不阻断流水线）...")

    # 步骤 0e7: 台账重复落盘门禁（2026-12-19 新增）
    # 背景：EA 侧 13 张 OPEN 工单里 6 张属误开票 —— 根因是台账幂等 key 含 timestamp，
    # 同日同一批信号被多轮 cron 各自追加一遍（实测 247 条目仅 165 唯一组合，最高重复 5 次）
    # → RC 被放大 3~5 倍 → 本应 RC<3 的签名被误判为 RC≥3 而自动开票。
    # 修复：写入侧幂等 key 改语义键（不含 timestamp）+ 聚合侧 RC 去重
    #       （analysis/error_attribution.py::case_semantic_key 为 SSOT）。
    # 本门禁盯「基线外新增重复」，防修复被回退（与 0e2 台账量门禁职责不重叠：
    # 0e2 查有没有长新数据，本门禁查有没有重复落盘）。
    print("\n🚦 步骤 0e7/9: 台账重复落盘门禁 (ledger_dedup_guard.py)")
    r = run_script("../scripts/ledger_dedup_guard.py", timeout=60)
    results["ledger_dedup"] = r
    if not r["success"]:
        print("⚠️ 台账出现基线外重复落盘 → RC 计数可能被污染（不阻断流水线）...")

    # 步骤 0e8: 提交集意图门禁（2026-12-19 新增）
    # 背景：git.targeted-commit-swept-prestaged 同主题「提交集超出意图」已第 3 次实证
    # （11-05 索引连坐 13 文件 / 12-18 00:30 误卷 28 文件 / 12-19 00:39 误卷同文件他人 hunk）。
    # 关键：12-19 第 3 次实证直接暴露原防法本身有害 —— `git commit -- <paths>` 的 git 语义
    # 是「提交工作区中这些路径的当前内容，**绕过暂存区**」，会把他人未暂存 hunk 一并卷入。
    # 本门禁静态扫描仓库脚本里的危险提交写法（路径式提交 / commit -a / add -A / --amend），
    # 棘轮：存量仅报告、新增才 fail。防「下一个人把这条规约再写错一次」。
    print("\n🚦 步骤 0e8/9: 提交集意图门禁 (commit_intent_guard.py)")
    r = run_script("../scripts/commit_intent_guard.py", timeout=120)
    results["commit_intent"] = r
    if not r["success"]:
        print("⚠️ 仓库内出现基线外新增的危险提交写法（路径式提交/commit -a/add -A/--amend）"
              "→ 提交集可能超出意图（不阻断流水线）...")

    # 步骤 0f: 静默异常吞噬门禁（2026-09-28 新增，AST 静态秒级，棘轮模式）
    # 背景：cron_health_check.py 的 `except Exception` 只走 log.debug，
    # 把 gateway HTTP API 404 静默吞掉 10 天，监控全盲还报"正常"。
    # 棘轮：存量静默仅报告（历史债务不阻断），新增静默才 fail。
    print("\n🚦 步骤 0f/9: 静默异常吞噬门禁 (silent_except_guard.py)")
    r = run_script("../scripts/silent_except_guard.py", timeout=120)
    results["silent_except"] = r
    if not r["success"]:
        print("⚠️ 新增静默异常吞噬（见上方），请人工修复（不阻断流水线）...")

    # 步骤 0f2: 重写型脚本备份保护棘轮门禁（2026-10-31 用户批准接入；缘起 10-21 防线体检
    # 「.bak 铁律全仓落实数 0」+ 10-25 backup_guard 首扫 300+ 存量；棘轮基线冻结存量，
    # 新增即拦；基线 data/backup_guard_baseline.json 随门禁入 git）
    print("\n🚦 步骤 0f2/9: 备份保护棘轮门禁 (backup_guard.py)")
    r = run_script("../scripts/backup_guard.py", timeout=60)
    results["backup_guard"] = r
    if not r["success"]:
        print("⚠️ 基线外新增「重写型写点无备份保护」（见上方），写前 .bak 教训复发（不阻断流水线）...")

    # 步骤 0f3: baostock 并发压测（2026-11-05 新增）
    # 背景：T2-3 并行流水线引入 ThreadPoolExecutor(6 workers) 并发预取 baostock，
    # 未压测并发限制/掉线风险。周流水线跑一次，作为前置预警（不阻断）。
    print("\n🚦 步骤 0f3/9: baostock 并发压测 (data_source_sentry.py --concurrent-test)")
    r = run_script("../scripts/data_source_sentry.py", ["--concurrent-test"], timeout=120)
    results["baostock_concurrent"] = r
    if not r["success"]:
        print("⚠️ baostock 并发压测失败（见上方），并行流水线可能触发限流/掉线，需人工排查（不阻断流水线）...")

    # 步骤 0g: promote 预算淘汰门禁（2026-10-05 新增）
    # 背景：memory-core 插件 compactMemoryForBudget() 默认 1e4 字符预算，
    # 超预算时按日期静默丢弃最老 promote 区块且 journal 无 dropped 字段。
    # 口径：promote=易失缓冲，长期保留靠人工写入人写区；本门禁监测通道异常中断。
    print("\n🚦 步骤 0g/9: promote 淘汰门禁 (promotion_guard.py)")
    r = run_script("../scripts/promotion_guard.py", timeout=120)
    results["promotion_guard"] = r
    if not r["success"]:
        print("⚠️ promote 通道异常（见上方），需人工将关键教训写入 MEMORY.md 人写区（不阻断流水线）...")

    # 步骤 0h: cron 空转假成功门禁（2026-10-06 新增，直读 sqlite，0.13s）
    # 背景：3950d3cc 长期 status=ok 但毫秒返回、脚本从未执行（main+systemEvent 注入即 ok）。
    # cron_health_check 只看成功率，毫秒级 ok 永远"健康"——结构性盲区。棘轮基线：
    # 存量 9 个已入 data/cron_noop_baseline.json 仅报告，基线外新增才 exit 1。
    print("\n🚦 步骤 0h/9: cron 空转假成功门禁 (cron_noop_guard.py)")
    r = run_script("../scripts/cron_noop_guard.py", timeout=60)
    results["cron_noop_guard"] = r
    if not r["success"]:
        print("⚠️ 发现基线外新增空转假成功 cron 任务（见上方），需人工改 command+isolated 或清理（不阻断流水线）...")

    # 步骤 0i: 调试残留门禁（2026-10-11 新增，AST 静态秒级）
    # 背景：python-debugpy 技能落实。breakpoint()/pdb.set_trace 提交后会让 cron
    # 无人值守进程挂死等 stdin；debugpy.listen 会在本机开调试端口。
    # AST 扫描不误报注释/docstring；HIGH=阻断式调试入口 → exit 1。
    print("\n🚦 步骤 0i/9: 调试残留门禁 (debug_residue_guard.py)")
    r = run_script("../scripts/debug_residue_guard.py", ["--quiet"], timeout=60)
    results["debug_residue"] = r
    if not r["success"]:
        print("⚠️ 发现阻断式调试残留（见上方），交互调试完成后必须移除（不阻断流水线）...")

    # 步骤 0w: 记忆耐久性门禁（2026-10-21 新增，缘起日记 0 字节事故·假 ok 第 4 变体
    # 「验证表达式自毁被验对象」：open(p,'w') 出现在 and/三元/print 实参中，求值即截断）
    print("\n🚦 步骤 0w/9: 记忆耐久性门禁 (memory_note_durability_guard.py)")
    r = run_script("../scripts/memory_note_durability_guard.py", ["--quiet"], timeout=60)
    results["memory_durability"] = r
    if not r["success"]:
        print("⚠️ 发现写模式 open 处于表达式上下文（求值即写入/截断），见上方（不阻断流水线）...")

    # 步骤 0j: agent 降级链门禁（2026-10-14 新增，缘起 last_success.json 僵尸缓存连日静默
    # 输出 24 天前旧闻事故：盘前 agent 段降级必须优先最新 run 档案 + 必须带缓存日期标注）
    print("\n🚦 步骤 0j/9: agent 降级链门禁 (agent_fallback_guard.py)")
    r = run_script("../scripts/agent_fallback_guard.py", timeout=60)
    results["agent_fallback"] = r
    if not r["success"]:
        print("⚠️ agent 降级链防护被破坏（见上方），盘前报告可能再次静默复用僵尸缓存（不阻断流水线）...")

    # 步骤 0x: 测试隔离门禁（2026-10-21 新增，缘起 10-20 e9fb539 功能验证冒烟直调
    # execute_trade 未重定向 STATE/TRADES/EQUITY 三个 FILE → 两笔假成交写进生产底账）
    print("\n🚦 步骤 0x/9: 测试隔离门禁 (test_isolation_guard.py)")
    r = run_script("../scripts/test_isolation_guard.py", timeout=90)
    results["test_isolation"] = r
    if not r["success"]:
        print("⚠️ 有测试/研究脚本直调副作用函数未隔离生产文件（见上方），账本可能再次被污染（不阻断流水线）...")

    # 步骤 0y: 状态文件耐久性门禁（2026-10-21 立项、2026-10-22 第五轮升级后接入；
    # 缘起 portfolio_equity.csv 冻结 22 交易日——重写型脚本必须有先读后写 + .bak + 防倒退。
    # 第五轮加路径指纹判别后消除 2 例假阳性，具备流水线资格）
    print("\n🚦 步骤 0y/9: 状态文件耐久性门禁 (state_durability_guard.py)")
    r = run_script("../scripts/state_durability_guard.py", timeout=120)
    results["state_durability"] = r
    if not r["success"]:
        print("⚠️ 发现清空式重写高危（同目标先写后读），历史数据可能在异常路径下静默归零（不阻断流水线）...")

    # 步骤 0z: 交易日判定 SSOT 门禁（2026-10-22 第五轮新增；缘起 10-01 一天 3 文件踩
    # date vs str 坑，根因三份实现互不复用；本轮同步收敛 chip_freshness 直调 sina 日历）
    print("\n🚦 步骤 0z/9: 交易日 SSOT 门禁 (trading_day_ssot_guard.py)")
    r = run_script("../scripts/trading_day_ssot_guard.py", timeout=60)
    results["trading_day_ssot"] = r
    if not r["success"]:
        print("⚠️ 发现交易日判定/日历获取绕过 SSOT（见上方），节假日误判可能复发（不阻断流水线）...")

    # 步骤 0_audit: 拦截效能审计 (intercept_performance.py)
    # 2026-12-05 新增：量化人工干预（禁买/禁卖）的避坑率
    # 注意：run_script 以 ANALYSIS_DIR 为基准拼路径（cwd=WORKSPACE），
    # 脚本位于 analysis/audit/，正确相对路径为 audit/…（勿加 ../，2026-12-05 审计修正）
    print("\n🛡️ 步骤 0_audit/9: 拦截效能审计 (intercept_performance.py)")
    r = run_script("audit/intercept_performance.py", timeout=120)
    results["intercept_audit"] = r
    if not r["success"]:
        print("⚠️ 拦截效能审计运行失败（不阻断流水线）...")


    # 步骤 0n: 簇 flag 触发检查（2026-10-30 新增；缘起 4e2b522 update_flags.C04 无消费方——
    # 簇限仓对失效簇仍全量合并；flagged 成员实际建仓时需人工拍板折算/停用，风控变更须 /approve）
    print("\n🚦 步骤 0n/9: 簇 flag 触发检查 (cluster_flag_watch.py)")
    r = run_script("../scripts/cluster_flag_watch.py", timeout=60)
    results["cluster_flag_watch"] = r
    if not r["success"]:
        print("⚠️ flagged 簇成员已有实际持仓（见上方），需拍板簇联动折算/停用（不阻断流水线）...")

    # 步骤 0k: 逻辑审计门禁（2026-11-08 新增；RC≥3 同签名失败自动生成结构性修复工单）
    print("\n🚦 步骤 0k/9: 逻辑审计门禁 (logic_audit_guard.py)")
    r = run_script("../scripts/logic_audit_guard.py", timeout=120)
    results["logic_audit"] = r
    if not r["success"]:
        print("⚠️ 发现待办结构性修复工单（见上方），需按周一审计闭环（不阻断流水线）...")

    # 步骤 0l: 外部数据 astype(float) 裸转棘轮门禁（2026-10-22 第六轮新增；缘起 10-08
    # 外部源空串 '' 非裸转 ValueError 崩批；68 处存量冻结，新增拦截，修复自动降基线）
    print("\n🚦 步骤 0l/9: astype 裸转棘轮门禁 (astype_ratchet_guard.py)")
    r = run_script("../scripts/astype_ratchet_guard.py", timeout=120)
    results["astype_ratchet"] = r
    if not r["success"]:
        print("⚠️ 新增 astype(float) 裸转（见上方），外部数据空串可能崩掉整批扫描（不阻断流水线）...")

    # 步骤 0a: 网络调用缺 timeout 门禁（2026-10-22 第六轮新增；缘起 err.dist-io-no-timeout；
    # 零存量直接 HIGH 型，防回潮）
    print("\n🚦 步骤 0a/9: 网络超时门禁 (net_timeout_guard.py)")
    r = run_script("../scripts/net_timeout_guard.py", timeout=120)
    results["net_timeout"] = r
    if not r["success"]:
        print("⚠️ 网络调用缺 timeout（见上方），存在永久挂死风险（不阻断流水线）...")

    # 步骤 0aa/0ab/0ac: 情报库三审计（2026-10-23 接线；10-22 会话产出但一直未接线，
    # 实测三脚本秒级、exit 0；warn-only，产物 data/news/backfill_priority.json）
    print("\n🚦 步骤 0aa/9: 情报库空心化审计 (intel_gap_audit.py)")
    r = run_script("../scripts/intel_gap_audit.py", timeout=120)
    results["intel_gap_audit"] = r
    if not r["success"]:
        print("⚠️ 情报库缺失正文比例异常（见上方），建议安排回填（不阻断流水线）...")

    print("\n🚦 步骤 0ab/9: 情报优先级扫描 (intel_priority_scan.py)")
    r = run_script("../scripts/intel_priority_scan.py", timeout=120)
    results["intel_priority_scan"] = r
    if not r["success"]:
        print("⚠️ 优先级回填清单刷新失败（不阻断流水线）...")

    print("\n🚦 步骤 0ac/9: 知识库正文抽样审计 (kb_content_audit.py)")
    r = run_script("../scripts/kb_content_audit.py", timeout=120)
    results["kb_content_audit"] = r
    if not r["success"]:
        print("⚠️ 知识库正文抽样异常（见上方），关注 [EMPTY] 条目比例（不阻断流水线）...")

    # 步骤 0ae: KB 裸 stub 重复堆积监测（2026-11-01 专项处置后接入，warn-only dry-run）
    # 背景：收口入库曾反复堆同题裸 stub（存量 182 组已治理）；源头已加 kb_append_guard.py，
    # 此步为兑底监测：backlog >0 即报，由 agent 会话跑 kb_variant_merge.py --apply 治理
    # （合并工具已内建裁决门禁：非同串变体/含信息 Raw 行默认拒绝，safe-by-default）。
    print("\n🚦 步骤 0ae/9: KB 裸stub重复堆积监测 (kb_variant_merge.py dry-run)")
    r = run_script("../scripts/kb_variant_merge.py", timeout=120)
    results["kb_stub_merge"] = r
    if not r["success"]:
        print("⚠️ KB 存在可合并的裸 stub 重复（见上方 ✂️ 清单）；由下次 KB 会话裁决后 --apply（不阻断流水线）...")

    # 步骤 0ad: dreaming 日报 §7 job 名对账（2026-10-23 新增，warn-only）
    # 背景：dreaming §7 虚构「记忆维护-周五」（thursday 系列外推）；daily-report 由插件
    # magic-token 生成、cron message 不可改 → 事后门禁对账 job 名 vs cron list 实名。
    print("\n🚦 步骤 0ad/9: dreaming 日报验证点 job 名对账 (dream_report_guard.py)")
    r = run_script("../scripts/dream_report_guard.py", timeout=180)
    results["dream_report_guard"] = r
    if not r["success"]:
        print("⚠️ dreaming 日报验证点表含虚构/未知 job 名（见上方），下轮 dreaming 应修正（不阻断流水线）...")

    # 步骤 0k: 五维评分 None 契约门禁（2026-10-17 新增，纯逻辑合成输入秒级）
    # 背景：10-08 立项「隐性 5.0 填充」改造（98820ca + 3977840）。缺数据必须 None，
    # 禁止 or 0/or 50/5.0 托底；RSI<30 不加分口径一并锁定。防未来改码回潮。
    print("\n🚦 步骤 0k/9: 五维评分 None 契约门禁 (picks_none_contract_test.py)")
    r = run_script("../scripts/picks_none_contract_test.py", timeout=60)
    results["picks_none_contract"] = r
    if not r["success"]:
        print("⚠️ 五维评分 None 契约被破坏（见上方），缺失数据可能再次伪装成中性/强势分（不阻断流水线）...")

    # 步骤 0m: 基准池 CSV 增量刷新（2026-10-18 新增，非门禁而是数据供应）
    # 背景：基准池目录（analysis/data_paths.py → BASELINE_STOCK_DATA_DIR）是 alpha_beta_attr 等权基准池数据源，原为一次性脚本产物
    # 无刷新方，10-18 实测 54/54 陈旧（最新 10-08）。本步骤每周增量刷新+格式迁移+桩自愈。
    print("\n🔄 步骤 0m/9: 基准池 CSV 增量刷新 (refresh_stock_data.py)")
    r = run_script("../scripts/refresh_stock_data.py", timeout=420)
    results["refresh_stock_data"] = r
    if not r["success"]:
        print("⚠️ 基准池刷新有失败项（见上方），alpha_beta_attr 可能用过期基准（不阻断流水线）...")

    # 步骤 0s: chip 缓存刷新（2026-10-18 新增，非门禁而是数据供应）
    # 背景：chip 第 5 维复活后接进生产，但 chip_/chipmetrics_ 两处缓存均为无条件命中、
    # cron 无任何刷新方 → 缓存会冻结，cost_bias 拿新价减旧成本 → −0.20 档静默失效。
    # 本步骤幂等增量刷新（无新数据全部 skip，实测 1s；有新增才重算尾部）。
    # 必须排在 0t 门禁之前，否则门禁被旧数据错误判红。
    print("\n🔄 步骤 0s/9: chip 缓存增量刷新 (chip_distribution_study.py --refresh)")
    r = run_script("../scripts/chip_distribution_study.py", args=["--refresh"], timeout=600)
    results["chip_refresh"] = r
    if not r["success"]:
        print("⚠️ chip 刷新有失败项（见上方），chip 维可能陈旧（不阻断流水线）...")

    # 步骤 0t: chip 缓存新鲜度契约门禁（2026-10-18 新增，纯逻辑 + 临时目录隔离）
    # 锁：陈旧阈值分档 / 陈旧到不可信 → 该维 None（禁止用旧数据打分）/ 增量==全量 /
    # refresh 同步判据含全市场基准（两边同时落后也必须追，截断测试曾在这里假绿）。
    print("\n🚦 步骤 0t/9: chip 新鲜度契约门禁 (chip_freshness_test.py)")
    r = run_script("../scripts/chip_freshness_test.py", timeout=60)
    results["chip_freshness"] = r
    if not r["success"]:
        print("⚠️ chip 新鲜度契约被破坏（见上方），第 5 维可能拿旧筹码打分（不阻断流水线）...")

    # 步骤 0t2: auto_executor 管道 e2e 门禁（2026-12-14 新增；缘起执行审计暴露
    # Gap#1 隔日引擎卖×今日信号翻转未复核 / Gap#2 门控买入静默丢弃。
    # 两测试均沙箱隔离并自检生产文件 sha256 零变化；失败不阻断但可见告警。）
    print("\n🚦 步骤 0t2/9: auto_executor 管道 e2e 门禁 (test_auto_executor_e2e.py)")
    r = run_script("test_auto_executor_e2e.py", timeout=120)
    results["auto_executor_e2e"] = r
    if not r["success"]:
        print("⚠️ auto_executor 隔日意向复核/风控豁免契约被破坏（见上方），卖出管道可能再次顺多信号或误撤止损（不阻断流水线）...")
    print("\n🚦 步骤 0t2/9: 030 意向接线 selftest (arb_intents.py --selftest)")
    r = run_script("arb_intents.py", args=["--selftest"], timeout=60)
    results["arb_intents_selftest"] = r
    if not r["success"]:
        print("⚠️ arb_intents 买入意向/门控 CANCELLED 落盘契约被破坏（见上方）（不阻断流水线）...")

    # 步骤 0t3: failure_cases ledger→sqlite 增量同步契约门禁（2026-12-15 新增）
    # 缘起：analytics.db 的 failure_cases 表自 11-08 一次性迁移后无人写，15:30
    # 收盘「最近失败案例」推送读到六周前（11-04~11-06）库存。lock：首跑全量补全、
    # 复跑幂等（含 raw_action 缺失的 loss_exit 行 —— SQLite NULL≠NULL 坑）、
    # 增量只补新行、缺失路径返回 0。测试只写临时目录，失败不阻断但可见告警。
    print("\n🚦 步骤 0t3/9: failure_cases sqlite 同步契约门禁 (test_failure_cases_sync.py)")
    r = run_script("test_failure_cases_sync.py", timeout=60)
    results["failure_cases_sync"] = r
    if not r["success"]:
        print("⚠️ failure_cases ledger→sqlite 同步契约被破坏（见上方），收盘推送可能再读旧库存（不阻断流水线）...")

    # 步骤 0t4: structural_fix_tickets json→sqlite 双 schema 兼容 + 孤儿对账契约门禁（2026-12-15 新增）
    # 缘起：build_tickets 的 SFT-*（unified_v2：created/rc_90d）与 logic_audit_guard 的
    # AUDIT-*（created_at/rc_count）两套 schema 并存，迁移函数只读 AUDIT 字段 → 12 张
    # SFT 全撞 NOT NULL 写不进；改 ticket_id 后 sqlite 留 7 条孤儿 → 看板 OPEN 工单数虚高
    # （25 vs 18）。测试只写临时目录，失败不阻断但可见告警。
    print("\n🚦 步骤 0t4/9: structural_fix_tickets 同步契约门禁 (test_structural_fix_tickets_sync.py)")
    r = run_script("test_structural_fix_tickets_sync.py", timeout=60)
    results["structural_fix_tickets_sync"] = r
    if not r["success"]:
        print("⚠️ structural_fix_tickets json→sqlite 同步契约被破坏（见上方），看板 OPEN 工单数可能失真（不阻断流水线）...")

    # 步骤 0t5: execution_audit json→sqlite kind 字段契约门禁（2026-12-15 新增）
    # 缘起：actionable 列表自 12-08 口径混有 kind='buy' 的行，迁移函数全硬编码
    # kind="sell" → 48 条买入审计被标成 sell（12-14 kind=sell 但 action=买入）。
    # lock：kind 按源落库 / 缺省 fallback sell / 旧错标行清理 / 幂等。失败不阻断但告警。
    print("\n🚦 步骤 0t5/9: execution_audit kind 同步契约门禁 (test_execution_audit_kind_sync.py)")
    r = run_script("test_execution_audit_kind_sync.py", timeout=60)
    results["execution_audit_kind_sync"] = r
    if not r["success"]:
        print("⚠️ execution_audit json→sqlite kind 契约被破坏（见上方），审计看板 kind 分布可能失真（不阻断流水线）...")

    # 步骤 0u: 对撞 U 型假设样本监测（2026-10-19 新增，10-18 反事实报告遗留 TODO）
    # --replay 先重放刷新评估日明细（样本能自然增长的唯一途径），失败降级用旧明细；
    # 计数 >100 自动跑 U 型重测并落盘报告。监测型步骤，不阻断。
    print("\n📈 步骤 0u/9: 对撞 U 型假设样本监测 (clash_ushape_monitor.py --replay)")
    r = run_script("../scripts/clash_ushape_monitor.py", args=["--replay"], timeout=1200)
    results["clash_ushape_monitor"] = r
    if not r["success"]:
        print("⚠️ 对撞样本监测失败（评估明细缺失/损坏？见上方），不阻断流水线...")

    # 步骤 0v: 评分器组件/维度证据审计刷新（2026-10-20 新增，research 刷新 warn-only）
    # 背景：组件审计(v4 反证→反向落地) + LODO(fund 最弱环节) 证据需按周刷新，
    # 追踪组件变更后的边际是否漂移；纯本地秒级~分钟级，失败不阻断。
    print("\n📈 步骤 0v/9: 评分器组件证据审计 (score_component_audit.py)")
    r = run_script("../scripts/score_component_audit.py", timeout=300)
    results["score_component_audit"] = r
    if not r["success"]:
        print("⚠️ 组件审计刷新失败（不阻断；生产口径变更后应同步此脚本镜像）...")
    print("\n📈 步骤 0v/9: 评分器留一维审计 (dim_leave_out_audit.py)")
    r = run_script("../scripts/dim_leave_out_audit.py", timeout=300)
    results["dim_leave_out_audit"] = r
    if not r["success"]:
        print("⚠️ LODO 审计刷新失败（不阻断）...")

    # 步骤 0n: 单簇市值暴露上限契约门禁（2026-10-18 新增，纯逻辑合成输入秒级）
    # 背景：只数≤2 口径在组合评分卡(ef81ed2)中证明对收益/回撤均无保护 →
    # 升级为组合层单簇市值占比≤25%(持仓期持续生效)。本门禁锁 12 场景语义:
    # fail-open / 只管买入 / 空组合豁免 / 齐涨漂移拦截 / mv_map 当日市值优先。
    print("\n🚦 步骤 0n/9: 单簇市值暴露契约门禁 (cluster_expo_cap_test.py)")
    r = run_script("../scripts/cluster_expo_cap_test.py", timeout=60)
    results["cluster_expo_cap"] = r
    if not r["success"]:
        print("⚠️ 单簇暴露上限契约被破坏（见上方），同相关簇约束可能回潮为建仓瞬时口径（不阻断流水线）...")

    # 步骤 0o: 组合总仓位上限契约门禁（2026-10-18 新增，纯逻辑合成输入秒级）
    # 背景：约束层盘点发现 030 total_limit_amount 无消费方（哑铃 80%+20% 可满仓）→
    # 接线 _apply_total_expo_cap 执法。本门禁锁执法/fail-open/开关回退语义。
    print("\n🚦 步骤 0o/9: 总仓位上限契约门禁 (total_expo_cap_test.py)")
    r = run_script("../scripts/total_expo_cap_test.py", timeout=60)
    results["total_expo_cap"] = r
    if not r["success"]:
        print("⚠️ 总仓位上限契约被破坏（见上方），030 动态总仓上限可能再次静默失效（不阻断流水线）...")

    # 步骤 0p: 方向分配上限契约门禁（2026-10-18 新增，纯逻辑+离线供给）
    # 背景：direction_allocation 曾因 refresh 传空 watchlist 恒为 {} → 方向上限死代码。
    # 本门禁同时锁「供给端非空」与「已满拦截/空 fail-open」两端语义。
    print("\n🚦 步骤 0p/9: 方向分配上限契约门禁 (direction_cap_test.py)")
    r = run_script("../scripts/direction_cap_test.py", timeout=90)
    results["direction_cap"] = r
    if not r["success"]:
        print("⚠️ 方向分配上限契约被破坏（见上方），方向级资金上限可能再次静默失效（不阻断流水线）...")

    # 步骤 0q: 三因素门控缺失语义契约门禁（2026-10-18 新增，纯离线桩）
    # 背景：原实现「缺失→中性50」使技术90+双缺=68分恒放行；已改 None 传播 +
    # GATE_MISSING_POLICY(fail_closed 默认)。本门禁锁缺失语义 + 门槛 + 回退路径。
    print("\n🚦 步骤 0q/9: 门控缺失语义契约门禁 (gate_missing_policy_test.py)")
    r = run_script("../scripts/gate_missing_policy_test.py", timeout=90)
    results["gate_missing_policy"] = r
    if not r["success"]:
        print("⚠️ 三因素门控缺失语义契约被破坏（见上方），缺失可能又退化为中性分（不阻断流水线）...")

    # 步骤 0r: Tier 屏蔽留痕契约门禁（2026-10-18 新增，纯离线 + 临时目录隔离）
    # 背景：Tier2/3 静默吞掉 20.6% 买入信号，评估口径看不见 → 改「配置+显式标注」。
    # 锁：Tier3 空仓买入必须拦（原漏拦）+ suppressed_* 字段 + jsonl 追加。
    print("\n🚦 步骤 0r/9: Tier屏蔽留痕契约门禁 (tier_suppression_test.py)")
    r = run_script("../scripts/tier_suppression_test.py", timeout=60)
    results["tier_suppression"] = r
    if not r["success"]:
        print("⚠️ Tier 屏蔽留痕契约被破坏（见上方），被吞信号可能再次静默消失（不阻断流水线）...")

    # 步骤 0s: 强制止损通道端到端门禁（2026-12-06 新增，纯离线沙箱秒级）
    # 背景：12-05 复盘查出 `_stop` 拦截四处漏洞（卖出前清零/斐波分批/tier1 吞/去重拦），
    # 以及 12-06 凌晨 e2e 自身把测试意向写进生产（隔离不全）→ 两层一起锁：
    #   ① force_stop_e2e_test.py（T1~T9：tier1/去重/fib/复位/TTL/计划/再武装/收敛）
    #   ② test_isolation_guard.py（测试脚本必须重定向三 FILE + PC/AE 全部路径常量 + 沙箱在工作区内）
    print("\n🚦 步骤 0s/9: 强制止损通道 e2e 门禁 (force_stop_e2e_test.py)")
    r = run_script("../scripts/force_stop_e2e_test.py", timeout=120)
    results["force_stop_e2e"] = r
    if not r["success"]:
        print("⚠️ 强制止损通道被破坏（见上方），state._stop 拦截可能再次失效（不阻断流水线）...")

    print("\n🚦 步骤 0s2/9: 测试隔离门禁 (test_isolation_guard.py)")
    r = run_script("../scripts/test_isolation_guard.py", timeout=60)
    results["test_isolation"] = r
    if not r["success"]:
        print("⚠️ 有测试脚本隔离不全（见上方），可能写入生产 data/（不阻断流水线）...")

    # 步骤 1: 单窗口回测
    print("\n📊 步骤 1/8: 单窗口回测 (backtest_strategies.py)")
    r = _resume_skip("backtest", resume_record)
    if r is None:
        r = run_script("backtest_strategies.py", timeout=600)  # 10分钟上限，当前约3.5分钟跑完，留足缓冲
    results["backtest"] = r
    if not r["success"]:
        print("⚠️ 回测失败，继续后续步骤...")
    
    # 步骤 2: 参数调优 —— R5 双周制(2026-10-17 用户批准): 偶数 ISO 周才重调，跳过周其余步骤照常
    # (diff/evaluate 对未变参数自动报「无变更/不可归因」，数据链路不受影响；--force-tune 可强制)
    import datetime as _dt
    _iso_week = _dt.date.today().isocalendar()[1]
    if (_iso_week % 2 != 0) and ("--force-tune" not in sys.argv):
        print(f"\n⏭️ 步骤 2/8: 双周调参跳过周 (ISO 第{_iso_week}周) —— 参数不重调 (--force-tune 可强制)")
        results["param_tune"] = {"success": True, "skipped": "biweekly", "stdout": f"skipped iso_week={_iso_week}"}
    else:
        print("\n⚙️ 步骤 2/8: 参数调优快速模式 (param_tune.py --fast)")
        r = _resume_skip("param_tune", resume_record)
        if r is None:
            r = run_script("param_tune.py", ["--fast"], timeout=1800)  # 30分钟上限，足够覆盖快速模式(约6分钟)+缓冲
        results["param_tune"] = r
    if not r["success"]:
        print("⚠️ 参数调优失败，继续后续步骤...")
    
    # 步骤 3: 跨周期验证 — 最后跑，带置信度仲裁写回（拥有最终决定权）
    print("\n🔍 步骤 3/9: 跨周期验证 + 置信度仲裁 (validate_strategies.py --arbitrate --pending-out)")
    # 2026-10-11(#8): 不再直接 --write-map —— 变更先进候审清单，由步骤 3c 按 DSR 分流，
    # DSR 不显著票的策略切换不再自动生效（记忆规约的强制化）。
    r = _resume_skip("validate", resume_record)
    if r is None:
        r = run_script("validate_strategies.py",
                       ["--arbitrate", "--pending-out", "data/strategy_pending.json"], timeout=1800)
    results["validate"] = r
    if not r["success"]:
        print("⚠️ 验证失败，继续后续步骤...")

    # 步骤 3b: DSR 运气基线体检（2026-10-05 新增，接自 frank-quant EP007 方法论）
    # 背景：「得分高≠可用」已固化为护栏，但护栏不看「best-of-N 里有多少是运气」。
    # 本步读步骤 3 刚产出的 validation_*.json（含 dsr_trials 逐窗口夏普），
    # 全池出 DSR 体检报告到 analysis/dsr_audit_<date>.md，不显著票数进周报。
    # 失败仅告警不阻断（防误伤主流程）。
    print("\n🎲 步骤 3b/9: DSR 运气基线体检 (dsr_sharpe.py)")
    val_file = os.path.join(ANALYSIS_DIR, f"validation_{today}.json")
    val_file = os.path.join(ANALYSIS_DIR, f"validation_{today}.json")
    if not os.path.exists(val_file):
        # 2026-10-11(#7) 补跑跨天回退：validation 取最新（被跳过的 validate 产物是原运行日的）
        _vals = sorted(glob.glob(os.path.join(ANALYSIS_DIR, "validation_*.json")))
        if _vals:
            val_file = _vals[-1]
            print(f"ℹ️ 未找到当日 validation，回退最新: {os.path.basename(val_file)}")
    if os.path.exists(val_file):
        r = _resume_skip("dsr_audit", resume_record)
        if r is None:
            r = run_script("dsr_sharpe.py",
                       ["--validation", val_file,
                        "--out", os.path.join(ANALYSIS_DIR, f"dsr_audit_{today}.md")],
                       timeout=300)
        results["dsr_audit"] = r
        if not r["success"]:
            print("⚠️ DSR 体检失败（不阻断流水线）...")
    else:
        print(f"⚠️ 未找到 {val_file}（步骤 3 未产出？），跳过 DSR 体检")
        results["dsr_audit"] = {"success": False, "stdout": "", "stderr": "validation 文件缺失", "elapsed": 0}
    
    # 步骤 3c: 策略候审闸门（2026-10-11 #8 新增）
    # 候审清单按 DSR 分流：显著自动写 map，偏弱/不显著留候审等人批准（apply --apply-symbol）。
    print("\n🚦 步骤 3c/9: 策略候审闸门 (apply_strategy_pending.py --auto)")
    r = run_script("../scripts/apply_strategy_pending.py", ["--auto"], timeout=120)
    results["apply_pending"] = r
    if not r["success"]:
        print("⚠️ 候审分流失败（不阻断；清单保留待人工处理）...")

    # 步骤 4: 调参差异榜
    print("\n⚖️ 步骤 4/8: 调参差异榜 (param_signal_diff.py)")
    r = _resume_skip("param_signal_diff", resume_record)
    if r is None:
        r = run_script("param_signal_diff.py", timeout=300)
    results["param_signal_diff"] = r
    if not r["success"]:
        print("⚠️ 差异榜失败，继续后续步骤...")
    
    # 步骤 5: 赛后验证（备份当前参数）
    print("\n🔄 步骤 5/8: 赛后验证 - 备份参数 (param_evaluate.py --backup)")
    r = _resume_skip("param_evaluate_backup", resume_record)
    if r is None:
        r = run_script("param_evaluate.py", ["--backup"], timeout=120)
    results["param_evaluate_backup"] = r
    if not r["success"]:
        print("⚠️ 参数备份失败，继续后续步骤...")
    
    # 步骤 6: 赛后验证（评估前 14 天）
    print("\n📈 步骤 6/8: 赛后验证 - 评估前 14 天 (param_evaluate.py)")
    r = _resume_skip("param_evaluate", resume_record)
    if r is None:
        r = run_script("param_evaluate.py", timeout=120)
    results["param_evaluate"] = r
    if not r["success"]:
        print("⚠️ 赛后验证失败，继续后续步骤...")
    
    # 步骤 7: 030 自动仓位微调 ⭐ 新增
    print("\n🔧 步骤 7/8: 030 自动仓位微调 (auto_adjust_position.py)")
    r = _resume_skip("auto_adjust", resume_record)
    if r is None:
        r = run_script("auto_adjust_position.py", timeout=60)
    results["auto_adjust"] = r
    if not r["success"]:
        print("⚠️ 自动微调失败（可能成交不足），继续...")

    # 步骤 7b: 方法论 skill 运用效果追踪（2026-12-12 立项，warn-only；扫描 research 产物判定分布）
    print("\n🚦 步骤 7b/9: 方法论 skill 运用效果追踪 (skill_effectiveness_tracker.py)")
    r = run_script("../scripts/skill_effectiveness_tracker.py", timeout=60)
    results["skill_effectiveness"] = r

    # 步骤 8: 生成简报并推送 Telegram（纯文本，绕开 LLM 与 Markdown 实体问题）
    print("\n📤 步骤 8/9: 生成周报简报并推送 Telegram")
    brief = build_brief(results, as_of=today)
    results["brief"] = push_brief(brief)

    # 汇总
    print(f"\n{'='*60}")
    print("📋 周回测全流水线完成汇总")
    print(f"{'='*60}")
    
    all_success = True
    for step, result in results.items():
        status = "✅" if result["success"] else "❌"
        elapsed = result.get("elapsed", 0)
        print(f"  {status} {step}: {elapsed:.1f}s")
        if not result["success"]:
            all_success = False
    
    # 保存运行记录
    run_record = {
        "date": run_date,
        "artifact_date": today,
        "resumed": resume_record is not None,
        "steps": results,
        "all_success": all_success,
        "total_elapsed": sum(r.get("elapsed", 0) for r in results.values()),
    }
    
    record_path = os.path.join(DATA_DIR, f"weekly_pipeline_{run_date}.json")
    with open(record_path, "w") as f:
        json.dump(run_record, f, ensure_ascii=False, indent=2, default=str)
    
    print(f"\n📄 运行记录已保存: {record_path}")
    
    if all_success:
        print("\n🎉 所有步骤成功！")
        return 0
    else:
        print("\n⚠️ 部分步骤失败，请检查日志")
        return 1


def _read_json_file(path):
    """安全读取 JSON；失败返回 None。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _latest_validation():
    """取最新的 validation_YYYY-MM-DD.json（用于策略变更数）。"""
    try:
        files = [f for f in os.listdir(ANALYSIS_DIR) if f.startswith("validation_") and f.endswith(".json")]
        if not files:
            return None
        files.sort(reverse=True)
        return _read_json_file(os.path.join(ANALYSIS_DIR, files[0]))
    except Exception:
        return None


def _parse_brief_bool(line):
    """异彩榜提炼：去掉 markdown 表格符号只留数值行。"""
    return line


def build_brief(results=None, as_of=None):
    """读取各步骤产物生成纯文本周报简报。results 可含 param_signal_diff 的 stdout。
    as_of: 补跑模式传入原运行日，保证 backtest/validation 产物路径对齐（2026-10-11 #7）。"""
    today = (as_of or datetime.now().strftime("%Y-%m-%d"))
    lines = []
    lines.append("每周A股策略回测更新简报 " + today)
    lines.append("")

    # 一、策略回测（从 backtest 报告提炼策略榜，去 markdown 符号）
    bt_path = os.path.join(ANALYSIS_DIR, "backtest", today + ".md")
    if not os.path.exists(bt_path):
        # 2026-10-11(#7) 补跑跨天回退：backtest 报告取最新
        import glob as _g
        _bts = sorted(_g.glob(os.path.join(ANALYSIS_DIR, "backtest", "*.md")))
        if _bts:
            bt_path = _bts[-1]
            print(f"ℹ️ 未找到当日 backtest 报告，回退最新: {os.path.basename(bt_path)}")
    try:
        if os.path.exists(bt_path):
            with open(bt_path, encoding="utf-8") as f:
                content = f.read()
            # 抽整体概况后的策略总分/胜率关键行
            seg = content.split("## 整体概况")[-1].split("## 各策略")[0]
            rows = []
            for ln in seg.splitlines():
                ln = ln.strip()
                if ln.startswith("|") and "平均收益" not in ln and "指标" not in ln and ln.replace("|", "").replace("-", "").strip():
                    rows.append("  " + ln.strip(" |").replace("|", " · "))
            # 从表头行推导策略数（排除 '指标' 列）
            strategy_count = 0
            for ln in seg.splitlines():
                ln = ln.strip()
                if ln.startswith("|") and "指标" in ln:
                    strategy_count = len([c for c in ln.split("|") if c.strip()]) - 2  # 减去首尾空列
                    break
            if strategy_count:
                lines[1] = f"一、{strategy_count}策略全量回测"  # 修正标题
            lines.append("\n".join(rows[:9]) if rows else "(无策略榜行)")
            # 2026-10-11(#9): 小样本策略列标注——总交易次数<3 的列统计不可信，
            # 防止"交易1次、胜率82.86%、盈亏比52922"这类列被误读为真实实力。
            try:
                header_cells = None
                trades_cells = None
                for ln in seg.splitlines():
                    ln_s = ln.strip()
                    if ln_s.startswith("|") and "指标" in ln_s and header_cells is None:
                        header_cells = [c.strip() for c in ln_s.strip("|").split("|")]
                    if ln_s.startswith("|") and "总交易次数" in ln_s and trades_cells is None:
                        trades_cells = [c.strip() for c in ln_s.strip("|").split("|")]
                if header_cells and trades_cells and len(header_cells) == len(trades_cells):
                    small = [header_cells[i] for i in range(1, len(header_cells))
                             if trades_cells[i].isdigit() and int(trades_cells[i]) < 3]
                    if small:
                        lines.append(f"  ⚠️ 小样本策略列（交易<3次，统计不可信）: {', '.join(small)}")
                    else:
                        lines.append("  ✅ 全部策略交易次数≥3，无小样本列")
            except Exception as e:  # noqa: BLE001
                lines.append(f"  (小样本标注解析失败: {e})")
        else:
            lines.append("(backtest 报告未生成)")
    except Exception as e:
        lines.append(f"(回测摘要解析失败: {e})")
    lines.append("")

    # 二、策略/参数变更（三分类: 真变参/策略增删/仅分数漂移 —— 审计 R4, 2026-10-17）
    # 旧口径 dict 直接比对含分数 → 分数漂移也计入「参数变更」，N 只虚高且误导
    lines.append("二、策略/参数变更")
    if isinstance(results.get("param_tune"), dict) and results["param_tune"].get("skipped"):
        lines.append("⏭️ 本周为双周调参跳过周（R5），参数未重调；下列对比为与基线的存量差异")
    try:
        from param_evaluate import classify_changes, _load_stocks_map  # 同目录复用, 口径单一
        new_stocks = _load_stocks_map(os.path.join(DATA_DIR, "adaptive_params.json"))
        prev_stocks = _load_stocks_map(os.path.join(DATA_DIR, "adaptive_params_prev.json"))
        cls = classify_changes(prev_stocks, new_stocks)
        _base = None
        try:
            with open(os.path.join(DATA_DIR, "adaptive_params_prev.json"), encoding="utf-8") as _f:
                _base = (json.load(_f) or {}).get("date")
        except Exception:
            _base = None
        if cls["param_changed"]:
            lines.append(f"真参数变更 {len(cls['param_changed'])} 只: " + ", ".join(sorted(cls['param_changed'])[:12]))
        else:
            lines.append("真参数变更 0 只")
        if cls["set_changed"]:
            lines.append(f"策略增删 {len(cls['set_changed'])} 只: " + ", ".join(sorted(cls['set_changed'])[:8]))
        else:
            lines.append("策略增删 0 只")
        lines.append(f"仅分数漂移 {len(cls['score_only'])} 只（窗口右移所致, 非调参效果, 不改变信号）｜对照基线: {_base or '未知'}")
    except Exception as e:
        lines.append(f"(变更统计失败: {e})")
    lines.append("")

    # 三、调参差异榜（优先用 pipeline 捕获的 stdout；否则读文件）
    lines.append("三、调参对照信号差异榜")
    diff_txt = ""
    if results and results.get("param_signal_diff"):
        diff_txt = results["param_signal_diff"].get("stdout", "") or ""
    if not diff_txt:
        diff_path = os.path.join(ANALYSIS_DIR, "daily", f"{today}_param_signal_diff.md")
        if os.path.exists(diff_path):
            try:
                with open(diff_path, encoding="utf-8") as f:
                    diff_txt = f.read()
            except Exception:
                diff_txt = ""
    if diff_txt:
        # 提炼核心：方向反转/新卖/新买/策略切换 + 摘要
        keep = []
        for ln in diff_txt.splitlines():
            ln = ln.strip()
            # 明细行（如 "中信证券(600030): 旧[...] -> 新[...]"）不含关键词，曾全被过滤，
            # 导致简报只剩表头无明细、读者看不到新卖/切换具体是哪几只（2026-10-17 修复）
            if any(k in ln for k in ["方向反转", "新出现卖出", "新出现买入", "策略切换但", "差异榜摘要", "🔁", "🔴 新", "🟢 新", "🔄 策略", "跳过", "无差异", "反转", "新卖", "新买"]) or ("旧[" in ln and "新[" in ln):
                keep.append(ln)
        lines.append("\n".join(keep[:28]) if keep else diff_txt[:400].strip())
    else:
        lines.append("(param_signal_diff 无输出/未生成)")
    lines.append("")

    # 四、调参赛后验证
    lines.append("四、调参赛后验证(08-08以来)")
    eval_path = os.path.join(ANALYSIS_DIR, "daily", f"{today}_param_eval.md")
    if os.path.exists(eval_path):
        try:
            with open(eval_path, encoding="utf-8") as f:
                eval_txt = f.read()
            highlights = [l for l in eval_txt.splitlines() if any(k in l for k in ["被调参", "建议回滚", "有成交", "观察中"])]
            if highlights:
                for hline in highlights[:6]:
                    lines.append(hline.strip())
                # 带出恶化明细
                for l in eval_txt.splitlines():
                    if l.strip().startswith("🔴") or l.strip().startswith("⚠️ **建议回滚"):
                        lines.append(l.strip())
            else:
                lines.append(eval_txt.strip()[:500])
        except Exception as e:
            lines.append(f"(赛后验证读取失败: {e})")
    else:
        lines.append("(param_eval 未生成)")
    lines.append("")

    # 五、DSR 显著名单（2026-10-05 新增；读步骤 3b 产出的 dsr_audit_<date>.json）
    # 意义：这些票的「最优策略历史夏普」高过「同池 N 次挑选纯运气的最高值」，
    # 策略信号与个股特质匹配是真实的；未上榜 ≠ 废票，只是策略选择环节 ≈ 随机。
    lines.append("五、DSR显著名单(历史夏普≠挑选运气)")
    dsr_path = os.path.join(ANALYSIS_DIR, f"dsr_audit_{today}.json")
    try:
        if os.path.exists(dsr_path):
            with open(dsr_path, encoding="utf-8") as f:
                dsr_rows = json.load(f)
            sig = [r for r in dsr_rows
                   if r.get("status") == "ok" and "不显著" not in r.get("verdict", "") and "显著" in r.get("verdict", "")]
            n_ok = sum(1 for r in dsr_rows if r.get("status") == "ok")
            if sig:
                sig.sort(key=lambda x: -x.get("DSR", 0))
                for r in sig:
                    lines.append(f"  {r['name']}({r['symbol']}) {r.get('selected_display') or r.get('selected')}"
                                 f" 夏普{r['observed_sharpe_annual']} vs 运气基线{r['expected_max_sharpe_annual_by_luck']}"
                                 f" DSR={r['DSR']}")
                lines.append(f"  共 {len(sig)}/{n_ok} 只显著;未上榜≠废票,仅策略选择≈随机,信号降权看待")
            else:
                lines.append(f"  本轮 0/{n_ok} 只显著(全池最优策略均无法与运气区分,重要信号)")
        else:
            lines.append("(dsr_audit 未生成,检查步骤 3b)")
    except Exception as e:
        lines.append(f"(DSR名单读取失败: {e})")
    lines.append("")

    # 六、候审策略变更（2026-10-11 #8 新增；读步骤 3c 分流后的 strategy_pending.json）
    # 等待/恢复语义：候审存在=waiting；用户批准后 apply --apply-symbol=resume。
    lines.append("六、策略变更候审(DSR不显著,待人工批准)")
    try:
        pend_path = os.path.join(DATA_DIR, "strategy_pending.json")
        if os.path.exists(pend_path):
            with open(pend_path, encoding="utf-8") as f:
                pend = json.load(f)
            pend_ch = pend.get("changes", [])
            if pend_ch:
                for ch in pend_ch:
                    lines.append(f"  {ch['name']}({ch['symbol']}) {ch['old']} -> {ch['new']}")
                lines.append("  ⏸️ 以上变更未生效；批准=回复时说明,驳回=不处理/明示驳回 (apply_strategy_pending.py)")
            else:
                lines.append("  无候审变更")
        else:
            lines.append("  无候审变更")
    except Exception as e:
        lines.append(f"(候审清单读取失败: {e})")
    lines.append("")

    # 七、拦截效能审计（2026-12-05 新增；读步骤 0_audit 产出的 audit_<date>.json）
    # 意义：人工禁买/禁卖计划是否有真实避坑贡献，逐周量化；样本少时仅报样本量不解读。
    lines.append("七、拦截效能审计(人工计划避坑率)")
    try:
        _audit_files = sorted(glob.glob(os.path.join(CONFLICTS_DIR_G, "audit_*.json")), reverse=True)
        if _audit_files:
            with open(_audit_files[0], encoding="utf-8") as f:
                aud = json.load(f)
            _aud_date = os.path.basename(_audit_files[0]).replace("audit_", "").replace(".json", "")
            _s5 = aud.get("summary", {}).get("5", {})
            if _s5.get("total"):
                lines.append(f"  T+5: 拦截 {_s5['total']} 笔 | 避坑率 {_s5['avoid_rate']:.0%} | 平均后续走势 {_s5['avg_ret']:+.2%} (审计日 {_aud_date})")
                _s10 = aud.get("summary", {}).get("10", {})
                _s20 = aud.get("summary", {}).get("20", {})
                if _s10.get("total"):
                    lines.append(f"  T+10: 避坑率 {_s10['avoid_rate']:.0%} ({_s10['avg_ret']:+.2%}) | T+20: 避坑率 {_s20.get('avoid_rate', 0) or 0:.0%} ({_s20.get('avg_ret') or 0:+.2%})")
                _worst = [r for r in aud.get("rows", [])
                          if (r.get("horizons", {}).get("5", {}) or {}).get("ret") is not None
                          and ((r["action"] == "买入" and r["horizons"]["5"]["ret"] > 0.03) or
                               (r["action"] == "卖出" and r["horizons"]["5"]["ret"] < -0.03))]
                for r in _worst[:3]:
                    _ret = r["horizons"]["5"]["ret"]
                    lines.append(f"  ❌ 错失: {r['date']} {r['name']}({r['symbol']}) {r['action']}拦截 -> {_ret:+.2%}")
            else:
                lines.append(f"  暂无可回溯样本 (审计日 {_aud_date}; 拦截后未满 T+5 属正常，勿报错)")
        else:
            lines.append("  (审计产物未生成，检查步骤 0_audit)")
    except Exception as e:
        lines.append(f"  (拦截审计读取失败: {e})")
    lines.append("")

    lines.append("—— 由 weekly_full_pipeline.py 自动生成（command cron 直跑，不经 LLM）")
    text = "\n".join(lines)
    _emit_dual_output(text)
    return text


def push_brief(brief_text):
    """用 send_telegram.py 纯文本推送到 Telegram；失败返回错误信息。

    ⚠️ 2026-09-17 修复：原先在此内联 `requests.post`，而本网络对 requests/urllib
    做 TLS 指纹识别 → ConnectionReset(54)，推送长期静默失败。
    现统一走 send_telegram 的传输层（curl_cffi 优先，自动回退 requests）。
    """
    try:
        import sys as _sys
        _sys.path.insert(0, WORKSPACE)
        if os.getenv("WFP_SKIP_PUSH"):
            # 2026-10-11(#7): 测试钩子——补跑干测时不重复推 Telegram
            print("(WFP_SKIP_PUSH=1，跳过推送)")
            return {"success": True, "skipped": True}
        from send_telegram import _post, API_URL, CHAT_ID
        # parse_mode="" 纯文本：含 () / 冒号易触发 Markdown 实体错误
        payload = {"chat_id": CHAT_ID, "text": brief_text, "parse_mode": ""}
        resp = _post(f"{API_URL}/sendMessage", json=payload, timeout=30)
        data = resp.json()
        if data.get("ok"):
            return {"success": True, "message_id": data.get("result", {}).get("message_id")}
        return {"success": False, "error": data.get("description", "unknown")}
    except Exception as e:
        return {"success": False, "error": str(e)}


if __name__ == "__main__":
    sys.exit(main())
