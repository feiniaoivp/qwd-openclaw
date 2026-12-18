#!/usr/bin/env python3
"""部署点③ 端到端验证：模拟「universe 周更被中止 + pipeline 慢步骤全成功」。

这正是原缺口的场景：
  - pipeline 的 weekly_pipeline_*.json 里慢步骤全 success → _load_resume_record 返回 'clean'
  - universe 的 weekly_refresh_log.json 里有 aborted 标记 → 需要补跑
原逻辑在此直接 return 0 → universe 永不补跑。

验证：把两个文件都指向临时目录（不碰生产），确认 resume 路径会触发 universe 补救。
"""
import os
import sys
import json
import tempfile
import shutil
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def main():
    from analysis import weekly_full_pipeline as wf

    tmpdir = tempfile.mkdtemp(prefix="e2e_resume_", dir=os.path.join(WORKSPACE, ".openclaw", "tmp"))
    orig_log = wf._UNIVERSE_LOG
    orig_data_dir = wf.DATA_DIR
    calls = []

    try:
        # 桩：把 universe 周更替换成记账桩（不真跑）
        def fake_run_script(script, args=None, timeout=600):
            calls.append({"script": script, "args": args, "timeout": timeout})
            return {"success": True, "stdout": "[stub]", "stderr": "", "elapsed": 0.1}

        wf.run_script = fake_run_script

        # 场景 A: universe 被中止 + pipeline 慢步骤全成功 → 必须补跑 universe
        wf.DATA_DIR = tmpdir
        os.makedirs(os.path.join(tmpdir, "universe"), exist_ok=True)
        uni_log = os.path.join(tmpdir, "universe", "weekly_refresh_log.json")
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
        with open(uni_log, "w", encoding="utf-8") as f:
            json.dump({"date": now_str,
                       "steps": {"indices": "4/4", "basic": "rc=0",
                                 "aborted": "concurrent_baostock_conflict_at_basic"}},
                      f, ensure_ascii=False)
        # pipeline 记录：慢步骤全成功 → _load_resume_record 应返回 'clean'
        with open(os.path.join(tmpdir, "weekly_pipeline_2026-12-18.json"), "w", encoding="utf-8") as f:
            json.dump({"date": datetime.now().strftime("%Y-%m-%d"),
                       "steps": {k: {"success": True} for k in wf.RESUME_SKIP_KEYS}}, f)

        wf._UNIVERSE_LOG = uni_log
        sys.argv = ["weekly_full_pipeline.py", "--resume", "latest"]
        calls.clear()
        rc = wf.main()
        uni_calls = [c for c in calls if "universe_weekly_refresh" in c["script"]]
        print(f"场景A（universe aborted + pipeline 全成功）: rc={rc}, universe 补跑调用数={len(uni_calls)}")
        if rc != 0 or len(uni_calls) != 1:
            print(f"❌ 场景A 失败：期望补跑 1 次，实际 {len(uni_calls)} 次；calls={calls}")
            return 1
        if uni_calls[0]["timeout"] != 2700:
            print(f"❌ 场景A 超时预算错误：{uni_calls[0]['timeout']} != 2700")
            return 1
        print("✅ 场景A 通过：原缺口已闭环（universe 被中止时 resume 会自动补跑）")

        # 场景 B: universe 全部成功 → 不应补跑
        with open(uni_log, "w", encoding="utf-8") as f:
            json.dump({"date": now_str,
                       "steps": {"indices": "4/4", "basic": "rc=0", "liq": "rc=0",
                                 "l1l2": "rc=0", "csv_fill": "rc=0"}}, f, ensure_ascii=False)
        calls.clear()
        rc = wf.main()
        uni_calls = [c for c in calls if "universe_weekly_refresh" in c["script"]]
        print(f"场景B（universe 全成功）: rc={rc}, universe 补跑调用数={len(uni_calls)}")
        if rc != 0 or len(uni_calls) != 0:
            print(f"❌ 场景B 失败：期望不补跑，实际 {len(uni_calls)} 次")
            return 1
        print("✅ 场景B 通过：全成功时不重复补跑")

        # 场景 C: universe 补跑失败 → 不阻断 pipeline（rc 仍 0）
        with open(uni_log, "w", encoding="utf-8") as f:
            json.dump({"date": now_str,
                       "steps": {"aborted": "concurrent_baostock_conflict_at_liq"}},
                      f, ensure_ascii=False)

        def failing_run_script(script, args=None, timeout=600):
            calls.append({"script": script})
            if "universe_weekly_refresh" in script:
                return {"success": False, "stdout": "", "stderr": "模拟失败", "elapsed": 1}
            return {"success": True, "stdout": "", "stderr": "", "elapsed": 0.1}

        wf.run_script = failing_run_script
        calls.clear()
        rc = wf.main()
        print(f"场景C（universe 补跑失败）: rc={rc}")
        if rc != 0:
            print("❌ 场景C 失败：补救失败不应阻断 pipeline")
            return 1
        print("✅ 场景C 通过：补救失败仅告警，不阻断")

        print()
        print("✅ 部署点③ 端到端验证 3 个场景全部通过")
        return 0
    finally:
        wf._UNIVERSE_LOG = orig_log
        wf.DATA_DIR = orig_data_dir
        shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
