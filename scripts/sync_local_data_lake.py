#!/usr/bin/env python3
"""
本地数据湖增量同步脚本 (07:00 cron)
====================================
每日 07:00 运行，从 baostock 拉取近 60 日增量，追加写入 data/runtime/stock_data/*.csv
作为网络数据源的最后一级兜底。

[2026-12-12 新浪兑底] baostock IP 封禁（10001011）>60h 自愈窗，湖断供导致
12-11 执行层 18 只信号基于隔日数据被跳过。本版增加 sina_daily 兑底通道：
  - baostock 整批失败（黑名单/网络）→ 整批切 sina
  - 单票 baostock 失败 → 该票切 sina
  - sina 数据为不复权原始日K（湖默认 qfq）→ meta.source 标记 "sina_noadjust"，
    除权日附近指标可能有口径差；baostock 恢复后自动切回。

使用方式：
    python3 scripts/sync_local_data_lake.py

Cron 配置（在 cron 中配置）：
    0 7 * * 1-5 /usr/bin/python3 /Users/duguke/.openclaw/workspace/scripts/sync_local_data_lake.py
"""

import os
import sys
import logging
from datetime import datetime

WORKSPACE = "/Users/duguke/.openclaw/workspace"
sys.path.insert(0, WORKSPACE)

from analysis.data_layer.local_store import sync_batch
from analysis.fib_extension_scan import WATCHLIST

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(message)s',
    handlers=[
        logging.FileHandler(os.path.join(WORKSPACE, "logs", "sync_local_data_lake.log")),
        logging.StreamHandler()
    ]
)
log = logging.getLogger(__name__)

def get_baostock_fetch_func():
    """返回 baostock 获取函数"""
    from analysis.data_layer.providers.baostock import get_provider
    provider = get_provider()
    
    def fetch_func(symbol: str, start_date: str = "20240101", adjust: str = "qfq"):
        return provider.get_daily(symbol, start_date=start_date, adjustflag="2" if adjust == "qfq" else "3")
    
    return fetch_func

def get_sina_fetch_func():
    """新浪日K兑底获取函数（不复权；baostock 封禁期止血通道，2026-12-12 实测健康）"""
    from analysis.data_layer.providers.sina_daily import get_provider
    provider = get_provider()

    def fetch_func(symbol: str, start_date: str = "20240101", adjust: str = "qfq"):
        # sina 无复权参数；n 取窗口够用（60 日窗口 + 余量）
        return provider.get_daily(symbol, n=120)

    return fetch_func

def main():
    print(f"📦 本地数据湖增量同步启动: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    # 获取关注池股票代码（去重后的 36 只）
    symbols = [s for s in WATCHLIST.keys()]
    print(f"📊 同步标的: {len(symbols)} 只")
    
    # ── 主通道 baostock ──
    fetch_func = get_baostock_fetch_func()
    source_tag = "baostock"
    results = sync_batch(
        symbols=symbols,
        fetch_func=fetch_func,
        adjust="qfq",
        source=source_tag,
        lookback_days=60
    )
    failed = [s for s, v in results.items() if not v]

    # ── [2026-12-12] baostock 整批失败 → 整批切 sina ──
    if len(failed) == len(symbols):
        print(f"⚠️ baostock 整批失败（{len(failed)}/{len(symbols)}）→ 切换 sina_daily 兑底通道")
        try:
            # baostock 黑名单退避态直接跳过登录尝试，省时
            import os as _os
            if _os.path.exists(os.path.join(WORKSPACE, "data", "runtime", "baostock_blacklist.json")):
                print("  (baostock 黑名单退避态已确认，本轮不再尝试 baostock)")
        except Exception:
            pass
        fetch_func = get_sina_fetch_func()
        source_tag = "sina_noadjust"
        results = sync_batch(
            symbols=symbols,
            fetch_func=fetch_func,
            adjust="qfq",  # 湖口径不变；数据实际不复权，meta.source 标记可见
            source=source_tag,
            lookback_days=60
        )
    elif failed:
        # ── 单票失败 → 该票切 sina ──
        print(f"⚠️ baostock 部分失败 {len(failed)} 只 → sina 单票兑底: {', '.join(failed)}")
        sina_results = sync_batch(
            symbols=failed,
            fetch_func=get_sina_fetch_func(),
            adjust="qfq",
            source="sina_noadjust",
            lookback_days=60
        )
        for s, v in sina_results.items():
            results[s] = v
    
    success_count = sum(1 for v in results.values() if v)
    still_failed = [s for s, v in results.items() if not v]
    
    print(f"✅ 同步完成 ({source_tag}): {success_count}/{len(symbols)} 成功")
    if still_failed:
        print(f"❌ 失败标的: {', '.join(still_failed)}")
    
    # 生成新鲜度报告
    from analysis.data_layer.local_store import get_freshness_report
    freshness = get_freshness_report(symbols)
    fresh_count = sum(1 for v in freshness.values() if v.get("is_fresh"))
    print(f"📈 数据新鲜度: {fresh_count}/{len(symbols)} 标的在 2 天内同步")
    
    return 0 if success_count > 0 else 1

if __name__ == "__main__":
    os.makedirs(os.path.join(WORKSPACE, "logs"), exist_ok=True)
    sys.exit(main())