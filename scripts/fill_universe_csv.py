#!/usr/bin/env python3
"""
L2 扫描池行情数据补拉 — 为 universe_filter L2 产出的 scan_universe 补齐日线 CSV
==============================================================================
数据源: baostock (qfq, 与 stock_data 现有口径一致)
增量: 已有 CSV 且最新日期 ≥ as_of 的跳过
产出: data/stock_data/{sym}.csv (date,open,high,low,close,volume,amount,turn)
运行: nohup python3 scripts/fill_universe_csv.py > logs/fill_universe_csv.log 2>&1 &
"""
#!/usr/bin/env python3
import os
import sys
import json
import time
from datetime import datetime, timedelta

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# 2026-12-12: baostock 挂死根治——必须走 analysis.bs_session（import 即装 EOF 空转守卫 +
# net_guard 超时 + 家宽物理口旁路）。此前裸 import baostock，18:40 首轮 50 只后即
# sock_recv 永久挂死（lsof 显示 CLOSE_WAIT，判据⑤ EOF 空转型）。
import analysis.bs_session as _bs_session  # noqa: F401

STOCK_DIR = os.path.join(WORKSPACE, "data", "stock_data")
L2_PATH = os.path.join(WORKSPACE, "data", "universe", "universe_core.json")
PROGRESS_PATH = os.path.join(WORKSPACE, "data", "universe", "fill_csv_progress.json")
START = (datetime.now() - timedelta(days=400)).strftime("%Y-%m-%d")


def _err_failed(err_code) -> bool:
    """2026-12-05(audit ②): 判定查询失败 = error_code 非空且非成功码 '0'。

    baostock 空行+err_code=='0' 常是真停牌/真空（resultset 错误码走 body，EOF/断连多抛异常
    而非返回非0码）；但空行+err_code 非 '0' 一定是查询失败。单独抽出来，避免调用处 and/or 混排。
    返回 True = 查询失败（非停牌）；False = 成功或空码（真空/停牌/未知，按成功保守处理，靠外层重试兑底）。
    """
    return err_code not in (None, "", "0")


def _last_trade_day(days_back=1):
    d = datetime.now() - timedelta(days=days_back)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.strftime("%Y-%m-%d")


def _to_bs_code(sym: str) -> str:
    """6 位裸码 → baostock 前缀码（沪 sh / 深 sz / 北 bj）。"""
    if sym.startswith(("6", "9")):
        return f"sh.{sym}"
    if sym.startswith(("0", "3")):
        return f"sz.{sym}"
    if sym.startswith(("4", "8")):
        return f"bj.{sym}"
    raise ValueError(f"无法推断交易所前缀: {sym}")


def _bs_login_with_retry(max_attempts: int = 3):
    """2026-12-12: 改走 bs_session.ensure_login（单例会话 + 黑名单退避 + 物理口旁路）。
    退避期内 ensure_login 直接返回 False（不发起必然失败的登录），此处快速失败而非硬熬。"""
    for i in range(max_attempts):
        try:
            if _bs_session.ensure_login():
                return True
        except Exception as e:
            print(f"  ⚠️ bs_session 登录异常: {type(e).__name__}: {str(e)[:120]}", flush=True)
        time.sleep(5 * (i + 1))
    raise RuntimeError(
        f"baostock 登录失败（bs_session，{max_attempts} 次）：{_bs_session.get_session_status()}")


