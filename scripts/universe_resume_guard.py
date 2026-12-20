#!/usr/bin/env python3
"""universe 周更补救路径契约测试（2026-12-18 部署点③）。

背景：universe_weekly_refresh.py 在 baostock 并发抢占时会写
  summary["steps"]["aborted"] = "concurrent_baostock_conflict_at_basic|liq"
并明写「等 weekly-backtest-pipeline 跑完后由 weekly-pipeline-resume 补跑」，
但 resume 流程里从无此路径（设计意图与实现分叉）→ 12-12 事故永不自动补救。

本脚本只测**判定逻辑**（_universe_refresh_needs_recovery），不真跑周更。
退出码：0=全过，1=有失败。

用法：python3 scripts/universe_resume_guard.py [--selftest]
"""
import os
import sys
import json
import tempfile
import shutil
from datetime import datetime, timedelta

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from analysis.safe_write import backup_atomic_write


def _write_log(payload):
    """把 universe 周更日志写到临时路径，返回 (path, cleanup)。"""
    tmpdir = tempfile.mkdtemp(prefix="uni_resume_", dir=os.path.join(WORKSPACE, ".openclaw", "tmp"))
    path = os.path.join(tmpdir, "weekly_refresh_log.json")
    backup_atomic_write(path, payload, ensure_ascii=False)
    return path, tmpdir


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    from analysis import weekly_full_pipeline as wf

    cases = []

    def case(name, payload, expect_needs, patch_path=None):
        cases.append((name, payload, expect_needs, patch_path))

    now = datetime.now()
    today_str = now.strftime("%Y-%m-%d %H:%M")
    yest_str = (now - timedelta(days=1)).strftime("%Y-%m-%d %H:%M")
    old_str = (now - timedelta(days=9)).strftime("%Y-%m-%d %H:%M")

    # 1) 全成功 → 不需补跑
    case("全成功", {"date": today_str,
                    "steps": {"indices": "4/4", "basic": "rc=0", "liq": "rc=0",
                              "l1l2": "rc=0", "csv_fill": "rc=0"}}, False)
    # 2) aborted（并发抢占 basic）→ 需补跑
    case("并发抢占中止", {"date": today_str,
                          "steps": {"indices": "4/4", "basic": "rc=0",
                                    "aborted": "concurrent_baostock_conflict_at_basic"}}, True)
    # 3) aborted（并发抢占 liq）→ 需补跑
    case("并发抢占中止(liq)", {"date": today_str,
                               "steps": {"indices": "4/4", "basic": "rc=0",
                                         "aborted": "concurrent_baostock_conflict_at_liq"}}, True)
    # 4) 步骤 rc != 0 → 需补跑
    case("步骤失败 rc=124", {"date": today_str,
                             "steps": {"indices": "4/4", "basic": "rc=0", "liq": "rc=124"}}, True)
    # 5) error: 形式 → 需补跑
    case("步骤 error", {"date": today_str,
                        "steps": {"indices": "4/4", "basic": "rc=0", "idx_000852": "error:timeout"}}, True)
    # 6) 昨天（1 天内）且失败 → 需补跑
    case("昨日失败", {"date": yest_str,
                      "steps": {"basic": "rc=1"}}, True)
    # 7) 9 天前的失败 → **不补跑**（防拾 ancient record 全量重拉）
    case("9天前失败(过期)", {"date": old_str,
                             "steps": {"basic": "rc=1"}}, False)
    # 8) 缺 steps → 不补跑
    case("缺steps", {"date": today_str}, False)
    # 9) 日期不可解析 → 不补跑
    case("日期坏格式", {"date": "not-a-date", "steps": {"basic": "rc=1"}}, False)

    fails = []
    orig_log = wf._UNIVERSE_LOG
    try:
        for name, payload, expect_needs, _ in cases:
            path, tmpdir = _write_log(payload)
            wf._UNIVERSE_LOG = path
            try:
                needs, reason, rec = wf._universe_refresh_needs_recovery()
                ok = (needs == expect_needs)
                print(f"{'✅' if ok else '❌'} {name}: needs={needs}（预期 {expect_needs}） | {reason}")
                if not ok:
                    fails.append(f"{name}: needs={needs} 预期 {expect_needs}")
            except Exception as e:
                print(f"❌ {name}: 异常 {type(e).__name__}: {e}")
                fails.append(f"{name}: 异常 {e}")
            finally:
                wf._UNIVERSE_LOG = orig_log
                shutil.rmtree(tmpdir, ignore_errors=True)

        # 10) 文件不存在 → 不补跑（且不得抛异常）
        wf._UNIVERSE_LOG = os.path.join(WORKSPACE, ".openclaw", "tmp", "definitely_not_exists_xyz.json")
        try:
            needs, reason, _ = wf._universe_refresh_needs_recovery()
            ok = (needs is False)
            print(f"{'✅' if ok else '❌'} 记录不存在: needs={needs} | {reason}")
            if not ok:
                fails.append("记录不存在时 needs 应为 False")
        except Exception as e:
            print(f"❌ 记录不存在: 异常 {e}")
            fails.append(f"记录不存在时异常 {e}")
        finally:
            wf._UNIVERSE_LOG = orig_log
    finally:
        wf._UNIVERSE_LOG = orig_log

    print()
    if fails:
        print(f"❌ {len(fails)}/{len(cases)+1} 项失败:")
        for f in fails:
            print(f"   - {f}")
        return 1
    print(f"✅ universe 补救判定 {len(cases)+1} 项契约全部通过")
    return 0


if __name__ == "__main__":
    # 合并 e2e 验证（2026-12-18）：判定契约 + resume 端到端接线
    rc = main()
    if rc != 0:
        sys.exit(rc)
    # e2e 独立模块：验证 resume 流程真的会拉起补救（不只是判定逻辑）
    try:
        import subprocess as _sp
        e2e_path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "universe_resume_e2e.py")
        r = _sp.run([sys.executable, e2e_path], cwd=WORKSPACE,
                    capture_output=True, text=True, timeout=180)
        tail = (r.stdout or r.stderr or "").strip().splitlines()[-3:]
        for line in tail:
            print(line)
        if r.returncode != 0:
            print(f"❌ e2e 验证失败 (exit={r.returncode})")
            sys.exit(r.returncode)
    except Exception as e:
        print(f"❌ e2e 验证异常: {type(e).__name__}: {e}")
        sys.exit(1)
    sys.exit(0)
