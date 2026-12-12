#!/usr/bin/env python3
"""
Universe 周更 — 指数成分+流动性+CSV 全量刷新（每周六 06:00 cron）
=================================================================
步骤: 1) 重拉4大指数成分股  2) 增量刷流动性  3) L1/L2 重建  4) CSV 补拉
产出: data/index_constituents/*.json + universe_l1/l2.json + stock_data/*.csv
"""
import os
import sys
import json
import signal
import subprocess
import time
from datetime import datetime

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

IDX_DIR = os.path.join(WORKSPACE, "data", "index_constituents")
INDICES = [("000300", "hs300"), ("000905", "zz500"), ("000852", "zz1000"), ("000016", "sz50")]
summary = {"date": datetime.now().strftime("%Y-%m-%d %H:%M"), "steps": {}}

# 子进程超时统一预算（2026-12-12）：
# 全链 4 段串行，脚本自身总预算必须 **严格小于** cron timeoutSeconds(2700s)，
# 否则任一子段卡住都会让整个脚本被 cron SIGTERM，日志 0 字节、退出码丢失（12-12 consec=4 事故）。
# 分配：liq 1200 + l1l2 300 + csv 900 = 2400s，留 ~300s 余量给登录/IO。
STEP_TIMEOUTS = {"liq": 1200, "l1l2": 300, "csv": 900}


def run(cmd, timeout=3600, label=""):
    """跑子命令并显式捕获 timeout（不重试；四段串行预算固定 2400s，重试会把总时长推到 2700s cron 上限）。"""
    for attempt in (1,):
        try:
            r = subprocess.run(cmd, shell=True, cwd=WORKSPACE, capture_output=True, text=True, timeout=timeout)
            print(f"[{label}] 完成 rc={r.returncode} (attempt {attempt}/{timeout}s)", flush=True)
            return r.returncode, (r.stdout or "")[-800:], (r.stderr or "")[-400:]
        except subprocess.TimeoutExpired:
            print(f"[{label}] 超时 >{timeout}s → 跳过本段，继续后续步骤", flush=True)
            return 124, "", f"timeout>{timeout}s"
        except Exception as e:
            print(f"[{label}] 异常 {type(e).__name__}: {str(e)[:200]}", flush=True)
            return 1, "", f"{type(e).__name__}: {str(e)[:200]}"


def _write_summary():
    try:
        path = os.path.join(WORKSPACE, "data", "universe", "weekly_refresh_log.json")
        if os.path.exists(path):
            import shutil
            shutil.copy2(path, path + ".bak")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[summary] 写盘失败（不阻断）: {e}", flush=True)


def main():
    t_script = time.time()
    # 1) 指数成分重拉（中证官网，月度变动足够）
    # 2026-12-12 修复：单指数 SIGALRM 硬超时（间歇性 hang 不再卡死整脚本）
    ok_n = 0
    for code, name in INDICES:
        ok, err = fetch_index(code, name)
        if ok:
            ok_n += 1
            print(f"  指数 {name}({code}): OK", flush=True)
        else:
            summary["steps"][f"idx_{name}"] = f"error:{err}"
            print(f"  ⚠️ 指数 {name}({code}): 失败 - {err}", flush=True)
    summary["steps"]["indices"] = f"{ok_n}/4"
    print(f"✅ 指数成分刷新: {ok_n}/4 ({time.time()-t_script:.1f}s)", flush=True)

    # 2) 全市场名单 + 流动性增量（baostock，含登录重试/限流间隔，~20min）
    #    2026-12-12：把 refresh-basic 与 refresh-liq 拆开单独跑，任一段超时/失败不拖死另一段。
    rc1, out1, err1 = run(f"{sys.executable} analysis/universe_filter.py --refresh-basic",
                          timeout=STEP_TIMEOUTS["liq"] // 2, label="refresh-basic")
    summary["steps"]["basic"] = f"rc={rc1}"
    if out1 or err1:
        print((out1 or "") + (err1 or ""), flush=True)
    rc2, out2, err2 = run(f"{sys.executable} analysis/universe_filter.py --refresh-liq",
                          timeout=STEP_TIMEOUTS["liq"] // 2, label="refresh-liq")
    summary["steps"]["liq"] = f"rc={rc2}"
    if out2 or err2:
        print((out2 or "") + (err2 or ""), flush=True)

    # 3) L1/L2 重建
    rc3, out3, err3 = run(f"{sys.executable} analysis/universe_filter.py --l1 && "
                          f"{sys.executable} analysis/universe_filter.py --l2",
                          timeout=STEP_TIMEOUTS["l1l2"], label="l1l2")
    summary["steps"]["l1l2"] = f"rc={rc3}"
    if out3 or err3:
        print((out3 or "") + (err3 or ""), flush=True)

    # 4) CSV 增量补拉（新入池的票）——--stale-only 大幅缩短：只补 content-lag 的票
    rc4, out4, err4 = run(f"{sys.executable} scripts/fill_universe_csv.py --stale-only",
                          timeout=STEP_TIMEOUTS["csv"], label="csv_fill")
    summary["steps"]["csv_fill"] = f"rc={rc4}"
    if out4 or err4:
        print((out4 or "") + (err4 or ""), flush=True)

    summary["elapsed_s"] = round(time.time() - t_script, 1)
    _write_summary()
    print("=====WEEKLY_REFRESH_DONE=====", flush=True)
    print(json.dumps(summary, ensure_ascii=False))


# --- 2026-12-12 修复：akshare 指数拉取间歇性挂死（000852 实测 hang>120s）---
# 网络调用超时铁律：被循环调用的网络取数必须在函数体内自带硬看门狗(SIGALRM)，
# 挂死跳过并记 error，不卡死整个循环 → 日志不再 0 字节、不整脚本 SIGTERM。
class _IndexFetchTimeout(Exception):
    pass

def _sig_alarm(signum, frame):
    raise _IndexFetchTimeout(f"akshare index_stock_cons_csindex 挂死 >{INDEX_FETCH_TIMEOUT}s")

INDEX_FETCH_TIMEOUT = 60  # 单指数拉取硬超时（秒）

def fetch_index(code, name):
    import akshare as ak
    old = signal.signal(signal.SIGALRM, _sig_alarm)
    try:
        signal.alarm(INDEX_FETCH_TIMEOUT)
        df = ak.index_stock_cons_csindex(code)
        syms = df["成分券代码"].astype(str).str.zfill(6).tolist()
        names = dict(zip(df["成分券代码"].astype(str).str.zfill(6), df["成分券名称"]))
        out = {"fetched_at": summary["date"], "index_code": code,
               "count": len(syms), "symbols": syms, "names": names}
        with open(os.path.join(IDX_DIR, f"{name}.json"), "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
        return True, None
    except _IndexFetchTimeout as e:
        return False, str(e)
    except Exception as e:
        return False, str(e)[:60]
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


if __name__ == "__main__":
    main()
