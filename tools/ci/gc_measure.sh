#!/usr/bin/env bash
# CÂT TIMP SE DUCE ÎN GC, MĂSURAT.
# ================================
# Întrebarea owner-ului: "să nu se mai ducă așa mult în GC". Prima parte a
# răspunsului nu e o optimizare, e o cifră: din fiecare secundă de server, cât
# se duce în colectare?
#
# `-Xlog:gc` scrie pe fiecare eveniment: durata pauzei, motivul, heap-ul înainte
# și după. Suma pauzelor împărțită la durata rulării e răspunsul, și se poate
# scoate din log fără să citească nimeni nimic de mână.
#
# Fără jucători, fără moduri, fără pluginuri: dacă GC-ul e mare și așa, problema
# e în alocare, nu în moduri. Dacă e mic aici, crește cu pack-ul -- și atunci
# știm unde să ne uităm.
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
STAMP="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
OUT="$ROOT/bench/live/GC-LAST.txt"
HEAP="${HEAP:-4G}"
SECS="${SECS:-180}"

say(){ echo "$@" | tee -a "$OUT"; }
: > "$OUT"
say "== cat timp se duce in GC"
say "   $STAMP  heap $HEAP  durata ${SECS}s  CatServer gol"

JAVA_BIN="${JAVA_BIN:-}"
[ -z "$JAVA_BIN" ] && JAVA_BIN="$(command -v java 2>/dev/null)"
[ -z "$JAVA_BIN" ] && JAVA_BIN="$HOME/.oxi-tools/jdk/bin/java"
[ -x "$JAVA_BIN" ] || { say "ESEC: java lipseste"; exit 3; }
say "   java: $JAVA_BIN"

JAR="$ROOT/bench/lineup/srv-live/CatServer-1.16.5-1d8d6313-server.jar"
if [ ! -f "$JAR" ]; then
  OUT="$ROOT/srv/jars" bash "$ROOT/tools/ci/fetch_servers.sh" catserver-1d8d6313 >/dev/null 2>&1
  f="$(find "$ROOT/srv/jars" -maxdepth 1 -iname 'catserver*.jar' 2>/dev/null|head -1)"
  [ -n "$f" ] && cp -f "$f" "$JAR"
fi
[ -f "$JAR" ] || { say "ESEC: lipseste CatServer"; exit 2; }

D="$ROOT/bench/live/gc-run"
rm -rf "$D"; mkdir -p "$D/mods" "$D/plugins"
cp "$JAR" "$D/server.jar"
cat > "$D/server.properties" <<EOF
online-mode=false
server-port=25660
enable-rcon=false
level-type=default
level-seed=1234567890
view-distance=8
simulation-distance=6
network-compression-threshold=256
sync-chunk-writes=false
max-tick-time=-1
spawn-protection=0
EOF
echo "eula=true" > "$D/eula.txt"

# Logam TOATE evenimentele GC, cu timestamp-uri de uptime si durata fiecarei pauze.
cd "$D" || exit 1
nohup "$JAVA_BIN" -Xms"$HEAP" -Xmx"$HEAP" \
  -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 \
  -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 -XX:G1HeapRegionSize=8M \
  -XX:G1ReservePercent=20 -XX:InitiatingHeapOccupancyPercent=15 \
  -XX:SurvivorRatio=32 -XX:MaxTenuringThreshold=1 -XX:+DisableExplicitGC \
  -Xlog:gc*:file=gc.log:time,uptime,level,tags \
  -jar server.jar nogui > boot.log 2>&1 &
SRV=$!
cd - >/dev/null

say "   pid $SRV, bootez..."
for _ in $(seq 1 300); do
  grep -qa 'Done (' "$D/boot.log" 2>/dev/null && break
  kill -0 "$SRV" 2>/dev/null || { say "  NU A BOOTAT"; tail -5 "$D/boot.log"|sed 's/^/    /'|tee -a "$OUT"; exit 1; }
  sleep 1
done
grep -qa 'Done (' "$D/boot.log" 2>/dev/null || { say "  boot > 300s"; kill -9 $SRV 2>/dev/null; exit 1; }

BOOT_LINE=$(grep -ao 'Done ([0-9.]*s)' "$D/boot.log"|head -1)
say "   boot: $BOOT_LINE"
say "   rulez ${SECS}s cu 49 de chunk-uri forceloaded..."

# Load real, fara jucatori: aceleasi 49 de chunk-uri ca la optimizare.
python3 "$ROOT/tools/ci/rcon.py" 127.0.0.1 25575 x "forceload add -48 -48 48 48" >/dev/null 2>&1
sleep "$SECS"
kill -9 "$SRV" 2>/dev/null
sleep 2

# Extragem cifrele din -Xlog:gc.
python3 - "$D/gc.log" "$OUT" "$SECS" <<'PY'
import re, sys
log, out, secs = sys.argv[1], sys.argv[2], int(sys.argv[3])
text = open(log, encoding="utf-8", errors="replace").read()
pauses = re.findall(r"GC\(\d+\) Pause (\w+)(?: \(.*?\))? (\d+\.\d+)ms", text)
tot = sum(float(d) for _, d in pauses)
n = len(pauses)
with open(out, "a", encoding="utf-8") as f:
    def w(s): print(s); f.write(s + "\n")
    w(f"")
    w(f"  pauze GC: {n}")
    w(f"  timp total in pauze: {tot:.0f} ms")
    if secs:
        w(f"  fractiune din timp: {100.0*tot/(secs*1000):.2f}%")
    if n:
        w(f"  medie: {tot/n:.1f} ms   maxima: {max(float(d) for _,d in pauses):.1f} ms")
    # heap dupa fiecare colectare: daca ramane sus, e retentie, nu alocare
    heaps = [int(m) for m in re.findall(r"(\d+)M->(\d+)M", text)]
    if heaps:
        w(f"  heap dupa GC: max {max(heaps)} MB")
    kinds = {}
    for k, _ in pauses:
        kinds[k] = kinds.get(k, 0) + 1
    for k, v in sorted(kinds.items(), key=lambda x: -x[1]):
        w(f"    {k}: {v}")
PY
say "================ REZULTAT ================"
cp "$D/gc.log" "$ROOT/bench/live/GC-LAST.log" 2>/dev/null
say "  log complet: bench/live/GC-LAST.log"
