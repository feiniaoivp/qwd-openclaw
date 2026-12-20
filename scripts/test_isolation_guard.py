import os, re, sys, json
import sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from analysis.safe_write import backup_atomic_write

WS = "/Users/duguke/.openclaw/workspace"
SIDE_EFFECT = ("execute_trade", "append_trade", "append_equity_snapshot", "save_state")
# 生产路径符号：模块常量（import 时定值）与函数内 WORKSPACE 派生路径
PATHS = {
    "pc": ["STATE_FILE", "TRADES_FILE", "EQUITY_FILE", "WORKSPACE"],
    "ae": ["INTENTS_DIR", "PLAN_CONFLICTS_DIR", "REGIME_T1_PATH", "WORKSPACE"],
}
def _uses_tempdir(src):
    return "mkdtemp" in src


BASELINE_FILE = os.path.join(WS, "data", "test_isolation_baseline.json")


def load_baseline():
    if os.path.exists(BASELINE_FILE):
        try:
            return json.load(open(BASELINE_FILE))
        except (OSError, ValueError):
            pass
    return []


def scan(fp):
    src = open(fp, encoding="utf-8").read()
    if "portfolio_core" not in src:
        return []
    if "ISOLATION_GUARD_OK" in src:
        return []
    if not any(re.search(rf"\b{s}\s*\(", src) for s in SIDE_EFFECT):
        return []
    probs = []
    for mod, names in PATHS.items():
        for n in names:
            # 该符号在源码中被当作生产路径使用（出现于 os.path.join 的模块前缀或写盘）
            if not re.search(rf"\b{mod}\.{n}\b", src):
                continue
            if not re.search(rf"\b{mod}\.{n}\s*=", src):
                probs.append(f"{mod}.{n} 未重定向")
    if _uses_tempdir(src) and "dir=os.path.join(WORKSPACE" not in src and "dir=_SANDBOX_ROOT" not in src:
        probs.append("临时目录未指定 dir= 工作区内路径（TMPDIR 跨设备 msync 失败会把写入打回生产）")
    if not _uses_tempdir(src) and "mkdtemp" in src:
        probs.append("mkdtemp 引用无法解析（人工核对）")
    return probs

def main():
    if "--baseline" in sys.argv:
        cur = []
        for d in ("scripts", "analysis/research", "tests"):
            p = os.path.join(WS, d)
            if os.path.isdir(p):
                for f in os.listdir(p):
                    if f.endswith(".py") and scan(os.path.join(p, f)):
                        cur.append(os.path.relpath(os.path.join(p, f), WS))
        os.makedirs(os.path.dirname(BASELINE_FILE), exist_ok=True)
        backup_atomic_write(BASELINE_FILE, sorted(cur), ensure_ascii=True)
        print(f"📌 基线已重建（{len(cur)} 个存量）: {sorted(cur)}")
        return 0
    files = []
    for d in ("scripts", "analysis/research", "tests"):
        p = os.path.join(WS, d)
        if os.path.isdir(p):
            for f in os.listdir(p):
                if f.endswith(".py"):
                    files.append(os.path.join(p, f))
    baseline = set(load_baseline())
    bad = 0
    for f in sorted(files):
        probs = scan(f)
        if not probs:
            continue
        rel = os.path.relpath(f, WS)
        if rel in baseline:
            print(f"⚠️ 存量豁免 {rel}: " + "; ".join(probs))
            continue
        bad += 1
        print(f"🔴 新增违规 {rel}: " + "; ".join(probs))
    if bad:
        print(f"❌ {bad} 个测试脚本隔离不全（production isolation guard）")
        return 1
    print(f"✅ 隔离检查通过（{len(files)} 个脚本）")
    return 0

if __name__ == "__main__":
    sys.exit(main())