def main(stale_only: bool = False, as_of: str = None):
    import time
    import baostock as bs
    import pandas as pd

    l2 = json.load(open(L2_PATH, encoding="utf-8")) if os.path.exists(L2_PATH) else None
    if not l2:
        print("❌ universe_core.json 缺失，先跑 universe_filter --l1 --l2")
        return
    symbols = l2["scan_universe"]
    names = l2.get("names", {})
    as_of = as_of or l2["as_of"]  # 2026-12-05(audit ⑤): --as-of 可覆盖 l2.as_of（补数/回填场景）
    progress = json.load(open(PROGRESS_PATH, encoding="utf-8")) if os.path.exists(PROGRESS_PATH) else {"done": {}, "failed": {}}
    done, failed = progress.get("done", {}), progress.get("failed", {})

    # 2026-11-11 修复：过期既有文件改「增量追加」而非整档重建。
    # 事故背景：11-09 21:2x 本脚本把 1763 只 CSV（含 36 关注池 2020+ 全历史）整档截成 400 天窗口，
    # 且 os.replace 轮换会覆盖 .pre-universe.bak（唯一全历史副本）→ 备份只增不毁。
    todo = []  # (sym, mode): rebuild=新建/存根重建 | append=既有文件增量追加
    # 2026-12-05(audit ⑤): --stale-only 的新鲜度目标 = 最近交易日（如周末/周一上午，数据到周五即 fresh，
    # 不应因 as_of=流水线构建日(12-05) > 数据末日(12-04) 而把已 fresh 的票误当滞后重拉）。
    _fresh_target = _last_trade_day() if stale_only else as_of
    for sym in symbols:
        fp = os.path.join(STOCK_DIR, f"{sym}.csv")
        mode = "rebuild"
        if os.path.exists(fp):
            try:
                df = pd.read_csv(fp)
                last = str(df["date"].iloc[-1])[:10] if "date" in df.columns and len(df) else ""
                if last >= _fresh_target and len(df) > 100:
                    continue
                if last and len(df) > 100:
                    mode = "append"
            except Exception:
                pass
        todo.append((sym, mode))
    n_app = sum(1 for _, m in todo if m == "append")
    print(f"待补拉: {len(todo)}/{len(symbols)} 只 (as_of={as_of}；追加 {n_app} / 重建 {len(todo) - n_app})")

    _bs_login_with_retry()
    os.makedirs(STOCK_DIR, exist_ok=True)
    t0 = time.time()
    n_since_login = 0

    def _pull(sym, bs, start):
        # 🔴 2026-12-18 修复：原先裸调 bs.query_history_k_data_plus —— 绕过 bs_session 的
        # EOF 空转守卫 / net_guard 超时 / 会话死亡自愈三道防线（12-04 挂死同族根因）。
        # 改为走 bs_session.query_history_k_data_plus_retry（自带超时+重登+会话死亡自愈）。
        # bj. 前缀支持（北交所）——原硬编码只认 6/0 系，8/4 系会拼错代码。
        bs_code = _to_bs_code(sym)
        rs = _bs_session.query_history_k_data_plus_retry(
            bs_code, "date,open,high,low,close,volume,amount,turn",
            start_date=start, end_date=as_of, frequency="d", adjustflag="2")
        if rs is None:
            return [], "NETWORK_FAIL", "查询返回 None（重试耗尽）"
        rows = []
        while rs.error_code == "0" and rs.next():
            rows.append(rs.get_row_data())
        # 2026-12-05: 返回错误码供上层区分「真空(停牌)」vs「查询失败」——
        # append 模式曾把 error_code!=0 一律当 0 行记 append-noop（假成功），CSV 静默滞后。
        return rows, rs.error_code, rs.error_msg

    # 跨进程排他锁（2026-12-12 深究）：baostock 单账号/出口只允许一个活跃会话，
    # 两个拉取进程并行会互相踢线（A 踢 B → B 重登又踢 A → 集体「用户未登录」）。
    # 抢不到锁 = 另一进程正占着会话 → 快速失败退出本轮，绝不重试/排队。
    with _bs_session.baostock_batch_lock():
        try:
            for i, (sym, mode) in enumerate(todo):
                try:
                    fp = os.path.join(STOCK_DIR, f"{sym}.csv")
                    exist_df = None
                    if mode == "append":
                        exist_df = pd.read_csv(fp)
                        exist_df.columns = [str(c).lower().strip() for c in exist_df.columns]
                        _last = str(exist_df["date"].iloc[-1])[:10]
                        start = (pd.Timestamp(_last) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                    else:
                        start = START
                    rows, err_code, err_msg = _pull(sym, bs, start)
                    # 2026-12-05(audit ②): 空行 + 查询失败码(非空非'0') → 等 2s 重试一次。
                    # 真停牌 = 空行 + err_code=='0'(或空码)，不会进重试。EOF/断连多抛异常走外层 except。
                    if not rows and _err_failed(err_code):
                        time.sleep(2)
                        rows, err_code, err_msg = _pull(sym, bs, start)
                    if mode == "rebuild" and len(rows) < 100:  # 疑似限流: 等 2s 重试一次（仅重建模式；追加模式预期行数少）
                        time.sleep(2)
                        rows, err_code, err_msg = _pull(sym, bs, start)
                    if mode == "rebuild" and len(rows) < 100:
                        failed[sym] = f"rows={len(rows)}"
                    else:
                        df = pd.DataFrame(rows, columns=["date", "open", "high", "low", "close", "volume", "amount", "turn"])
                        for c in df.columns[1:]:
                            df[c] = pd.to_numeric(df[c], errors="coerce")
                        df = df.dropna(subset=["close"])
                        if mode == "append":
                            if df.empty and not _err_failed(err_code):  # 真空：区间无新行情（停牌等），零写入记成功
                                done[sym] = {"rows": 0, "mode": "append-noop", "at": datetime.now().isoformat()}
                                failed.pop(sym, None)
                            elif df.empty:  # 2026-12-05(audit ②): 查询失败被当停牌 → 显式 failed（下次 run 重试），禁假成功
                                failed[sym] = f"append查询失败 err={err_code}:{str(err_msg)[:60]}"
                            else:
                                df = df[[c for c in exist_df.columns if c in df.columns]]  # 列对齐既有文件 schema（6/8/9 列互不污染）
                                merged = pd.concat([exist_df, df], ignore_index=True)
                                merged = merged.drop_duplicates(subset=["date"], keep="last").sort_values("date")
                                tmp = fp + ".tmp"
                                merged.to_csv(tmp, index=False)
                                os.replace(tmp, fp)
                                done[sym] = {"rows": len(df), "mode": "append", "total": len(merged), "at": datetime.now().isoformat()}
                                failed.pop(sym, None)
                        elif len(df) >= 100:
                            if os.path.exists(fp):
                                bak = fp + ".pre-universe.bak"
                                if not os.path.exists(bak):  # 备份只增不毁：绝不覆盖既有全历史备份
                                    os.replace(fp, bak)
                            df.to_csv(fp, index=False)
                            done[sym] = {"rows": len(df), "mode": "rebuild", "at": datetime.now().isoformat()}
                            failed.pop(sym, None)
                        else:
                            failed[sym] = f"有效行不足 {len(df)}"
                except Exception as e:
                    failed[sym] = str(e)[:80]
                n_since_login += 1
                if n_since_login >= 300:  # 周期重登防限流（bs_session 内部管 TTL/重登）
                    _bs_login_with_retry()
                    n_since_login = 0
                    print(f"  🔄 会话重登 @ {i+1}", flush=True)
                time.sleep(0.15)  # 防限流间隔（baostock 高频查询~200次后静默返空）
                if (i + 1) % 50 == 0:
                    el = time.time() - t0
                    print(f"进度 {i+1}/{len(todo)} | 成功 {len(done)} 失败 {len(failed)} | {el:.0f}s")
                    json.dump({"done": done, "failed": failed}, open(PROGRESS_PATH, "w", encoding="utf-8"), ensure_ascii=False)
        finally:
            # 2026-12-12: 不再手动 bs.logout()——会话归 bs_session 单例管理（atexit 统一登出），
            # 手动登出会把共享会话顶掉，后续脚本拿到的 rs 直接报「用户未登录」。
            json.dump({"done": done, "failed": failed}, open(PROGRESS_PATH, "w", encoding="utf-8"), ensure_ascii=False)
        print(f"✅ 补拉完成: 成功 {len(done)} 失败 {len(failed)} | 耗时 {time.time()-t0:.0f}s")
        if failed:
            print("失败样例:", dict(list(failed.items())[:10]))


if __name__ == "__main__":
    import argparse
    _ap = argparse.ArgumentParser(description="L2 扫描池行情数据补拉 (fill_universe_csv)")
    _ap.add_argument("--stale-only", action="store_true",
                     help="只补内容滞后(已存在CSV且last<as_of)或缺失的票；已 fresh 的票不重拉（补数场景提速，避免长跑中途 session 被顶）")
    _ap.add_argument("--as-of", default=None,
                     help="覆盖 universe_core.json 的 as_of 截止日期(YYYY-MM-DD)；默认用 l2.as_of")
    _args, _ = _ap.parse_known_args()
    main(stale_only=_args.stale_only, as_of=_args.as_of)
