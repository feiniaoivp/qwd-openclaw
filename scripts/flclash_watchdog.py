#!/usr/bin/env python3
"""FlClash 运行可靠性 watchdog。

检测三件事：
1) FlClash 主进程 / FlClashCore 是否存活（死机肇事进程是 FlClash 0.9.0，已升级 0.9.5）；
2) /Library/Logs/DiagnosticReports 是否出现新的 kernel panic；
3) ~/Library/Logs/DiagnosticReports 是否出现新的 FlClash crash 报告。

异常即推送 Telegram（send_telegram 自带 7890 代理兜底），exit 1；正常 exit 0。
状态落盘 data/flclash_watchdog_state.json（首次运行把已有 panic 列为基线，不重复告警历史）。
"""
import os
import sys
import json
import glob
import subprocess
import time

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
# 必须同时插入：工作区根 + analysis/（脚本模式 sys.path 样板铁律）
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from analysis.safe_write import backup_atomic_write

STATE_FILE = os.path.join(WORKSPACE, "data", "flclash_watchdog_state.json")
PANIC_GLOB = "/Library/Logs/DiagnosticReports/*.panic"
CRASH_GLOB = os.path.expanduser("~/Library/Logs/DiagnosticReports/*[Cc]lash*")
LOG = os.path.join(WORKSPACE, "logs", "flclash_watchdog.log")


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line)
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, "a") as f:
            f.write(line + "\n")
    except Exception:
        pass


def sh(cmd, timeout=15):
    try:
        r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip()
    except Exception as e:
        return f"__ERR__{e}"


def load_state():
    try:
        with open(STATE_FILE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(s):
    tmp = STATE_FILE + ".tmp"
    backup_atomic_write(tmp, s, indent=1, ensure_ascii=False)
    os.replace(tmp, STATE_FILE)


def main():
    alerts = []
    st = load_state()
    now = time.time()

    # 1) 进程存活：主进程命令行以 /MacOS/FlClash 结尾（排除 FlClashCore）
    pids = [p for p in sh("pgrep -f 'MacOS/FlClash$'").split() if p.isdigit()]
    if not pids:
        alerts.append("🔴 FlClash 主进程不存在（pgrep 'MacOS/FlClash$' 无匹配）——代理隧道可能已断")
    core = [p for p in sh("pgrep -f 'MacOS/FlClashCore'").split() if p.isdigit()]
    if not core:
        alerts.append("🟠 FlClashCore 不存在")

    res = ""
    if pids:
        out = sh(f"ps -p {','.join(pids)} -o %cpu=,%mem=,etime=")
        res = out.replace("\n", " | ")

    # 2) 新 kernel panic（首次运行把现有 panic 当基线）
    panics = sorted(os.path.basename(p) for p in glob.glob(PANIC_GLOB))
    known_panics = set(st.get("known_panics", []))
    if not known_panics and panics:
        known_panics = set(panics)
    for p in panics:
        if p not in known_panics:
            alerts.append(f"🔴 新 kernel panic: {p}")

    # 3) 新 FlClash crash 报告
    crashes = glob.glob(CRASH_GLOB)
    last_crash_mtime = st.get("last_crash_mtime", 0)
    for c in crashes:
        if os.path.getmtime(c) > last_crash_mtime:
            alerts.append(f"🔴 新 crash 报告: {os.path.basename(c)}")

    save_state({
        "last_check": now,
        "known_panics": sorted(known_panics | set(panics)),
        "last_crash_mtime": max([last_crash_mtime] + [os.path.getmtime(c) for c in crashes]) if crashes else last_crash_mtime,
        "flclash_pids": pids,
        "core_pids": core,
        "resource": res,
        "last_alerts": alerts,
    })

    if alerts:
        log("ALERT: " + " ; ".join(alerts) + (f" [res:{res}]" if res else ""))
        try:
            from send_telegram import send_message
            send_message("🚨 FlClash watchdog 告警\n" + "\n".join(alerts) + (f"\n资源: {res}" if res else ""))
        except Exception as e:
            log(f"推送失败: {e}")
        return 1
    log(f"ok pids={pids} core={core} res={res or 'n/a'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
