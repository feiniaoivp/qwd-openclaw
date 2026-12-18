#!/usr/bin/env python3
"""
数据湖每日增量更新脚本
======================
每日更新关注股的数据湖 (data/universe/daily/)
关注池从 analysis.fib_extension_scan.WATCHLIST 派生（SSOT，2026-12-18 收敛，原 W36 硬编码 36 只漏 300470）
仅拉取最新交易日的数据，追加到现有 CSV
用法: python3 scripts/update_data_lake_incremental.py [--force]
"""
import os
import sys
import time
from datetime import date, datetime, timedelta

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import pandas as pd

# 网络兜底
try:
    from analysis.net_guard import install_default_timeout
    install_default_timeout(20)
except Exception:
    pass

from analysis import bs_session
from analysis.service import is_trading_day

# 关注股清单 + 前缀映射
# 🔴 2026-12-18 SSOT 收敛：原 W36 硬编码 36 只，2026-12-17 新增第 37 只 300470（中密控股）
# 时漏改 → 该票在两个数据湖里都没有文件，新鲜度守卫报红。
# 铁律：关注池以 analysis/fib_extension_scan.WATCHLIST 为唯一事实来源，禁止硬编码清单。
def _bs_prefixed(sym: str) -> str:
    """6 位裸码 → baostock 前缀码（沪 sh / 深 sz / 北 bj）。"""
    if sym.startswith(("6", "9")):
        return f"sh.{sym}"
    if sym.startswith(("0", "3")):
        return f"sz.{sym}"
    if sym.startswith(("4", "8")):
        return f"bj.{sym}"
    raise ValueError(f"无法推断交易所前缀: {sym}")

from analysis.fib_extension_scan import WATCHLIST as _WATCHLIST_SSOT

W36 = {sym: _bs_prefixed(sym) for sym in _WATCHLIST_SSOT}
W36_NAME = dict(_WATCHLIST_SSOT)

DAILY_DIR = os.path.join(WORKSPACE, "data", "universe", "daily")

def get_latest_trading_day():
    """获取最近交易日（若今天是交易日且已收盘，返回今天；否则返回最近交易日）"""
    today = date.today()
    if is_trading_day(today.isoformat()):
        # 简化：假设 15:30 后已收盘
        if datetime.now().hour >= 15:
            return today.isoformat()
    # 向前找最近交易日
    d = today - timedelta(days=1)
    for _ in range(10):
        if is_trading_day(d.isoformat()):
            return d.isoformat()
        d -= timedelta(days=1)
    return (today - timedelta(days=1)).isoformat()


def update_one_stock(code: str, sym: str, force: bool = False,
                     target_date: str = None) -> tuple[bool, str]:
    """更新单只股票，返回 (是否更新, 信息)。target_date 由 main() 算一次传入——
    2026-12-06: 原每股票内调 get_latest_trading_day→is_trading_day→新浪日历 HTTPS，
    该调用会在 TLS read 黑洞（12-06 sample 坐实，在 alarm 装载之前，840 次日历请求也浪费）。
    外层 120s 整体 alarm 兜底覆盖 ensure_login/query/行迭代（内层另有 45s 交互看门狗）。"""
    # alarm 全程兜底（含兜底的日历调用）
    import signal as _sig0
    def _on_alarm0(signum, frame):
        raise TimeoutError(f"update_one_stock 整体超时 ({code})")
    _sig0.signal(_sig0.SIGALRM, _on_alarm0)
    _sig0.alarm(120)
    try:
        return _update_one_stock_inner(code, sym, force, target_date)
    finally:
        _sig0.alarm(0)


