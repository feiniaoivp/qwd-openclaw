#!/usr/bin/env python3
"""基准池 CSV 增量刷新器（数据债修复 2026-10-18）。

背景:
- 基准池（analysis/data_paths.py → BASELINE_STOCK_DATA_DIR）是 alpha_beta_attr.py 等权基准池的数据源（54 只），
  由一次性脚本 fill_missing_stock_csv.py 创建（end_date 冻结在 2026-09-27），
  之后无任何刷新方 → 2026-10-18 实测 54/54 全部陈旧（最新 10-08，最旧 07-09）。
- 本脚本提供增量刷新：已有 CSV 从最后日期+1 追加；SSOT 关注池缺票从 2025-06-30 全量补建。

设计:
- 关注池 SSOT: analysis.fib_extension_scan.WATCHLIST（36 只），禁止硬编码清单
- 幂等: baostock 无新行即跳过写盘（不依赖交易日历）
- 追加行 outstanding_share=0.0（与既有约定一致；基准池只用 close）
- 前复权口径与存量一致（adjustflag=2）；除权后历史因子漂移接受（基准用途）
- 900925 B股 baostock 无数据，已知跳过
接入: 周六 weekly_full_pipeline 步骤 0m（非阻断，失败仅告警）
"""
import os
import sys
import glob
import argparse
import logging

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd

# 路径 SSOT（2026-12-18）：基准池目录不再硬编码
from analysis.data_paths import BASELINE_STOCK_DATA_DIR as STOCK_DATA
FULL_START = "2025-06-30"
OUT_COLS = ["date", "open", "high", "low", "close", "volume", "amount", "outstanding_share", "turnover"]
BS_COLS = ["date", "open", "high", "low", "close", "volume", "amount", "turn", "tradestatus"]  # baostock 字段名是 turn，落盘时重命名为 turnover

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
log = logging.getLogger("refresh_stock_data")


def bs_code(sym: str) -> str:
    """6/9 -> sh.；0/3 -> sz.；4/8 -> bj.（北交所，原实现会拼错成 sz.）"""
    if sym.startswith(("6", "9")):
        return f"sh.{sym}"
    if sym.startswith(("0", "3")):
        return f"sz.{sym}"
    if sym.startswith(("4", "8")):
        return f"bj.{sym}"
    raise ValueError(f"无法推断交易所前缀: {sym}")


def _atomic_to_csv(df, path: str) -> None:
    """原子写 CSV（2026-12-18 新增）。

    原因：原先直接 `df.to_csv(path)` → 进程中途被杀（SIGTERM/崩溃）会留下
    **半截 CSV**（表头完整、尾部缺行），消费方读到的是一个"看起来正常"的
    截断文件 → 静默数据损坏，且很难归因。

    做法：同目录写临时文件 → flush + fsync → os.replace 原子替换。
    os.replace 在同一文件系统上是原子的，读者只会看到旧版或新版，不会看到半截。
    """
    import tempfile
    d = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".refresh_tmp_", suffix=".csv", dir=d)
    try:
        with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
            df.to_csv(f, index=True, index_label="")
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
        tmp = None
    finally:
        if tmp and os.path.exists(tmp):
            try:
                os.unlink(tmp)
            except OSError as exc:
                log.warning("⚠️ 临时文件清理失败 %s: %s", tmp, exc)


def fetch_bs(bs, sym: str, start: str, end: str):
    """走 analysis.bs_session 的加固查询（EOF 空转守卫 + net_guard 超时 + 会话死亡自愈）。

    2026-12-18 修正：原为裸调 bs.query_history_k_data_plus，绕过三道防线
    （12-04 EOF 空转挂死同族根因）。裸调时 bs 参数仅用于兼容旧调用签名。
    """
    from analysis import bs_session
    rs = bs_session.query_history_k_data_plus_retry(
        bs_code(sym), ",".join(BS_COLS),
        start_date=start, end_date=end, frequency="d", adjustflag="2",
    )
    if rs is None:
        raise RuntimeError(f"baostock {sym}: 查询返回 None（重试耗尽）")
    rows = []
    while rs.error_code == "0" and rs.next():
        rows.append(rs.get_row_data())
    if rs.error_code != "0":
        raise RuntimeError(f"baostock {sym}: {rs.error_msg}")
    if not rows:
        return None
    df = pd.DataFrame(rows, columns=BS_COLS).rename(columns={"turn": "turnover"})
    df = df[df["tradestatus"] == "1"].copy()
    for c in ["open", "high", "low", "close", "volume", "amount", "turnover"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["close"]).reset_index(drop=True)


