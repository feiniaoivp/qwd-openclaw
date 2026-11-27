#!/usr/bin/env python3
"""lowopen 影子台账回补结算（判决日历轨道 3，11-17 到期 missed → 2026-11-28 回补开庭）。

口径 = 冻结原文（scripts/gap_tier_execution_test.py 单一来源，一字不改）：
  T = 信号日（台账键 "date|symbol"），位置 k
  gap      = open[k+1]/close[k]  - 1     隔夜跳空
  fwd5_oc  = close[k+5]/open[k+1]- 1     次日开盘进、T+5 收盘出（H=5）
  ex5_oc   = fwd5_oc - bm_oc(2026)       基准 = 2026-10-20 研究冻结的同年全样本均值
  分桶（判决边界按 10-20 结论 1 修订）: <-2% 警示区 / [-2,-1) 甜点 / [-1,0) / [0,+1) / [+1,+3) / >=+3%
  CI = iid bootstrap mean 95%（BOOT_N=3000, seed=42，n<20 不出 CI——与原脚本同规则）

判据（10-20 预注册）：甜点 [-2,-1) 复现正向；深低开 <-2% 复现警示（负向）。
回补 = 纯历史价格计算，无前视偏差（判据早于全部样本冻结）。
"""
import os
import sys
import json
import numpy as np

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from analysis.service import get_trading_days  # 交易日 SSOT

LEDGER_PATH = os.path.join(WORKSPACE, "data", "lowopen_shadow_ledger.json")
STOCK_DIR = os.path.join(WORKSPACE, "data", "stock_data")
STUDY_JSON = os.path.join(WORKSPACE, "analysis", "research", "2026-10-20_gap_tier_execution.json")
H = 5
BOOT_N, BOOT_SEED = 3000, 42
BM_2026 = {"fwd5_oc": None, "fwd5_cc": None}

BUCKETS = [("<-2%", lambda g: g < -0.02), ("[-2,-1%)", lambda g: -0.02 <= g < -0.01),
           ("[-1,0%)", lambda g: -0.01 <= g < 0), ("[0,+1%)", lambda g: 0 <= g < 0.01),
           ("[+1,+3%)", lambda g: 0.01 <= g < 0.03), (">=+3%", lambda g: g >= 0.03)]


def bucket_of(gap):
    for name, fn in BUCKETS:
        if fn(gap):
            return name
    return None


def boot_ci_mean(xs):
    """与 gap_tier_execution_test.boot_ci 同法：iid bootstrap mean 95% CI；n<20 → None。"""
    xs = [x for x in xs if x is not None]
    if len(xs) < 20:
        return None
    a = np.asarray(xs, dtype=float)
    rng = np.random.default_rng(BOOT_SEED)
    idx = rng.integers(0, len(a), size=(BOOT_N, len(a)))
    ms = a[idx].mean(axis=1)
    return [float(np.percentile(ms, 2.5)), float(np.percentile(ms, 97.5))]


def load_bars(code):
    """返回 (dates, opens, closes) 升序；无文件返回 None。"""
    path = os.path.join(STOCK_DIR, f"{code}.csv")
    if not os.path.exists(path):
        return None
    dates, opens, closes = [], [], []
    try:
        with open(path, encoding="utf-8") as f:
            rd = csv.DictReader(f)
            for r in rd:
                try:
                    dates.append(r["date"][:10])
                    opens.append(float(r["open"]))
                    closes.append(float(r["close"]))
                except (KeyError, ValueError, TypeError):
                    continue
    except Exception:
        return None
    return dates, opens, closes


import csv  # noqa: E402


