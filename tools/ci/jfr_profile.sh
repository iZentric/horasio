#!/usr/bin/env bash
# Record where the server's tick time actually goes, without changing the server.
#
# WHY THIS EXISTS
# ---------------
# Every kernel written so far was chosen by reading a mod's source and guessing
# which of its functions the tick spends time in. That is reasoning, not
# measurement, and it is how `spatial_hash` got built before anyone knew whether
# collision was hot.
#
# Two profilers, and the better one runs first.
#
# `async-profiler` (9.2k stars, Apache-2.0): attaches to a RUNNING JVM by PID,
# `asprof -d 30 -f flamegraph.html <PID>`, and needs nothing from the server --
# no restart, no agent flag, no recompile. It samples with AsyncGetCallTrace
# rather than JFR's safepoint-biased mechanism, so short methods that never
# reach a safepoint are still seen. It also profiles heap allocations and native
# memory, which is how you find the leak rather than the symptom.
#
# `fast-anything` (6.0k stars, MIT/Apache-2.0): the owner's rule, and its method
# is sound -- record, read, rank by self time, port above 2%. Kept as the second
# opinion, and as the record format every other project in this space uses.
#
# fast-anything wants Java 17+ to build its recorder and this server is Java 11,
# which is why the JFR path below splits recording from reading.
#
# THE TRICK THAT MAKES IT WORK ANYWAY
# -----------------------------------
# JFR is not a fast-anything feature, it is a JVM feature, and **Java 11 records
# JFR too**. So the two halves separate cleanly:
#
#   1. Java 11, on the real server, writes a .jfr file:   this script, step 1
#   2. Java 21, offline, reads it and ranks the methods:  fast-anything, step 2
#
# The server is never modified, never recompiled, and never runs on a different
# JVM. The profile comes off it like a log.
#
# Usage: jfr_profile.sh <server-dir> <seconds>
set -uo pipefail

SRV_DIR="${1:-srv-owner}"
SECONDS_TO_RUN="${2:-120}"
OUT_DIR="${3:-bench/profile}"
JFR="$OUT_DIR/server-$(date -u +%Y%m%dT%H%M%SZ).jfr"

mkdir -p "$OUT_DIR"

if [ ! -f "$SRV_DIR/server.jar" ]; then
  echo "no server.jar in $SRV_DIR"
  exit 1
fi

# Java 11's JFR settings are `default` and `profile`; `profile` samples every
# 10 ms instead of 20, which is the resolution needed to see a tick-sized
# function. `maxsize` and `maxage` are left default: a two-minute run of a
# quiet server is a few MB, and chunking it would fragment the samples.
echo "recording $SECONDS_TO_RUN s of $SRV_DIR into $JFR"
echo "settings: profile (10 ms samples), events: jdk.ExecutionSample"

cd "$SRV_DIR" || exit 1

# `-XX:+UnlockDiagnosticVMOptions` is deliberately absent: nothing here needs
# diagnostic flags, and a flag the JVM does not recognise on Java 11 would stop
# the server from starting at all.
timeout $((SECONDS_TO_RUN + 90)) java \
  -XX:StartFlightRecording="filename=$JFR,settings=profile,dumponexit=true" \
  -Xmx3G -jar server.jar nogui > "profile-console.log" 2>&1 &
SERVER_PID=$!

sleep "$SECONDS_TO_RUN"

# Orderly stop: the world saves, the recording is dumped. SIGKILL here would
# leave the .jfr truncated and the ranking would be of the shutdown, not the
# run.
if kill -0 "$SERVER_PID" 2>/dev/null; then
  echo "stopping the server so the recording flushes"
  kill -TERM "$SERVER_PID" 2>/dev/null || true
  for _ in $(seq 1 60); do
    kill -0 "$SERVER_PID" 2>/dev/null || break
    sleep 2
  done
  kill -KILL "$SERVER_PID" 2>/dev/null || true
fi

cd - >/dev/null || exit 1

if [ ! -f "$JFR" ]; then
  echo "FAILED: no recording at $JFR"
  tail -20 "$SRV_DIR/profile-console.log" 2>/dev/null
  exit 1
fi

SIZE=$(stat -c%s "$JFR" 2>/dev/null || echo 0)
echo "recording written: $JFR ($SIZE bytes)"
if [ "$SIZE" -lt 10000 ]; then
  echo "FAILED: $SIZE bytes is a truncated or empty recording"
  exit 1
fi

# A recording is only useful if it contains the event we rank by. `jfr summary`
# is available on Java 11 and lists event types and counts -- cheaper than
# parsing the file and it fails here, on a JVM that has the tool, rather than in
# a Rust program three steps later.
if command -v jfr >/dev/null 2>&1; then
  echo "--- events ---"
  jfr summary "$JFR" 2>/dev/null | grep -E "ExecutionSample|jdk.ExecutionSample" | head -3 \
    || echo "WARNING: no ExecutionSample in the summary, ranking will be empty"
fi

echo
echo "next: fast-anything reads this recording offline (see tools/ci/rank_jfr.py)"
