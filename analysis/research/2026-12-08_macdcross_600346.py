#!/usr/bin/env python3
import os, sys

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import sys, os
sys.path.insert(0, '.')
os.chdir('/Users/duguke/.openclaw/workspace')
from analysis.data_layer.router import get_router
import pandas_ta as ta
import pandas as pd

code, name = '600346', '恒力石化'
df = get_router().get_daily(code, name, start_date='20240101', adjust='qfq')
macd_df = ta.macd(df['close'], fast=12, slow=26, signal=9)
dif = [c for c in macd_df.columns if c.upper().startswith('MACD_')][0]
sig = [c for c in macd_df.columns if 'MACDS_' in c.upper()][0]
m = macd_df[dif]; s = macd_df[sig]
print("date        close    DIF      DEA     HIST   cross")
for i in range(-8, 0):
    d = df['date'].iloc[i] if 'date' in df.columns else df.index[i]
    cross = '金叉' if (m.iloc[i-1]<=s.iloc[i-1] and m.iloc[i]>s.iloc[i]) else ('死叉' if (m.iloc[i-1]>=s.iloc[i-1] and m.iloc[i]<s.iloc[i]) else '')
    print(f"{str(d)[:10]} {df['close'].iloc[i]:6.2f}  {m.iloc[i]:7.4f} {s.iloc[i]:7.4f} {m.iloc[i]-s.iloc[i]:7.4f}  {cross}")
