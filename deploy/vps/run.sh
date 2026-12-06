#!/usr/bin/env bash
# Start the test server inside the isolation install.sh set up.
#
# This file is intentionally small. Everything that makes it a good guest --
# the user, the memory cap, the loopback-only bind, the idle IO priority --
# lives in the systemd unit, because a cap written in a shell script is a
# suggestion while a cap written in a unit is enforced by the kernel.
set -euo pipefail
APP_DIR="$(cd "$(dirname "$0")" && pwd)"
JAR="${OXI_JAR:-$APP_DIR/server/arclight.jar}"
PORT="${OXI_PORT:-41737}"
HEAP="${OXI_HEAP:-1500M}"

[ -f "$JAR" ] || { echo "missing $JAR -- copy the hybrid jar there first"; exit 1; }
[ -f "$APP_DIR/server/server.properties" ] || { echo "missing server.properties"; exit 1; }

# The loopback bind is a property of the file, not of this script: if somebody
# edits server.properties to listen on 0.0.0.0, we refuse rather than expose
# somebody else's IP to the internet.
grep -q '^server-ip=127\.0\.0\.1' "$APP_DIR/server/server.properties" || {
    echo "REFUSING: server.properties does not bind 127.0.0.1."
    echo "This server must never be reachable from outside this machine."
    exit 1; }
grep -q "^server-port=$PORT" "$APP_DIR/server/server.properties" || {
    echo "REFUSING: server-port in server.properties is not $PORT."
    echo "A mismatched port is how two servers end up on one socket."
    exit 1; }

cd "$APP_DIR/server"
# G1, measured on our own CI at 1803 MB idle against ZGC's 6494 MB. The reason
# is in docs/GC-SI-RUST.md and the command that produced it is in tools/ci.
exec java -Xms512M -Xmx"$HEAP" \
    -XX:+UseG1GC -XX:MaxGCPauseMillis=50 \
    -XX:+ParallelRefProcEnabled -XX:G1HeapRegionSize=8M \
    -jar "$JAR" nogui
