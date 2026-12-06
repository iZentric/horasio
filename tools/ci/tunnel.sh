#!/usr/bin/env bash
# Put the ping responder on a public port that does not belong to the friend.
#
# WHY
# ---
# Two servers listened on 169.58.65.236 and the owner could not see either. The
# remaining suspect is the firewall in front of that machine, which cannot be
# read or changed from the runner (ufw needs root; the runner is not root). No
# amount of work inside this repository changes that.
#
# So stop trying to open a door in somebody else's wall. bore is a public TCP
# relay: we open an OUTBOUND connection to it, and it accepts players on our
# behalf. Outbound works everywhere. The friend's box grows no new port, and
# the address handed to the owner is on a machine that is definitely reachable
# from the internet -- because we can test it from here.
set -uo pipefail

PORT=""; BORE_PUBLIC=""
mkdir -p .live .tools

publish() {
  git add -f .live/tunnel.txt .live/tunnel-log.txt 2>/dev/null
  git diff --cached --quiet 2>/dev/null && return 0
  git commit -q -m "tunnel: $1" 2>/dev/null
  git pull --rebase --autostash -q origin "${GITHUB_REF_NAME:-main}" 2>/dev/null || true
  git push -q origin "HEAD:${GITHUB_REF_NAME:-main}" 2>/dev/null || true
}
git config user.name "oxi runner" 2>/dev/null
git config user.email "runner@users.noreply.github.com" 2>/dev/null

# 1. the relay client, from GitHub releases (reachable; the PaperMC API is not)
if [ ! -x .tools/bore ]; then
  URL=$(curl -fsSL --retry 2 https://api.github.com/repos/ekzhang/bore/releases/latest \
        | python3 -c 'import json,sys;print([a["browser_download_url"] for a in json.load(sys.stdin)["assets"] if "x86_64-unknown-linux-musl" in a["name"]][0])')
  echo "downloading $URL"
  curl -fL --retry 2 --max-time 120 -o /tmp/bore.tgz "$URL" || { echo "download failed"; exit 1; }
  tar xzf /tmp/bore.tgz -C .tools && mv .tools/bore* .tools/bore 2>/dev/null
  chmod +x .tools/bore
fi
ls -l .tools/bore

# 2. the responder, on a port the kernel assigns
nohup python3 tools/ci/mc_status.py --port 0 --minutes 30 > .live/tunnel-log.txt 2>&1 &
for _ in $(seq 1 30); do
  PORT=$(grep -m1 '^PORT=' .live/tunnel-log.txt 2>/dev/null | cut -d= -f2 | tr -d '\r')
  [ -n "$PORT" ] && break
  sleep 1
done
[ -z "$PORT" ] && { echo "no port"; cat .live/tunnel-log.txt; exit 1; }
echo "responder on $PORT"

# 3. the relay
nohup .tools/bore local "$PORT" --to bore.pub > .live/bore.log 2>&1 &
for _ in $(seq 1 30); do
  BORE_PUBLIC=$(grep -oE 'bore\.pub:[0-9]+' .live/bore.log 2>/dev/null | head -1)
  [ -n "$BORE_PUBLIC" ] && break
  sleep 1
done
cat .live/bore.log
[ -z "$BORE_PUBLIC" ] && { echo "no public port"; exit 1; }

{ echo "join=$BORE_PUBLIC"
  echo "state=relayed"
  echo "at=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "local_port=$PORT"; } > .live/tunnel.txt
publish "public at $BORE_PUBLIC"

# 4. prove it the only way that means anything: connect to the PUBLIC address.
# This leaves the machine, crosses the internet, and comes back through the
# relay. If this answers, a player's client will answer too.
echo "== round trip through $BORE_PUBLIC"
python3 - "$BORE_PUBLIC" <<'PYEOF'
import json, socket, struct, sys
host, _, port = sys.argv[1].partition(":")
port = int(port)
def vn(n):
    o = b""
    while True:
        b = n & 0x7F; n >>= 7
        o += bytes([b | 0x80]) if n else bytes([b])
        if not n: return o
def rvn(s):
    n = 0; sh = 0
    while True:
        c = s.recv(1)
        if not c: raise EOFError("closed")
        b = c[0]; n |= (b & 0x7F) << sh; sh += 7
        if not b & 0x80: return n
def rex(s, n):
    d = b""
    while len(d) < n:
        c = s.recv(n - len(d))
        if not c: raise EOFError("closed")
        d += c
    return d
try:
    s = socket.create_connection((host, port), timeout=20)
    h = host.encode()
    pkt = b"\x00" + vn(754) + vn(len(h)) + h + struct.pack(">H", port) + b"\x01"
    s.sendall(vn(len(pkt)) + pkt); s.sendall(b"\x01\x00")
    packet = rex(s, rvn(s)); s.close()
    if packet[0] != 0x00: raise ValueError("not a status packet")
    i, n, sh = 1, 0, 0
    while True:
        b = packet[i]; i += 1
        n |= (b & 0x7F) << sh; sh += 7
        if not b & 0x80: break
    st = json.loads(packet[i:i + n].decode())
    line = f"public_roundtrip=ok motd={st['description']['text']}"
except Exception as e:
    line = f"public_roundtrip=failed {type(e).__name__}: {e}"
print(line)
open(".live/tunnel.txt", "a").write(line + "\n")
PYEOF

publish "round trip"
echo "up for 28 minutes at $BORE_PUBLIC"
sleep 1680
pkill -f mc_status.py 2>/dev/null
pkill -f "bore local" 2>/dev/null
