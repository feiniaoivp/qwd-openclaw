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
import analysis.adaptive_dual as ad

code, name = '600346', '恒力石化'
router = get_router()
df = router.get_daily(code, name, start_date='20240101', adjust='qfq')

for key in ['macd', 'kdj_cci']:
    try:
        res = ad.STRATEGY_FUNCS[key](df) if hasattr(ad, 'STRATEGY_FUNCS') else None
    except Exception:
        res = None
    if res is None:
        fn = ad.signal_macd if key == 'macd' else ad.signal_kdj_cci
        res = fn(df, params={'guard': True})
    print(f"=== {key} ===")
    print(json.dumps(res, ensure_ascii=False, default=str))
