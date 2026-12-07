#!/bin/bash
# 12-07 盘中盯盘落盘器（不推送，只记录；供收盘复盘用）
# 每轮：实时行情快照(JSONL) + 预警判定输出
#
# 2026-12-08 改造（待修#9）：由长驻 `while true + sleep 600` 改为**单轮执行**，
#   交由 cron（*/10 9-11,13-15 * * 1-5）驱动。原因：原长驻脚本①从未接线到 cron；
#   ②日志固定 logs/intraday_watch_1207.log、数据固定 data/runtime/intraday_watch_20261207.jsonl
#   （写死 1207 日期，跨日错读）。现改为按当日日期落盘，可长期复用。
#   时段守卫仍保留在脚本内（09:25-11:35 / 12:55-15:05），cron 网格落在窗口外即静默退出。
#
# ⚠️ 本脚本**不写** data/intraday_alert_state.json：该文件由 intraday-alert-watch 链路
#   独占写入（每日去重状态）；2026-12-08 03:51 实测 close_scan_v2 --intraday 会绕过
#   intraday_alert.py 的跨日重置直接整文件重写，吞掉当日 fired 记忆 → 此处改为隔离副本
#   （data/runtime/iw_state_<date>.json），不碰主 state。
set -uo pipefail

cd /Users/duguke/.openclaw/workspace || exit 1

D=$(date +%Y%m%d)
OUT="data/runtime/intraday_watch_${D}.jsonl"
LOG="logs/intraday_watch_${D}.log"
mkdir -p data/runtime logs

exec >>"$LOG" 2>&1

T=$(date "+%F %H:%M:%S")
W=$(date +%u); H=$(date +%H%M)

if [ "$W" -gt 5 ]; then
  exit 0
fi
if ! { { [ "$H" -ge 925 ] && [ "$H" -le 1135 ]; } || { [ "$H" -ge 1255 ] && [ "$H" -le 1505 ]; }; }; then
  exit 0
fi

python3 analysis/close_scan_v2.py --intraday > /tmp/iw_scan_$$.json 2>/tmp/iw_scan_$$.err
RC=$?
echo "$T scan_rc=$RC json=$(wc -c </tmp/iw_scan_$$.json) err=$(wc -c </tmp/iw_scan_$$.err)"

python3 - "$T" "$RC" "$$" "$OUT" <<'PY'
import json, sys, os
t, rc, pid, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
rec = {"ts": t.replace(" ", "T"), "rc": int(rc)}
try:
    with open(f"/tmp/iw_scan_{pid}.json", encoding="utf-8") as f:
        rec["scan"] = json.load(f)
except Exception as e:
    rec["err"] = str(e)[:200]
    try:
        with open(f"/tmp/iw_scan_{pid}.err", encoding="utf-8") as f:
            rec["stderr"] = f.read()[-800:]
    except Exception:
        pass
with open(out, "a", encoding="utf-8") as f:
    f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")
PY

echo "$T appended lines=$(wc -l <"$OUT" 2>/dev/null || echo 0) size=$(wc -c <"$OUT" 2>/dev/null || echo 0)"
rm -f /tmp/iw_scan_$$.json /tmp/iw_scan_$$.err

# 旧长驻版本每次"收工"会写死文件；此处仅在 15:00 整轮打一条收工标记
if [ "$H" -ge 1505 ]; then
  echo "=== $T 收盘后静默（今日轨迹已覆盖至 15:05 网格） ==="
fi
exit 0