def to_out(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["outstanding_share"] = 0.0
    return out[OUT_COLS]


def main(argv=None):
    # 2026-12-18 新增 argparse：本脚本原先**无参数解析**，`--help` 会被忽略
    # 而直接跑生产刷新（实测冒烟时误触发，真实改写了基准池 CSV）。
    # 现提供 --help / --dry-run（只盘点不写盘）。
    ap = argparse.ArgumentParser(
        description="基准池 CSV 增量刷新器（路径 SSOT: analysis/data_paths.BASELINE_STOCK_DATA_DIR）")
    ap.add_argument("--dry-run", action="store_true",
                    help="只盘点待刷新的标的并打印，不写盘、不登录 baostock")
    args = ap.parse_args(argv)

    from analysis.fib_extension_scan import WATCHLIST

    if args.dry_run:
        from analysis.data_paths import find_stock_csv
        todo, skip = [], []
        for sym in sorted(WATCHLIST):
            p = find_stock_csv(sym)
            (todo if p else skip).append((sym, p))
        print(f"[dry-run] 关注池 {len(WATCHLIST)} 只: 有 CSV {len(todo)} 只 / 需补建 {len(skip)} 只")
        for sym, p in skip:
            print(f"  需补建 {sym}（两湖均无）")
        return 0

    # bs_session 仅在真正需要拉数时才 import：其模块级会安装 socket patch，
    # --dry-run/--help 路径不应触发任何 baostock 相关副作用。
    from analysis import bs_session

    # 🔴 2026-12-18 修复（缺口 A，顺序修正）：**必须先抢锁再登录**。
    # 原顺序（ensure_login → 抢锁）会让"抢不到锁"的进程**先把正在干活的另一个
    # 进程的会话踢掉**（baostock 单账号，后登录者踢先登录者）——这正是 12-12
    # universe-weekly-refresh 挂死 2700s 的同族机制：失败者自己制造了冲突。
    # 正确顺序：flock 排他 → 登录 → 拉数；抢不到锁直接退出，不碰会话。
    lock_ctx = bs_session.baostock_batch_lock()
    try:
        lock_ctx.__enter__()
    except BlockingIOError as e:
        log.error("baostock 会话被其他进程占用，未刷新基准池: %s", e)
        print(f"❌ baostock 会话被其他进程占用，未刷新基准池: {e}")
        return 2

    try:
        if not bs_session.ensure_login():
            log.error("baostock 登录失败（ensure_login 返回 False）")
            return 1
    except Exception as e:
        log.error("baostock 登录异常: %s", e)
        return 1

    os.makedirs(STOCK_DATA, exist_ok=True)
    existing = sorted(glob.glob(os.path.join(STOCK_DATA, "*.csv")))
    by_sym = {}
    for p in existing:
        by_sym.setdefault(os.path.basename(p).split("_")[0], []).append(p)
    todo, dup_skipped = [], []
    for sym, paths in sorted(by_sym.items()):
        if len(paths) > 1:
            # 去重：优先无空格规范名（基准池等权双计会失真）
            paths = sorted(paths, key=lambda p: (" " in os.path.basename(p), -os.path.getsize(p)))
            for stray in paths[1:]:
                dup_skipped.append(stray)
                log.warning("⏭️ 重复文件跳过（待用户确认删除）: %s", os.path.basename(stray))
        p = paths[0]
        try:
            old = pd.read_csv(p)
            first = str(old["date"].iloc[0])[:10]
            last = str(old["date"].iloc[-1])[:10]
            std = {"date", "open", "high", "low", "close", "volume", "amount", "outstanding_share", "turnover"} <= set(old.columns)
            # 桩文件自愈：正常日线 CSV 不可能 <30 行；<30 视为损坏/截断，全量重建
            stub = std and len(old) < 30
        except Exception as e:
            log.warning("读取失败 %s: %s", p, e)
            continue
        rebuild = (not std) or stub
        rebuild_start = FULL_START if stub else first
        if stub:
            log.warning("🩹 %s 仅 %d 行（截断/损坏），将全量重建", os.path.basename(p), len(old))
        # 非标准格式（旧精简 6 列）→ 全量重建迁移为标准格式，保留原起始日期
        todo.append((sym, None, p, rebuild_start if rebuild else last, rebuild))
    for sym, name in WATCHLIST.items():
        if sym not in by_sym:
            todo.append((sym, name, os.path.join(STOCK_DATA, f"{sym}_{name}.csv"), FULL_START, False))

    ok, skip, fail = 0, 0, []
    today = pd.Timestamp.now().strftime("%Y-%m-%d")
    try:
        for sym, name, path, start, rebuild in todo:
            if sym == "900925":
                log.info("⏭️ %s 机电B股: baostock 无数据（已知限制），跳过", sym)
                skip += 1
                continue
            try:
                new = fetch_bs(None, sym, start, today)
                if new is None or new.empty:
                    skip += 1
                    continue
                if name is None and not rebuild:
                    # 增量追加（baostock 含 start 当日，过滤重叠）
                    old = pd.read_csv(path)
                    last = str(old["date"].iloc[-1])[:10]
                    new = new[new["date"] > last]
                    if new.empty:
                        skip += 1
                        continue
                    add = to_out(new)
                    merged = pd.concat([old[OUT_COLS], add], ignore_index=True)
                    _atomic_to_csv(merged, path)
                    log.info("✅ %s: +%d 行 (→%s)", os.path.basename(path), len(add), add["date"].iloc[-1])
                else:
                    # 全量重建（缺票补建 / 旧格式迁移 / 桩文件自愈）
                    # 防倒退检查：重建结果不得明显少于现有行数（除非现有本身就是桩）
                    try:
                        old_n = len(pd.read_csv(path))
                    except Exception:
                        old_n = 0
                    if old_n >= 30 and len(new) < old_n:
                        fail.append((sym, f"重建行数倒退 {len(new)}<{old_n}，拒绝写盘"))
                        log.warning("🛑 %s: %s", sym, fail[-1][1])
                        continue
                    import shutil
                    shutil.copy2(path, path + ".bak_refresh")
                    _atomic_to_csv(to_out(new), path)
                    log.info("🆕 %s: %d 行 (%s，起 %s)", os.path.basename(path), len(new), "重建" if rebuild else "SSOT 补建", start)
                ok += 1
            except Exception as e:
                fail.append((sym, str(e)))
                log.warning("❌ %s: %s", sym, e)
    finally:
        try:
            lock_ctx.__exit__(None, None, None)
        except Exception as e:
            # 🔴 2026-12-18：原来 `except Exception: pass` 静默吞掉锁释放失败
            # （静默异常门禁报 HIGH）。锁释放失败可能导致后续进程误判“会话被占用”，必须留痕。
            log.warning("⚠️ baostock 批量锁释放失败（可能影响后续拉取进程）: %s: %s", type(e).__name__, e)

    print(f"\n刷新完成: 更新/补建 {ok} | 已最新/跳过 {skip} | 失败 {len(fail)} (共 {len(todo)})")
    if dup_skipped:
        print("重复文件（待用户确认删除）:")
        for p in dup_skipped:
            print("  ", p)
    if fail:
        for sym, msg in fail:
            print(f"  失败 {sym}: {msg}")
    return 0 if not fail else 1


if __name__ == "__main__":
    sys.exit(main())
