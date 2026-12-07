#!/bin/bash
# 12-07 盘中盯盘落盘器（不推送，只记录；供收盘复盘用）
# 每轮：实时行情快照(JSONL) + 预警判定输出
cd /Users/duguke/.openclaw/workspace || exit 1
OUT=data/runtime/intraday_watch_20261207.jsonl
LOG=logs/intraday_watch_1207.log
exec >>"$LOG" 2>&1
while true; do
  T=$(date "+%F %H:%M:%S")
  W=$(date +%u); H=$(date +%H%M)
  # 仅工作日 09:25-11:35 / 12:55-15:05
  if [ "$W" -le 5 ] && { { [ "$H" -ge 925 ] && [ "$H" -le 1135 ]; } || { [ "$H" -ge 1255 ] && [ "$H" -le 1505 ]; }; }; then
    python3 analysis/close_scan_v2.py --intraday > /tmp/iw_scan.json 2>/tmp/iw_scan.err
    RC=$?
    echo "$T scan_rc=$RC json=$(wc -c </tmp/iw_scan.json) err=$(wc -c </tmp/iw_scan.err)"
    python3 - "$T" "$RC" <<'PY' >> "$OUT"
import json,sys,os
t,rc=sys.argv[1],sys.argv[2]
rec={"ts":t,"rc":int(rc)}
try:
    d=json.load(open('/tmp/iw_scan.json'))
    rec["scan"]=d
except Exception as e:
    rec["err"]=str(e)[:200]
    try:
        rec["stderr"]=open('/tmp/iw_scan.err').read()[-800:]
    except Exception: pass
print(json.dumps(rec,ensure_ascii=False,default=str))
PY
    echo "$T appended lines=$(wc -l <"$OUT")"
  elif [ "$H" -gt 1505 ]; then
    echo "=== 15:05 收工 ===" >> logs/intraday_watch_1207.log
    exit 0
  fi
  sleep 600
done
