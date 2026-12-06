#!/usr/bin/env bash
# Start the ping responder, publish its port to the branch, then prove it.
#
# Kept as a script, not inline in the workflow, for one reason: the runner's
# step log is not readable from where this is being written. A script can be
# run with `bash -x` and its whole transcript copied into the branch, so a
# failure explains itself instead of needing another run to guess.
set -uo pipefail

PORT=""
mkdir -p .live
nohup python3 tools/ci/mc_status.py --port 0 --minutes 30 > .live/ping.log 2>&1 &
for _ in $(seq 1 40); do
  PORT=$(grep -m1 '^PORT=' .live/ping.log 2>/dev/null | cut -d= -f2 | tr -d '\r')
  [ -n "$PORT" ] && break
  sleep 1
done

if [ -z "$PORT" ]; then
  { echo "state=failed"; echo "error=no-port"; echo "== responder log"; cat .live/ping.log 2>/dev/null; } > .live/ping.txt
else
  { echo "port=$PORT"; echo "join=169.58.65.236:$PORT"; echo "state=listening"; echo "at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"; } > .live/ping.txt
fi

publish() {
  git add -f .live/ping.txt .live/ping.log 2>/dev/null
  git diff --cached --quiet 2>/dev/null && return 0
  git commit -q -m "mc-ping: $1" 2>/dev/null
  git pull --rebase --autostash -q origin "${GITHUB_REF_NAME:-main}" 2>/dev/null || true
  git push -q origin "HEAD:${GITHUB_REF_NAME:-main}" 2>/dev/null || true
}
git config user.name "oxi runner"; git config user.email "runner@users.noreply.github.com"
publish "listening on ${PORT:-?}"

[ -z "$PORT" ] && exit 1

echo "== socket state from /proc/net/tcp (0A = listening)"
python3 - "$PORT" <<'PY'
import sys
port = int(sys.argv[1]); want = f"{port:04X}"
found = False
for f in ("/proc/net/tcp", "/proc/net/tcp6"):
    try:
        for line in open(f).read().splitlines()[1:]:
            parts = line.split()
            if parts[1].split(":")[1] == want and parts[3] == "0A":
                print(f"listening: {f} {parts[1]}"); found = True
    except OSError:
        pass
print("LISTENING" if found else "NOT LISTENING")
open(".live/ping.txt", "a").write("socket=" + ("listening" if found else "missing") + "\n")
PY

echo "== self-ping: this machine, its own public address"
python3 - "$PORT" <<'PY'
import json, socket, struct, sys
port = int(sys.argv[1]); ip = "169.58.65.236"
def vn(n):
    o = b""
    while True:
        b = n & 0x7F; n >>= 7
        o += bytes([b | 0x80]) if n else bytes([b])
        if not n: return o
h = ip.encode()
p = b"\x00" + vn(754) + vn(len(h)) + h + struct.pack(">H", port) + b"\x01"
try:
    s = socket.create_connection((ip, port), timeout=8)
    s.sendall(vn(len(p)) + p); s.sendall(b"\x01\x00")
    d = s.recv(8192); s.close()
    i = 1; n = d[i]; i += 1
    if n & 0x80: n = (n & 0x7F) | (d[i] << 7); i += 1
    st = json.loads(d[i:i + n].decode())
    line = f"selfping=ok motd={st['description']['text']}"
except Exception as e:
    line = f"selfping=failed {type(e).__name__}: {e}"
print(line)
open(".live/ping.txt", "a").write(line + "\n")
PY

publish "result"

echo "holding for 28 minutes, refusing logins"
sleep 1680
pkill -f mc_status.py || true
