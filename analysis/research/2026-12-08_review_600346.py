#!/usr/bin/env python3
import os, sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sys, os, json
sys.path.insert(0, '.')
os.chdir('/Users/duguke/.openclaw/workspace')
from analysis.data_layer.router import get_router
from analysis.close_scan_v2 import calc_full_signal_whitelist, get_news_sentiment

code, name = '600346', '恒力石化'
router = get_router()
df = router.get_daily(code, name, start_date='20240101', adjust='qfq')
print("rows:", len(df), "last:", df['date'].iloc[-1] if 'date' in df.columns else df.index[-1])

ns = get_news_sentiment(code, name, lookback_days=5)
df.attrs = {'news_sentiment': ns}
sig = calc_full_signal_whitelist(df)
print("===SIGNAL===")
print(json.dumps(sig, ensure_ascii=False, default=str))
