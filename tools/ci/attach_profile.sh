#!/usr/bin/env bash
# Attach async-profiler to a server that is already running. No restart.
#
# WHY ATTACH AND NOT START-UNDER
# ------------------------------
# Every other profiler setup asks you to launch the JVM with a flag. On the
# owner's server that is not free: a restart drops players, reloads 20 mods, and
# takes 80 seconds before the first tick. `asprof` attaches to a live PID over
# the attach API, samples for N seconds, writes a flame graph, and detaches.
# The server never knows it happened.
#
# WHAT IT ADDS OVER JFR
# ---------------------
# JFR samples at safepoints, so a method that runs for 3 ms between safepoints is
# invisible -- which is exactly the shape of a hot tick method. AsyncGetCallTrace
# samples the running stack asynchronously, so those show up. It also does
# allocation profiling, which is how you find what is leaking rather than what is
# slow.
#
# Usage: attach_profile.sh <pid> [seconds] [out.html]
set -uo pipefail

PID="${1:?usage: attach_profile.sh <java-pid> [seconds] [out.html]}"
SECS="${2:-60}"
OUT="${3:-bench/profile/flamegraph.html}"

AP_VERSION="${AP_VERSION:-4.6}"
AP_DIR="${AP_DIR:-/tmp/async-profiler}"
ASPROF="$AP_DIR/bin/asprof"

mkdir -p "$(dirname "$OUT")"

if ! kill -0 "$PID" 2>/dev/null; then
  echo "no process $PID. Find it with: jcmd -l | grep -i minecraft"
  exit 1
fi

if [ ! -x "$ASPROF" ]; then
  echo "async-profiler not present, fetching $AP_VERSION"
  archive=""
  for name in "async-profiler-${AP_VERSION}-linux-x64.tar.gz"; do
    # The release host is reachable from a runner, not always from a sandbox;
    # the failure is named here rather than left as a confusing asprof error.
    if curl -fsSL --retry 3 -o "/tmp/ap.tar.gz" \
        "https://github.com/async-profiler/async-profiler/releases/download/v${AP_VERSION}/${name}"; then
      archive="/tmp/ap.tar.gz"
      break
    fi
  done
  if [ -z "$archive" ]; then
    echo "could not download async-profiler $AP_VERSION (release host unreachable)"
    echo "the JFR path still works: bash tools/ci/jfr_profile.sh srv-owner 90"
    exit 1
  fi
  mkdir -p "$AP_DIR"
  tar xzf "$archive" -C "$AP_DIR" --strip-components=1
  echo "installed to $AP_DIR"
fi

# `-e cpu` is the default and is what ranks the tick. `-e alloc` would answer a
# different question (who allocates, not who burns CPU) and running both in one
# session halves the sample count of each.
echo "attaching to $PID for ${SECS}s -> $OUT"
"$ASPROF" -d "$SECS" -e cpu -f "$OUT" "$PID"

if [ -f "$OUT" ]; then
  echo "flame graph: $OUT ($(stat -c%s "$OUT") bytes)"
  echo "open it in a browser. The widest frame at the bottom is where the tick goes."
else
  echo "FAILED: no flame graph written"
  exit 1
fi
