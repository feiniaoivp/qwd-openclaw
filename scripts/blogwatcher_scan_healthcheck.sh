#!/bin/bash
# BlogWatcher health check (replaces the naive `scan | grep -E 'Error|Failed'` cron command).
#
# Why: blogwatcher v0.0.3 (github.com/Hyaxia/blogwatcher) exits 0 even when a feed fails,
# and single feeds do emit transient errors (HTTP 429 from news.google.com,
# "UNIQUE constraint failed: articles.url (2067)" when the same URL lands twice in one
# scan batch — the binary uses a plain INSERT). A one-shot grep therefore produces
# false alarms, and hides whether the other 12 feeds actually refreshed.
#
# Verdict walks the per-feed scan output:
#   OK       -> every tracked feed scanned and no errors in this run
#   DEGRADED -> scan exit != 0, a feed failed/missing, or its article count dropped; exit 1
# NOTE: blogwatcher bumps blogs.last_scanned even when the fetch fails, so a DB timestamp
# is NOT evidence of a healthy feed — the per-feed output + DB article counts are.
#
# Usage: blogwatcher_scan_healthcheck.sh
set -uo pipefail

DB="$HOME/.blogwatcher/blogwatcher.db"
LOG="${BLOGWATCHER_SCAN_LOG:-$HOME/.blogwatcher/last_scan.log}"
TMPDB="/tmp/bw_hc_check.$$.db"
BASELINE="${BLOGWATCHER_BASELINE:-$HOME/.blogwatcher/article_baseline.txt}"

scan_out=$(blogwatcher scan 2>&1)
scan_rc=$?
printf '%s\n' "$scan_out" > "$LOG"

cp "$DB" "$TMPDB" 2>/dev/null || { rm -f "$TMPDB"; echo "BLOGWATCHER_SCAN_FAILED cannot read db"; exit 1; }
counts=$(sqlite3 "$TMPDB" "select b.name || '|' || count(a.id) from blogs b left join articles a on a.blog_id=b.id group by b.id;" 2>/dev/null)
total=$(printf '%s\n' "$counts" | grep -c . || true)
rm -f "$TMPDB"

# ---- per-feed scan result ----
problems=""
while IFS= read -r line; do
  case "$line" in
    *"Error"*|*"Failed"*|*"connection refused"*)
      problems="$problems
  $(printf '%s' "$line" | sed 's/^ *//')" ;;
  esac
done <<< "$scan_out"

# feeds that produced no "Source:" line at all
source_count=$(printf '%s\n' "$scan_out" | grep -c 'Source:' || true)
[ "$source_count" -lt "$total" ] && problems="$problems
  only $source_count/$total feeds reported a source line"

# ---- article-count regression (feed flip-flopping between success and failure) ----
regression=""
if [ -f "$BASELINE" ]; then
  while IFS='|' read -r name cnt; do
    [ -z "${name:-}" ] && continue
    prev=$(grep -F "$name|" "$BASELINE" | tail -1 | cut -d'|' -f2)
    if [ -n "${prev:-}" ] && [ "$cnt" -lt "$prev" ] 2>/dev/null; then
      regression="$regression
  $name: $prev -> $cnt articles"
    fi
  done <<< "$counts"
fi

if [ "$scan_rc" -ne 0 ] || [ -n "$problems" ] || [ -n "$regression" ]; then
  echo "BLOGWATCHER_SCAN_DEGRADED rc=$scan_rc (feeds=$source_count/$total)"
  [ -n "$problems" ] && { echo "run_errors:$problems"; }
  [ -n "$regression" ] && { echo "article_count_drop:$regression"; }
  # keep the baseline monotonic (never let a degraded run lower it)
  if [ ! -f "$BASELINE" ]; then
    printf '%s\n' "$counts" > "$BASELINE"
  else
    while IFS='|' read -r name cnt; do
      [ -z "${name:-}" ] && continue
      prev=$(grep -F "$name|" "$BASELINE" | tail -1 | cut -d'|' -f2)
      if [ -z "${prev:-}" ] || [ "$cnt" -gt "$prev" ] 2>/dev/null; then
        grep -vF "$name|" "$BASELINE" > "$BASELINE.tmp" 2>/dev/null
        printf '%s|%s\n' "$name" "$cnt" >> "$BASELINE.tmp"
        mv "$BASELINE.tmp" "$BASELINE"
      fi
    done <<< "$counts"
  fi
  exit 1
fi

printf '%s\n' "$counts" > "$BASELINE"
echo "BLOGWATCHER_SCAN_OK ($total feeds scanned, no errors, no article-count drop)"
exit 0