def main():
    study = json.load(open(STUDY_JSON, encoding="utf-8"))
    BM_2026["fwd5_oc"] = float(study["baseline"]["fwd5_oc"]["2026"])
    BM_2026["fwd5_cc"] = float(study["baseline"]["fwd5_cc"]["2026"])
    print(f"冻结基准 2026: bm_oc={BM_2026['fwd5_oc']:+.4f} bm_cc={BM_2026['fwd5_cc']:+.4f}")

    ledger = json.load(open(LEDGER_PATH, encoding="utf-8"))
    tdays = get_trading_days("2026-09-01") or []
    tpos = {d: i for i, d in enumerate(tdays)}
    settled_n = pending_n = skip_n = 0
    for key, e in ledger.items():
        if not isinstance(e, dict) or e.get("settled"):
            if isinstance(e, dict) and e.get("settled"):
                settled_n += 1
            continue
        sym, d0 = e.get("symbol"), e.get("signal_date") or key.split("|")[0]
        bars = load_bars(sym)
        if not bars:
            skip_n += 1
            continue
        dates, opens, closes = bars
        if d0 not in dates:
            skip_n += 1
            continue
        k = dates.index(d0)
        if k + 1 >= len(dates) or k + H >= len(dates):
            pending_n += 1
            continue
        gap = opens[k + 1] / closes[k] - 1.0
        fwd5_oc = closes[k + H] / opens[k + 1] - 1.0
        fwd5_cc = closes[k + H] / closes[k] - 1.0
        e.update({"settled": True, "settle_date": dates[k + H],
                  "gap": round(gap, 6), "fwd5_oc": round(fwd5_oc, 6), "fwd5_cc": round(fwd5_cc, 6),
                  "ex5_oc": round(fwd5_oc - BM_2026["fwd5_oc"], 6),
                  "ex5_cc": round(fwd5_cc - BM_2026["fwd5_cc"], 6),
                  "bucket": bucket_of(gap)})
        settled_n += 1

    # 原子写回（.bak 先行）
    import shutil
    if os.path.exists(LEDGER_PATH):
        shutil.copy2(LEDGER_PATH, LEDGER_PATH + ".bak_pre_settle20261128")
    tmp = LEDGER_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=1)
    os.replace(tmp, LEDGER_PATH)

    # 分桶统计（仅已结算）
    by_bucket = {}
    for key, e in ledger.items():
        if isinstance(e, dict) and e.get("settled") and e.get("bucket"):
            by_bucket.setdefault(e["bucket"], []).append(e)
    print(f"\n结算 {settled_n} 条 | 待价 {pending_n} 条 | 跳过 {skip_n} 条")
    print(f"{'桶':10} {'n':>4} {'mean ex5_oc':>12} {'median':>9}  CI95(bootstrap mean, n>=20)")
    verdicts = {}
    for name, _fn in BUCKETS:
        rows = by_bucket.get(name) or []
        xs = [r["ex5_oc"] for r in rows]
        if not xs:
            print(f"{name:10} {0:>4}  —")
            continue
        mean = float(np.mean(xs))
        med = float(np.median(xs))
        ci = boot_ci_mean(xs)
        ci_s = f"[{ci[0]:+.2%}, {ci[1]:+.2%}]" if ci else "n<20 不适用"
        print(f"{name:10} {len(xs):>4} {mean:>+11.2%} {med:>+9.2%}  {ci_s}")
        verdicts[name] = {"n": len(xs), "mean_ex5_oc": mean, "median_ex5_oc": med, "ci": ci}
    # 判据裁决
    sweet = verdicts.get("[-2,-1%)")
    deep = verdicts.get("<-2%")
    v1 = ("✅ 复现" if sweet and sweet["mean_ex5_oc"] > 0 else "⛔ 未复现") if sweet else "（样本 0）"
    v2 = ("✅ 复现（负向警示成立）" if deep and deep["mean_ex5_oc"] < 0 else "⛔ 未复现") if deep else "（样本 0）"
    print(f"\n判据裁决（10-20 预注册）:")
    print(f"  甜点 [-2,-1%): {v1}" + (f" | mean ex5_oc {sweet['mean_ex5_oc']:+.2%}, n={sweet['n']}" if sweet else ""))
    print(f"  深低开 <-2%:   {v2}" + (f" | mean ex5_oc {deep['mean_ex5_oc']:+.2%}, n={deep['n']}" if deep else ""))
    out = {"as_of": "2026-11-28", "criteria": "10-20 预注册（gap_tier 口径, bm=2026 冻结年基准）",
           "settled_n": settled_n, "buckets": verdicts,
           "verdict": {"sweet_spot": v1, "deep_low": v2}}
    op = os.path.join(WORKSPACE, "data", "universe", "lowopen_verdict.json")
    with open(op, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"裁决落盘: {op}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
