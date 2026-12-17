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

# 🔴 2026-12-18 修正（缺口 B）：12-12 事故实际耗时分解 —— 脚本内部 4 段总预算
# 只有 2400s，但 cron 给的是 2700s；三次 run 全部**精确撞满 2700.0s** 被 SIGTERM，
# 说明真实耗时远超脚本预算（外层 exec 未收子进程 stdout，且子进程 timeout 被
# subprocess 吞掉后脚本继续跑）。2026-12-18 根因坐实：--refresh-basic 裸调
# baostock（无锁/无超时/无 EOF 守卫），与同刻 weekly-backtest-pipeline 并发时
# 被踢会话 → 服务端 EOF → baostock 库内 recv() 不检查 b'' → CPU 空转永不返回
# → subprocess.run 的 timeout 到期也杀不掉已陷入 C 层 recv 空转的进程。
#
# 修复分两层：
#   1) 代码层：universe_filter.fetch_all_market_basic 改走 bs_session 加固查询
#      + baostock_batch_lock；refresh_stock_data.py 补锁（缺口 A）。
#   2) 排程层：两个周六 06:00 job 同刻并发是结构性问题，需错峰（需用户 /approve）。
# 本层先加**并发快速失败**：任一段报"会话被占用"就立即结束全链，
# 不把剩余预算耗尽，避免再次出现"进程被杀但日志为空"的黑洞。
CONCURRENT_MARKERS = ("会话被占用", "会话被其他进程占用", "BlockingIOError", "baostock 批量拉取锁")


def run(cmd, timeout=3600, label=""):
    """跑子命令并显式捕获 timeout（不重试；四段串行预算固定 2400s，重试会把总时长推到 2700s cron 上限）。

    🔴 2026-12-18：子进程 stdout/stderr 改为**落盘到独立文件**再读尾部。
    原实现 capture_output=True 把子进程输出存在 PIPE 里：子进程被 kill 时
    pipe 里的数据会丢，且 4 段串行时 PIPE 缓冲持续增长（12-12 日志 0 字节的
    另一诱因）。改用临时文件后，即使段被 timeout 杀掉，已写出的部分也能落盘取证。
    """
    import tempfile
    out_file = os.path.join(tempfile.gettempdir(), f"uwr_{label}_{os.getpid()}.log")
    try:
        with open(out_file, "w", encoding="utf-8") as f:
            r = subprocess.run(cmd, shell=True, cwd=WORKSPACE, stdout=f, stderr=subprocess.STDOUT,
                               timeout=timeout)
        try:
            with open(out_file, encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception:
            content = ""
        print(f"[{label}] 完成 rc={r.returncode} (attempt 1/{timeout}s)", flush=True)
        return r.returncode, content[-2000:], ""
    except subprocess.TimeoutExpired:
        print(f"[{label}] 超时 >{timeout}s → 跳过本段，继续后续步骤", flush=True)
        try:
            with open(out_file, encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception:
            content = ""
        return 124, content[-2000:], f"timeout>{timeout}s"
    except Exception as e:
        print(f"[{label}] 异常 {type(e).__name__}: {str(e)[:200]}", flush=True)
        return 1, "", f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        try:
            os.unlink(out_file)
        except Exception as e:
            # 🔴 2026-12-18：原来 `except Exception: pass` 静默吞掉临时文件清理失败
            # （静默异常门禁报 HIGH）。清理失败不阻断主流程，但必须留可见痕迹。
            print(f"[{label}] 临时文件清理失败（不阻断）: {type(e).__name__}: {str(e)[:120]}", flush=True)


def _is_concurrent_conflict(text: str) -> bool:
    """判断子段输出是否属于"并发抢占 baostock 会话"（2026-12-18 缺口 B）。"""
    if not text:
        return False
    return any(m in text for m in CONCURRENT_MARKERS)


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
    # 🔴 2026-12-18 缺口 B：并发抢占 → 立即结束全链，不耗尽剩余预算。
    # 12-12 三次 run 均精确撞满 2700s（cron 上限）被杀，日志 0 字节 = 零取证。
    # 提前退出 + 明确 summary 落盘，保证失败可诊断、不会被误读成"无产出"。
    if _is_concurrent_conflict((out1 or "") + (err1 or "")):
        summary["steps"]["aborted"] = "concurrent_baostock_conflict_at_basic"
        summary["elapsed_s"] = round(time.time() - t_script, 1)
        _write_summary()
        print("🛑 检测到并发抢占 baostock 会话（basic 段），提前结束本次周更"
              "（等 weekly-backtest-pipeline 跑完后由 weekly-pipeline-resume 补跑）", flush=True)
        print("=====WEEKLY_REFRESH_DONE=====", flush=True)
        print(json.dumps(summary, ensure_ascii=False))
        return
    rc2, out2, err2 = run(f"{sys.executable} analysis/universe_filter.py --refresh-liq",
                          timeout=STEP_TIMEOUTS["liq"] // 2, label="refresh-liq")
    summary["steps"]["liq"] = f"rc={rc2}"
    if out2 or err2:
        print((out2 or "") + (err2 or ""), flush=True)
    if _is_concurrent_conflict((out2 or "") + (err2 or "")):
        summary["steps"]["aborted"] = "concurrent_baostock_conflict_at_liq"
        summary["elapsed_s"] = round(time.time() - t_script, 1)
        _write_summary()
        print("🛑 检测到并发抢占 baostock 会话（liq 段），提前结束本次周更", flush=True)
        print("=====WEEKLY_REFRESH_DONE=====", flush=True)
        print(json.dumps(summary, ensure_ascii=False))
        return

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