def _update_one_stock_inner(code: str, sym: str, force: bool,
                            target_date: str) -> tuple[bool, str]:
    """update_one_stock 主体（外层已有 120s 整体 alarm 兜底）。"""
    f = os.path.join(DAILY_DIR, f"{code}.csv")
    if target_date is None:
        target_date = get_latest_trading_day()

    # 检查是否需要更新
    if not force and os.path.exists(f):
        try:
            df = pd.read_csv(f)
            if 'date' in df.columns and len(df) > 0:
                last = df['date'].max()
                if last >= target_date:
                    # 2026-11-30: 已是最新 = 幂等成功，计入 skip 而非 fail（否则重跑必报 error）
                    # 2026-12-06: 末根 K 线够新 ≠ 中间无断层。实测 06 日 352/840 只
                    # 12-02/03 整段缺失却因 last=12-04 被判 skip，断层永远补不上
                    # （直接导致 breadth 当日 total 488~650，仅为全量的 8~15%）。
                    # 仅当最近窗口内交易日全部有 K 线才算「已是最新」。
                    _have = set(pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d'))
                    _win_start = (pd.Timestamp(last) - pd.Timedelta(days=12)).strftime('%Y-%m-%d')
                    try:
                        from analysis.service import get_trading_days as _gtd
                        # min_date 语义是 >= 过滤，传窗口起点会截掉窗口内早期交易日，
                        # 使 _missing 恒空、缺口检测形同虚设（实测 39/120 仍误判）→ 取全量再切窗口
                        _expect = [d for d in (_gtd() or [])
                                   if _win_start <= d <= last]
                    except Exception:
                        _expect = []
                    _missing = [d for d in _expect if d not in _have]
                    if not _missing:
                        return None, f"已是最新 ({last})"
        except Exception:
            pass
    
    # 拉取数据 - baostock 需要 YYYY-MM-DD 格式（ensure_login 在 alarm 窗口内）
    
    # 文件不存在时拉全量历史（防 1 行残桩文件：残桩会让下游 len>=2 校验失败反复降级外网）
    # 2026-12-05: 存在时从 last（而非 target）拉到 target —— 补断层
    # （实测：只拉 target 单日会在漏更日留 11-28|12-04 断层，12-02/03 口径永远不足）
    if not os.path.exists(f):
        fetch_start = '2024-01-01'
    else:
        try:
            _last = pd.read_csv(f)['date'].max()
            fetch_start = _last  # 含 last 当天重拉，drop_duplicates 去重
        except Exception:
            fetch_start = target_date
    
    # SIGALRM 硬看门狗（2026-12-05/06 两次 sample 实测定性）：
    #   挂死不止在 query/行迭代——登录路径的 DoH HTTPS 调用也会在 TLS read 黑洞
    #   （ssl3_read_bytes→BIO_read，绕过一切 socket 超时），故 alarm 必须覆盖
    #   ensure_login + query + 行迭代整段服务端交互。
    import signal as _signal
    def _on_alarm(signum, frame):
        raise TimeoutError(f"baostock 交互挂死 >45s ({sym})")
    _signal.signal(_signal.SIGALRM, _on_alarm)
    # 2026-12-19: 45→60s —— retry 包装最坏消耗 3 次查询超时(20s)+2 次 sleep(2s)+登录(15s)≈79s，
    # 原 45s alarm 会在 retry 中途打断；且被打断的 TimeoutError 冒泡到 main（无 try 捕获）会整轮崩。
    # 60s 仍不覆盖最坏情况，但每轮查询 20s 超时 + 2s sleep 下 2 次重试可完成；
    # 真正的超时由外层 120s 整体 alarm 兜底。
    _signal.alarm(60)
    try:
        if not bs_session.ensure_login():
            return False, "登录失败"
        # 2026-12-19: 改走 query_history_k_data_plus_retry —— 原用 query_history_k_data_plus
        # 的失败分支直接 return，绕过 bs_session._is_session_dead_error → force_relogin 自愈。
        # 12-17 18:38 重试与 12-18 两次手动跑实证：第 144/886 只起连接死亡（网络接收错误 /
        # timed out / [Errno 32] Broken pipe），此后 700 多只连环失败全灭。
        # retry 包装内置：失败重试 max_retries 次 + 会话死亡类错误（用户未登录/网络接收错误/
        # 接收数据异常）触发 force_relogin 重建会话。注意：重试等待会消耗 45s alarm 预算。
        try:
            rs = bs_session.query_history_k_data_plus_retry(
                sym, 'date,open,high,low,close,volume',
                start_date=fetch_start,
                end_date=target_date,
                frequency='d', adjustflag='3'
            )
        except (TimeoutError, OSError) as _e:
            # 2026-12-19: alarm 打断/超时异常 → 单只失败返回，不要冒泡到 main 崩整轮
            try:
                bs_session.force_relogin()
            except Exception as _e2:
                print(f"[warn] force_relogin 失败({_e2})", file=sys.stderr)
            return False, f"查询超时: {_e}"
        
        if rs is None or rs.error_code != '0':
            _err = (rs.error_msg if rs else 'None')
            # 2026-12-19: 重试耗尽仍失败 → 模式③「无限重试变慢音」处理：
            # 会话死亡类错误说明本地会话仍不可用，最后再 force_relogin 一次让下一只票
            # 从新会话开始（否则剩余几百只继续连环失败）。
            try:
                if bs_session._is_session_dead_error(str(_err)):
                    bs_session.force_relogin()
            except Exception as _e:
                print(f"[warn] force_relogin 失败({_e})", file=sys.stderr)
            return False, f"查询失败: {_err}"
        
        # alarm 覆盖到行迭代（12-05 实测：rs.next() 行迭代才是真正挂死点，
        # query 后立刻 alarm(0) 会让迭代挂死绕过看门狗）
        rows = []
        while rs.error_code == '0' and rs.next():
            rows.append(rs.get_row_data())
    finally:
        _signal.alarm(0)
    
    if not rows:
        # 目标交易日数据尚未发布（如 16:00 跑、当日 K 线未出）→ skip，不算失败
        return None, f"跳过: {target_date} 数据未出"
    
    # 读取现有数据并合并
    if os.path.exists(f):
        try:
            old_df = pd.read_csv(f)
            new_rows = pd.DataFrame(rows, columns=['date','open','high','low','close','volume'])
            for c in ['open','high','low','close','volume']:
                new_rows[c] = pd.to_numeric(new_rows[c], errors='coerce')
            new_rows['date'] = pd.to_datetime(new_rows['date']).dt.strftime('%Y-%m-%d')
            
            # 合并去重
            merged = pd.concat([old_df, new_rows], ignore_index=True)
            merged['date'] = pd.to_datetime(merged['date']).dt.strftime('%Y-%m-%d')
            merged = merged.drop_duplicates(subset=['date'], keep='last')
            merged = merged.sort_values('date').reset_index(drop=True)
            merged.to_csv(f, index=False)
            return True, f"更新 {len(new_rows)} 行，共 {len(merged)} 行"
        except Exception as e:
            return False, f"合并失败: {e}"
    else:
        # 新建文件
        df = pd.DataFrame(rows, columns=['date','open','high','low','close','volume'])
        for c in ['open','high','low','close','volume']:
            df[c] = pd.to_numeric(df[c], errors='coerce')
        df['date'] = pd.to_datetime(df['date']).dt.strftime('%Y-%m-%d')
        df = df.sort_values('date').reset_index(drop=True).dropna()
        df.to_csv(os.path.join(DAILY_DIR, f"{code}.csv"), index=False)
        return True, f"新建 {len(df)} 行"


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--force', action='store_true', help='强制更新，忽略日期检查')
    parser.add_argument('--all', action='store_true', help='更新数据湖全部股票（~840 只，~12min），默认仅 36 只关注股')
    parser.add_argument('--max', type=int, default=0, help='单进程最多处理 N 只后正常退出（0=不限）；配合外层循环做子进程分批，防 500+ 查询后会话死亡挂死')
    parser.add_argument('--skip', type=int, default=0, help='跳过前 N 只（分批接力游标，与 --max 配合: 轮 i 用 --skip i*300）')
    args = parser.parse_args()
    
    if not bs_session.ensure_login():
        print("❌ 登录失败")
        return 1
    
    os.makedirs(os.path.join(WORKSPACE, "data", "universe", "daily"), exist_ok=True)
    
    # 2026-12-05: --all 全湖增量（修 breadth 口径缩水根因——非关注股 CSV 冻结在建库日）
    if args.all:
        # 双命名格式：sh600000（universe 湖 800 只）+ 600030（关注湖 40 只）
        universe = {}
        for f in os.listdir(os.path.join(WORKSPACE, "data", "universe", "daily")):
            if not f.endswith('.csv'):
                continue
            stem = f[:-4]
            if len(stem) == 6 and stem.isdigit():
                universe[stem] = ('sh.' if stem[0] in '69' else 'sz.') + stem
            elif stem[:2] in ('sh', 'sz') and len(stem) == 8 and stem[2:].isdigit():
                universe[stem] = stem[:2] + '.' + stem[2:]
        for c, s in W36.items():
            universe.setdefault(c, s)
    else:
        universe = dict(W36)
    
    # 进程首个服务端调用 = 交易日历 HTTPS（12-06 实测可在此 TLS 黑洞），加 alarm + 降级
    import signal as _sigm
    def _m_alarm(s, f_):
        raise TimeoutError("交易日历获取挂死 >30s")
    _sigm.signal(_sigm.SIGALRM, _m_alarm)
    _sigm.alarm(30)
    try:
        target = get_latest_trading_day()
    except Exception as _e:
        print(f"[warn] 日历获取失败({_e})，降级用 T-1 硬编码推算", file=sys.stderr)
        from datetime import timedelta as _td
        target = (date.today() - _td(days=3)).isoformat()  # 周五收盘兜底
    finally:
        _sigm.alarm(0)
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] === RUN START ===")
    print(f"📅 目标更新日期: {target}")
    print(f"📊 待更新股票: {len(universe)} 只")
    
    t0 = time.time()
    updated = 0
    failed = 0
    skipped = 0
    
    _processed = 0
    for i, (code, sym) in enumerate(universe.items(), 1):
        if args.skip and i <= args.skip:
            continue  # 接力游标：跳过前序轮次已覆盖的段
        if args.max and _processed >= args.max:
            print(f"[max] 已达单进程上限 {args.max}，剩余由下一进程接力")
            return 2  # 2 = 未跑完（外层循环据此继续）
        _processed += 1
        ok, msg = update_one_stock(code, sym, force=args.force, target_date=target)
        ok = None if msg is not None and ("无新数据" in str(msg) or "未出" in str(msg)) else ok
        if ok is None:
            # 2026-12-01: 目标日数据尚未发布（盘中/收盘后早期 run）等同于跳过，
            # 不能计入 failed，否则 16:00 那轮必然 exit 1 冒红。
            if "未出" in msg or "无新数据" in msg:
                status = "⏳"
                skipped += 1
            else:
                status = "⏭️"
                skipped += 1
        elif ok:
            status = "✅"
            updated += 1
        else:
            # 2026-12-05: "无新数据"/"未出" 已在上面 ok is None 分支处理；
            # 此分支仅真失败（接口异常等），但若 msg 含"无新数据"仍按跳过算。
            if "无新数据" in str(msg) or "未出" in str(msg):
                status = "⏭️"
                skipped += 1
            else:
                status = "❌"
                failed += 1
        print(f"  [{i}/{len(universe)}] {code} ({sym}): {status} {msg}")
    
    bs_session.logout()
    
    print(f"\n📈 完成: 更新 {updated} 只, 跳过 {skipped} 只, 失败 {failed} 只, 耗时 {time.time()-t0:.1f}s", flush=True)
    print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] === RUN END exit={0 if failed == 0 else 1} ===", flush=True)
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    sys.exit(main())
