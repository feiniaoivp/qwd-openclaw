#!/usr/bin/env python3
import sys, os, json

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
os.chdir(WORKSPACE)
from analysis.data_layer.router import get_router
from analysis.close_scan_v2 import (
    calc_full_signal_whitelist,
    get_news_sentiment,
    apply_temporal_decay
)
from analysis.fib_extension_scan import compute_fib_time_targets
from datetime import datetime

code, name = '601061', '中信金属'
router = get_router()
df = router.get_daily(code, name, start_date='20240101', adjust='qfq')
print("rows:", len(df), "last_date:", df['date'].iloc[-1] if 'date' in df.columns else df.index[-1])

news_sentiment = get_news_sentiment(code, name, lookback_days=5)
df.attrs = {'news_sentiment': news_sentiment}

sig = calc_full_signal_whitelist(df)

today = datetime.now().strftime('%Y-%m-%d')
final_score, final_level, decay_logs = apply_temporal_decay(
    code, sig['signal']['score'], sig['signal']['level'], today
)
sig['signal']['score'], sig['signal']['level'] = final_score, final_level

fib_time = compute_fib_time_targets(df)

print("===SIGNAL===")
print(json.dumps(sig, ensure_ascii=False, default=str))
print("===FIBTIME===")
print(json.dumps(fib_time, ensure_ascii=False, default=str))
