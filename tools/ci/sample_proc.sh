#!/usr/bin/env bash
# Sample one process's CPU and RSS into a TSV until it dies.
#
#   sample_proc.sh PID OUT.tsv
#
# Format: elapsed_ms <TAB> cpu_percent_of_one_core <TAB> rss_kb <TAB> cores
#
# WHY /proc AND NOT ps OR jcmd: ps is a second process that samples at its own
# interval and rounds; jcmd needs the same JVM to cooperate and returns after
# the hold is over. /proc/<pid>/stat is the kernel's own accounting, updated on
# every context switch, and reading it costs nothing measurable.
#
# Field positions are 1-based and the second field (comm) may contain spaces
# and parentheses, so the split starts after the last ')' on the line. That
# detail has broken every naive parser of this file, including one in this repo.
set -uo pipefail
PID="${1:?usage: sample_proc.sh PID OUT.tsv}"
OUT="${2:?usage: sample_proc.sh PID OUT.tsv}"

clk=$(getconf CLK_TCK 2>/dev/null || echo 100)
cores=$(nproc 2>/dev/null || echo 1)
: > "$OUT"
t0=$(date +%s%N)

while kill -0 "$PID" 2>/dev/null; do
  stat=$(cat "/proc/$PID/stat" 2>/dev/null) || break
  rest=${stat##*\) }
  # shellcheck disable=SC2086  # deliberate word split of the remaining fields
  set -- $rest
  # After the split, $12 is utime and $13 is stime (fields 14 and 15 of the
  # original line, minus comm and state that the split consumed).
  ticks=$(( ${12} + ${13} ))
  rss=$(awk '/^VmRSS:/{print $2; exit}' "/proc/$PID/status" 2>/dev/null)
  t1=$(date +%s%N)
  el=$(( (t1 - t0) / 1000000 ))
  pct=0
  [ "$el" -gt 0 ] && pct=$(( ticks * 100000 / clk / el ))
  printf '%s\t%s\t%s\t%s\n' "$el" "$pct" "${rss:-0}" "$cores" >> "$OUT"
  sleep 2
done
