#!/usr/bin/env python3
"""
数据湖每日增量更新脚本
======================
每日更新 36 只关注股的数据湖 (data/universe/daily/)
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

# 关注股 36 只 + 前缀映射
W36 = {
    '600030': 'sh.600030', '601066': 'sh.601066', '600036': 'sh.600036', 
    '601995': 'sh.601995', '000987': 'sz.000987',
    '600584': 'sh.600584', '688981': 'sh.688981', '002156': 'sz.002156', '002413': 'sz.002413',
    '300014': 'sz.300014', '002466': 'sz.002466',
    '300285': 'sz.300285', '603308': 'sh.603308', '300124': 'sz.300124', 
    '601100': 'sh.601100', '002318': 'sz.002318', '300719': 'sz.300719', '300748': 'sz.300748',
    '600160': 'sh.600160', '600346': 'sh.600346', '000708': 'sz.000708',
    '600660': 'sh.600660', '600570': 'sh.600570', '605566': 'sh.605566', 
    '000157': 'sz.000157', '601061': 'sh.601061',
    '300199': 'sz.300199',
    '600089': 'sh.600089', '600406': 'sh.600406', '000400': 'sz.000400', 
    '601179': 'sh.601179', '600312': 'sh.600312', '002028': 'sz.002028', 
    '002270': 'sz.002270', '002130': 'sz.002130', '002335': 'sz.002335'
}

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


def update_one_stock(code: str, sym: str, force: bool = False) -> tuple[bool, str]:
    """更新单只股票，返回 (是否更新, 信息)"""
    f = os.path.join(DAILY_DIR, f"{code}.csv")
    target_date = get_latest_trading_day()
    
    # 检查是否需要更新
    if not force and os.path.exists(f):
        try:
            df = pd.read_csv(f)
            if 'date' in df.columns and len(df) > 0:
                last = df['date'].max()
                if last >= target_date:
                    # 2026-11-30: 已是最新 = 幂等成功，计入 skip 而非 fail（否则重跑必报 error）
                    return None, f"已是最新 ({last})"
        except Exception:
            pass
    
    # 拉取数据 - baostock 需要 YYYY-MM-DD 格式
    if not bs_session.ensure_login():
        return False, "登录失败"
    
    # 文件不存在时拉全量历史（防 1 行残桩文件：残桩会让下游 len>=2 校验失败反复降级外网）
    fetch_start = '2024-01-01' if not os.path.exists(f) else target_date
    
    rs = bs_session.query_history_k_data_plus(
        sym, 'date,open,high,low,close,volume',
        start_date=fetch_start,
        end_date=target_date,
        frequency='d', adjustflag='3'
    )
    
    if rs is None or rs.error_code != '0':
        return False, f"查询失败: {rs.error_msg if rs else 'None'}"
    
    rows = []
    while rs.error_code == '0' and rs.next():
        rows.append(rs.get_row_data())
    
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
    args = parser.parse_args()
    
    if not bs_session.ensure_login():
        print("❌ 登录失败")
        return 1
    
    os.makedirs(os.path.join(WORKSPACE, "data", "universe", "daily"), exist_ok=True)
    
    target = get_latest_trading_day()
    print(f"📅 目标更新日期: {target}")
    print(f"📊 待更新股票: {len(W36)} 只")
    
    t0 = time.time()
    updated = 0
    failed = 0
    skipped = 0
    
    for i, (code, sym) in enumerate(W36.items(), 1):
        ok, msg = update_one_stock(code, sym, force=args.force)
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
        print(f"  [{i}/{len(W36)}] {code} ({sym}): {status} {msg}")
    
    bs_session.logout()
    
    print(f"\n📈 完成: 更新 {updated} 只, 跳过 {skipped} 只, 失败 {failed} 只, 耗时 {time.time()-t0:.1f}s", flush=True)
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    sys.exit(main())
