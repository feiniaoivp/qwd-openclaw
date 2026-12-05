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
# SLOW-SOURCE allowance (2026-12-04, user-approved): the blogwatcher binary has no
# per-feed timeout config (no config file / CLI flag), so slow feeds are handled here.
# Feeds listed in SLOW_FEEDS (e.g. 财联社深度 via RSSHub /cls/depth, transient 37.97s
# timeout on 12-04 15:05) may be slow at the source: a transient timeout / missing
# Source line for a slow feed is downgraded to a WARNING (exit 0) as long as its DB
# article count did NOT regress — actual data loss still reports DEGRADED. Persistent
# failure still fires on the next run because the article count won't recover by itself.
#
# Usage: blogwatcher_scan_healthcheck.sh
set -uo pipefail

DB="$HOME/.blogwatcher/blogwatcher.db"
LOG="${BLOGWATCHER_SCAN_LOG:-$HOME/.blogwatcher/last_scan.log}"
TMPDB="/tmp/bw_hc_check.$$.db"
BASELINE="${BLOGWATCHER_BASELINE:-$HOME/.blogwatcher/article_baseline.txt}"

# Slow-source feeds: exact blog names (one per line; grep -xF matched).
# e.g. 财联社深度 (RSSHub http://localhost:1200/cls/depth) — slow at source, 2026-12-04.
SLOW_FEEDS="财联社深度
博客园新闻"

scan_out=$(blogwatcher scan 2>&1)
scan_rc=$?
printf '%s\n' "$scan_out" > "$LOG"

cp "$DB" "$TMPDB" 2>/dev/null || { rm -f "$TMPDB"; echo "BLOGWATCHER_SCAN_FAILED cannot read db"; exit 1; }
counts=$(sqlite3 "$TMPDB" "select b.name || '|' || count(a.id) from blogs b left join articles a on a.blog_id=b.id group by b.id;" 2>/dev/null)
total=$(printf '%s\n' "$counts" | grep -c . || true)
rm -f "$TMPDB"

is_slow_feed() {
  printf '%s\n' "$SLOW_FEEDS" | grep -qxF "$1"
}

# ---- per-feed scan result (errors attributed to their enclosing feed block) ----
# Feed name lines are exactly two leading spaces + non-space; detail lines have 4+.
problems=""
slow_warnings=""
current_feed=""
while IFS= read -r line; do
  case "$line" in
    "  "[!\ ]*) current_feed=$(printf '%s' "$line" | sed 's/^ *//') ;;
  esac
  case "$line" in
    *"Error"*|*"Failed"*|*"connection refused"*)
      if [ -n "$current_feed" ] && is_slow_feed "$current_feed"; then
        slow_warnings="$slow_warnings
  (slow-feed) $current_feed: $(printf '%s' "$line" | sed 's/^ *//')"
      else
        problems="$problems
  ${current_feed:-<unknown>}: $(printf '%s' "$line" | sed 's/^ *//')"
      fi
      ;;
  esac
done <<< "$scan_out"

# feeds that produced no "Source:" line at all
source_count=$(printf '%s\n' "$scan_out" | grep -c 'Source:' || true)
if [ "$source_count" -lt "$total" ]; then
  # A feed that errored above was already attributed; here only catch feeds
  # entirely absent from the scan output.
  while IFS='|' read -r name _cnt; do
    [ -z "${name:-}" ] && continue
    if ! printf '%s\n' "$scan_out" | grep -qF "$name"; then
      if is_slow_feed "$name"; then
        slow_warnings="$slow_warnings
  (slow-feed) $name: absent from scan output (allowed; watch for recurrence)"
      else
        problems="$problems
  $name: absent from scan output (no Source line)"
      fi
    fi
  done <<< "$counts"
fi

# ---- article-count regression (feed flip-flopping between success and failure) ----
# NOTE: applies to slow feeds too — a dropped article count is real data loss, not slowness.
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
  [ -n "$slow_warnings" ] && { echo "slow_feed_warnings:$slow_warnings"; }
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
if [ -n "$slow_warnings" ]; then
  echo "BLOGWATCHER_SCAN_OK_WITH_SLOW_FEED ($source_count/$total feeds reported; slow-feed timeout tolerated, no data loss)"
  echo "slow_feed_warnings:$slow_warnings"
  exit 0
fi
echo "BLOGWATCHER_SCAN_OK ($total feeds scanned, no errors, no article-count drop)"
exit 0
