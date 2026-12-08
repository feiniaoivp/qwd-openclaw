#!/bin/bash
# Intraday watch cron wrapper (single-run, 2026-12-08)
# Drives one round every cron tick; per-day files, no long-lived loop, no state pollution.
set -uo pipefail

cd /Users/duguke/.openclaw/workspace || exit 1

D=$(date +%Y%m%d)
OUT="data/runtime/intraday_watch_${D}.jsonl"
SNAP="data/runtime/intraday_watch_cron_$(date +%Y%m%d_%H%M).json"
LOG="logs/intraday_watch_${D}.log"
mkdir -p data/runtime logs

exec >>"$LOG" 2>&1

T=$(date "+%F %H:%M:%S")
W=$(date +%u); H=$(date +%H%M)

echo "--- $T tick (w=$W h=$H) ---"

if [ "$W" -gt 5 ]; then
  echo "$T skip: weekend"
  exit 0
fi
if ! { { [ "$H" -ge 925 ] && [ "$H" -le 1135 ]; } || { [ "$H" -ge 1255 ] && [ "$H" -le 1505 ]; }; }; then
  echo "$T skip: outside 09:25-11:35 / 12:55-15:05"
  exit 0
fi

TMP=$(mktemp -t iw_scan.XXXXXX)
ERR=$(mktemp -t iw_err.XXXXXX)
python3 analysis/close_scan_v2.py --intraday >"$TMP" 2>"$ERR"
RC=$?
echo "$T scan_rc=$RC json_bytes=$(wc -c <"$TMP") err_bytes=$(wc -c <"$ERR")"

# 1) per-day JSONL record (ts, rc, scan payload)
python3 - "$T" "$RC" "$TMP" "$ERR" "$OUT" <<'PY'
import json, sys
t, rc, tmp, err, out = sys.argv[1:6]
rec = {"ts": t.replace(" ", "T"), "rc": int(rc)}
try:
    with open(tmp, encoding="utf-8") as f:
        rec["scan"] = json.load(f)
except Exception as e:
    rec["err"] = str(e)[:200]
    try:
        with open(err, encoding="utf-8") as f:
            rec["stderr"] = f.read()[-800:]
    except Exception:
        pass
with open(out, "a", encoding="utf-8") as f:
    f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
print(f"{t} appended lines={sum(1 for _ in open(out, encoding='utf-8'))}")
PY

# 2) hourly cron snapshot (eod_summary_1207 / eod_manual_review compatible: raw scan dict)
M=$(date +%M)
if [ "$M" -lt 10 ] && [ -s "$TMP" ]; then
  cp "$TMP" "$SNAP"
  echo "$T snapshot=$SNAP"
else
  echo "$T snapshot skipped (minute=$M, hourly only)"
fi

# 3) 盘中止损哨兵（2026-12-08 用户批准）：跌破止损线 → STOP_LOSS 意向 + _stop 置位
#    15:00-16:00 窗口由 portfolio_sim 收盘口径强平；告警落盘 intraday_stop_alerts_*.jsonl
python3 analysis/intraday_stop_watch.py >>"$LOG" 2>&1 || echo "$T stop_watch_rc=$?"

rm -f "$TMP" "$ERR"
echo "$T done ok"
exit 0
