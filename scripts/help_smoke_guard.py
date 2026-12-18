#!/usr/bin/env python3
"""5 个消费方脚本的 --help 冒烟 + 零副作用验证（2026-12-18 族群修复）。

用 subprocess.run(timeout=) 控制超时（macOS 无 timeout 命令）。
超时即意味着该脚本不认 --help 而真跑了 → 判失败。
"""
import os
import sys
import json
import subprocess

WORKSPACE = "/Users/duguke/.openclaw/workspace"
CASES = [
    ("scripts/fill_missing_stock_csv.py", 30),
    ("scripts/chip_distribution_study.py", 30),
    ("run_analysis.py", 30),
    ("analyze_all_stocks.py", 30),
    ("analysis/market_breadth_scan.py", 30),
]
BASE = "/tmp/baseline_sig2.json"


def sig_now():
    out = {}
    for d in ["/Users/duguke/stock_data", "/Users/duguke/.openclaw/workspace/data/stock_data"]:
        if not os.path.isdir(d):
            continue
        for f in sorted(os.listdir(d)):
            if f.endswith(".csv"):
                p = os.path.join(d, f)
                st = os.stat(p)
                out[p] = [st.st_mtime_ns, st.st_size]
    for extra in ["/Users/duguke/.openclaw/workspace/analysis_summary_all.md",
                  "/Users/duguke/.openclaw/workspace/data/universe/weekly_refresh_log.json"]:
        if os.path.exists(extra):
            st = os.stat(extra)
            out[extra] = [st.st_mtime_ns, st.st_size]
    return out


def main():
    base = json.load(open(BASE))
    fails = []
    for script, budget in CASES:
        t0 = __import__("time").time()
        try:
            r = subprocess.run([sys.executable, script, "--help"], cwd=WORKSPACE,
                               capture_output=True, text=True, timeout=budget)
            el = __import__("time").time() - t0
            ok = (r.returncode == 0)
            head = (r.stdout or r.stderr or "").strip().splitlines()[:1]
            print(f"{'✅' if ok else '❌'} {script} --help: exit={r.returncode} {el:.1f}s | {head[0] if head else '(无输出)'}")
            if not ok:
                fails.append(f"{script}: exit={r.returncode}")
            if el > budget - 5:
                print(f"   ⚠️ 耗时 {el:.1f}s 接近预算 {budget}s — 可能真跑了")
        except subprocess.TimeoutExpired:
            print(f"❌ {script} --help: 超时 {budget}s → 该脚本忽略 --help 并真跑了")
            fails.append(f"{script}: 超时（忽略 --help）")
        except Exception as e:
            print(f"❌ {script} --help: 异常 {type(e).__name__}: {e}")
            fails.append(f"{script}: {e}")

    now = sig_now()
    changed = [p for p in set(base) | set(now)
               if base.get(p) != now.get(p)]
    print()
    if changed:
        print(f"❌ 指纹变化 {len(changed)} 个文件:")
        for p in sorted(changed)[:20]:
            print(f"   - {p}")
        fails.append(f"{len(changed)} 个生产文件指纹变化")
    else:
        print(f"✅ 零副作用：{len(now)} 个生产文件指纹全部未变")

    print()
    if fails:
        print(f"❌ {len(fails)} 项失败")
        for f in fails:
            print(f"   - {f}")
        return 1
    print("✅ 5 个消费方 --help 冒烟全部通过（零副作用）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
