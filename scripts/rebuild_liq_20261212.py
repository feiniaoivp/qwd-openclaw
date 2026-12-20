#!/usr/bin/env python3
"""2026-12-12: 修复 19:43 refresh-liq 静默限流把 1186 只有效均值覆盖成 None 的损伤。
直接重拉所有无有效均值的条目（分批落盘+强制重登+空返回不覆盖），重建 liquidity_cache。
一次性脚本，跑完可删。"""
import os, sys, json, time

WORKSPACE = os.getenv("WORKSPACE", "/Users/duguke/.openclaw/workspace")
for _p in (WORKSPACE, os.path.join(WORKSPACE, "analysis")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import analysis.bs_session as bss
import baostock as bs
import pandas as pd
from datetime import datetime, timedelta
from analysis.safe_write import backup_atomic_write

LIQ = os.path.join(WORKSPACE, "data", "universe", "liquidity_cache.json")
start = (datetime.now() - timedelta(days=45)).strftime("%Y-%m-%d")
end = "2026-12-11"

cache = json.load(open(LIQ))
amounts = cache["amounts"]
todo = [s for s, v in amounts.items() if not v.get("avg_amount_20d")]
print(f"待重拉: {len(todo)} 只 (target {end})", flush=True)

with bss.baostock_batch_lock():
    assert bss.ensure_login(), "登录失败"
    n_ok = 0
    n_since = 0
    t0 = time.time()
    for i, sym in enumerate(todo):
        code = ("sh." if sym.startswith("6") else "sz.") + sym
        try:
            rs = bs.query_history_k_data_plus(code, "date,amount", start_date=start,
                                              end_date=end, frequency="d", adjustflag="3")
            vals = []
            while rs.error_code == "0" and rs.next():
                vals.append(rs.get_row_data()[1])
            if not vals:
                time.sleep(1.5)
                bss.force_relogin(); n_since = 0
                rs = bs.query_history_k_data_plus(code, "date,amount", start_date=start,
                                                  end_date=end, frequency="d", adjustflag="3")
                while rs.error_code == "0" and rs.next():
                    vals.append(rs.get_row_data()[1])
            s = pd.to_numeric(pd.Series(vals), errors="coerce").dropna()
            if len(s) >= 5:
                amounts[sym] = {"avg_amount_20d": float(s.tail(20).mean()),
                                "n_days": int(len(s)), "as_of": end}
                n_ok += 1
            elif not amounts[sym].get("avg_amount_20d"):
                amounts[sym] = {"avg_amount_20d": None, "n_days": int(len(s)), "as_of": end}
        except Exception as e:
            if not amounts[sym].get("avg_amount_20d"):
                amounts[sym] = {"avg_amount_20d": None, "n_days": -1, "error": str(e)[:60]}
        n_since += 1
        if n_since >= 200:
            bss.force_relogin(); n_since = 0
            print(f"  重登 @ {i+1}", flush=True)
        time.sleep(0.2)
        if (i + 1) % 150 == 0:
            cache["fetched_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            cache["amounts"] = amounts
            backup_atomic_write(LIQ, cache, ensure_ascii=True)
            print(f"  进度 {i+1}/{len(todo)} 成功 {n_ok} {time.time()-t0:.0f}s", flush=True)
    cache["fetched_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
    cache["amounts"] = amounts
    backup_atomic_write(LIQ, cache, ensure_ascii=True)

ok = sum(1 for v in amounts.values() if v.get("avg_amount_20d"))
print(f"=====REBUILD_DONE===== 有效 {ok}/{len(amounts)} | 本轮恢复 {n_ok} | {time.time()-t0:.0f}s", flush=True)
