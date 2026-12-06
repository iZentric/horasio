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
# Several responders on several ports at once.
#
# WHY: the friend's machine already serves Minecraft on 25565-25571 and the
# owner can reach those, so whatever filtering exists in front of it lets THOSE
# through. One port at a time tests one hypothesis per run, and each run costs
# minutes. Listening on several at once means one attempt answers "which of
# these can the internet reach" instead of one guess per hour.
# Only ports in a range already proven reachable from the internet: an external
# ping service answers on 25565 (the friend's Velocity, version 26.3) and times
# out on 25572, so the filtering in front of this machine passes the Minecraft
# range and drops everything else. 25566 and 25569 are inside that range and
# show nothing in `ss` -- if one of them is free in the panel as well, the owner
# sees the MOTD there.
PORTS="${PING_PORTS:-25572}"
for P in $PORTS; do
  nohup python3 tools/ci/mc_status.py --port "$P" --minutes 45 > ".live/ping-$P.log" 2>&1 &
done
sleep 2
PORT=$(echo "$PORTS" | awk '{print $1}')

if [ -z "$PORT" ]; then
  { echo "state=failed"; echo "error=no-port"; echo "== responder log"; cat .live/ping.log 2>/dev/null; } > .live/ping.txt
else
  { echo "port=$PORT"; echo "join=169.58.65.236:$PORT"; echo "state=listening"; echo "at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"; } > .live/ping.txt
fi

publish() {
  git add -f .live/ping.txt .live/ping.log .live/ping-sockets.txt .live/ping-2*.log 2>/dev/null
  git diff --cached --quiet 2>/dev/null && return 0
  git commit -q -m "mc-ping: $1" 2>/dev/null
  git pull --rebase --autostash -q origin "${GITHUB_REF_NAME:-main}" 2>/dev/null || true
  git push -q origin "HEAD:${GITHUB_REF_NAME:-main}" 2>/dev/null || true
}
git config user.name "oxi runner"; git config user.email "runner@users.noreply.github.com"
publish "listening on ${PORT:-?}"

[ -z "$PORT" ] && exit 1

{
  echo "== sockets"
  for P in $PORTS; do
    if grep -q "listening on 0.0.0.0:$P" ".live/ping-$P.log" 2>/dev/null; then
      echo "$P listening"
    else
      echo "$P FAILED: $(tail -2 ".live/ping-$P.log" 2>/dev/null | tr '\n' ' ')"
    fi
  done
} > .live/ping-sockets.txt
cat .live/ping-sockets.txt
publish "sockets"

echo "== which ports actually hold a socket"
for P in $PORTS; do
  grep -q "listening on 0.0.0.0:$P" ".live/ping-$P.log" 2>/dev/null && echo "  $P listening" || echo "  $P NOT listening"
done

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
python3 - "$PORT" <<'PYEOF'
import json, socket, struct, sys

port = int(sys.argv[1]); ip = "169.58.65.236"

def vn(n):
    o = b""
    while True:
        b = n & 0x7F; n >>= 7
        o += bytes([b | 0x80]) if n else bytes([b])
        if not n: return o

def read_vn(sock):
    n = 0; shift = 0
    while True:
        chunk = sock.recv(1)
        if not chunk: raise EOFError("closed")
        b = chunk[0]
        n |= (b & 0x7F) << shift
        shift += 7
        if not b & 0x80: return n

def read_exact(sock, n):
    d = b""
    while len(d) < n:
        chunk = sock.recv(n - len(d))
        if not chunk: raise EOFError("closed")
        d += chunk
    return d

try:
    s = socket.create_connection((ip, port), timeout=8)
    h = ip.encode()
    pkt = b"\x00" + vn(754) + vn(len(h)) + h + struct.pack(">H", port) + b"\x01"
    s.sendall(vn(len(pkt)) + pkt)
    s.sendall(b"\x01\x00")
    # Wire order: [length][packet id 0x00][json length][json]. The first
    # version read the length as the packet id and then tried to parse a
    # string that started one byte too late -- which is how a working server
    # got reported as a JSON error.
    packet = read_exact(s, read_vn(s))   # [length][packet id][json length][json]
    s.close()
    if packet[0] != 0x00: raise ValueError(f"packet id {packet[0]:#x}, not a status")
    # The json length is a varint at packet[1]; for a status reply it is always
    # one byte, and a 200-byte document never needs two, but the loop keeps it
    # honest rather than assuming.
    i, n, shift = 1, 0, 0
    while True:
        b = packet[i]; i += 1
        n |= (b & 0x7F) << shift; shift += 7
        if not b & 0x80: break
    st = json.loads(packet[i:i + n].decode())
    line = f"selfping=ok motd={st['description']['text']} version={st['version']['name']}"
except Exception as e:
    line = f"selfping=failed {type(e).__name__}: {e}"
print(line)
open(".live/ping.txt", "a").write(line + "\n")
PYEOF

publish "result"

# Which of the requested ports actually got a socket. Without this, "three ports
# at once" produced one log and no way to tell whether the other two failed to
# bind or simply answered nothing.
{
  echo "== sockets"
  for P in $PORTS; do
    if grep -q "listening on 0.0.0.0:$P" ".live/ping-$P.log" 2>/dev/null; then
      echo "$P listening"
    else
      echo "$P FAILED to bind: $(tail -3 ".live/ping-$P.log" 2>/dev/null | tr '\n' ' ')"
    fi
  done
} | tee .live/ping-sockets.txt

# The run must not end while the owner is still looking. A short hold that
# expiring at an unpredictable moment is worse than no hold: it produces
# "pending, then red" and looks like a broken server.
echo "up from $(date -u +%H:%M:%SZ), holding $(( ${HOLD_MINUTES:-28} )) min"

echo "holding, refusing logins"
# Publish the connection log every 30 s. This is the point: if the owner's
# client tries to reach this port, the line appears here with their address,
# and "nothing shows up in the list" stops being a guess about a firewall.
for _ in $(seq 1 $(( ${HOLD_MINUTES:-28} * 2 ))); do
  sleep 30
  grep -q 'connection from' .live/ping.log 2>/dev/null && { cp .live/ping.log .live/ping.txt.conns; git add -f .live/ping.txt.conns 2>/dev/null; git diff --cached --quiet 2>/dev/null || { git commit -q -m "mc-ping: a client connected" 2>/dev/null; git pull --rebase --autostash -q origin "${GITHUB_REF_NAME:-main}" 2>/dev/null || true; git push -q origin "HEAD:${GITHUB_REF_NAME:-main}" 2>/dev/null || true; }; }
done
pkill -f mc_status.py || true
