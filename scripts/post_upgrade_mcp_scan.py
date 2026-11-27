#!/usr/bin/env python3
#!/usr/bin/env python3
"""升级后 MCP 授权扫描 + 批量重建清单生成（2026-11-28 切换 11.10 预案）。

用法:
  python3 scripts/post_upgrade_mcp_scan.py           # 扫描报告
  python3 scripts/post_upgrade_mcp_scan.py --recent 2h  # 只看近 2h 触发的
输出: MCP_ERR job 清单 + 重建命令草案（command 型直接给 --command；agentTurn 给重建要点）。
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta


def gw_jobs():
    r = subprocess.run(["openclaw", "cron", "list", "--json"], capture_output=True, text=True, timeout=90)
    d = json.loads(r.stdout)
    return d if isinstance(d, list) else d.get("jobs", [])


def gw_runs(job_id, limit=1):
    try:
        r = subprocess.run(["openclaw", "cron", "runs", job_id, "--limit", str(limit)],
                           capture_output=True, text=True, timeout=60)
        d = json.loads(r.stdout)
        entries = d.get("entries") if isinstance(d, dict) else d
        return entries or []
    except Exception:
        return []


def main():
    cutoff = None
    if "--recent" in sys.argv:
        i = sys.argv.index("--recent")
        val = sys.argv[i + 1] if len(sys.argv) > i + 1 else "2h"
        if val.endswith("h"):
            hours = float(val[:-1])
        elif val.endswith("d"):
            hours = float(val[:-1]) * 24
        else:
            hours = float(val)
        cutoff = (datetime.now() - timedelta(hours=hours)).timestamp()

    jobs = gw_jobs()
    print(f"gateway jobs: {len(jobs)}")
    mcp_err, healthy, not_run = [], [], []
    for j in jobs:
        jid = j.get("id") or ""
        name = j.get("name") or "?"
        st = j.get("state") or {}
        last_ms = st.get("lastRunAtMs") or 0
        last_status = st.get("lastRunStatus")
        if cutoff and last_ms and last_ms / 1000 < cutoff:
            not_run.append(name)
            continue
        entries = gw_runs(jid, 1)
        err_txt = ""
        for e in entries:
            err_txt = (e.get("error") or "") + (e.get("summary") or "")
        if "MCP_AUTHORIZATION_RETIRED" in err_txt or st.get("lastError", "") and "MCP" in (st.get("lastError") or ""):
            kind = (j.get("payload") or {}).get("kind")
            mcp_err.append((jid, name, kind))
        elif last_status == "error":
            mcp_err.append((jid, name, (j.get("payload") or {}).get("kind"), "non-mcp-error"))
        else:
            healthy.append(name)

    print(f"\n🔴 MCP_ERR/需重建 ({len(mcp_err)}):")
    for item in mcp_err:
        print(f"  {item[0]}  {item[1]}  kind={item[2]}" + (f"  [{item[3]}]" if len(item) > 3 else ""))
    print(f"\n✅ 健康 ({len(healthy)}): {', '.join(healthy[:8])}{'...' if len(healthy) > 8 else ''}")
    if cutoff:
        print(f"\n⏸️ 窗口外未运行 ({len(not_run)}): {', '.join(not_run[:6])}...")
    print("\n提示: command 型 job 重建用 --command 载荷免 LLM；agentTurn 用 add+删除旧记录。")


if __name__ == "__main__":
    main()
