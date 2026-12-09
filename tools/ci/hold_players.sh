#!/usr/bin/env bash
# Boot every jar that downloaded, then hold N players on it.
#
# TWO QUESTIONS, ASKED IN ORDER
# -----------------------------
#   1. Does it reach "Done ("?  A downloaded file that never boots is not a
#      server, and no number measured on it means anything. Every jar gets its
#      own directory, because two Forge-based servers sharing libraries/ is a
#      way to measure a broken install and call it a slow server.
#   2. How many players does it hold?  Join them, keep them alive, and count
#      who is still connected at the end. The verdict names the side that
#      failed: SERVER-REFUSED, BOTS-DIED, or HELD.
#
# WHY THE VERDICT STRUCTURE MATTERS MORE THAN THE NUMBER
# ------------------------------------------------------
# A previous run reported 30 players on a 300-bot request and that was written
# up as a server cap. The report from that same run says joined=300,
# still_connected=0, ticks_sent=600 of 1440000, BrokenPipeError. The bots died
# and the server was blamed. If this script ever prints BOTS-DIED, the number
# next to it is the bot process's, not the server's.
#
# Usage: hold_players.sh [players] [seconds]
set -uo pipefail

PLAYERS="${1:-30}"
SECONDS_TO_HOLD="${2:-90}"
JARS=srv/jars
OUT=srv/hold
RECEIPT="$OUT/RAPORT.txt"

mkdir -p "$OUT"
rm -f "$RECEIPT"

say() { echo "$*" | tee -a "$RECEIPT"; }

say "cine tine cati jucatori, pe jarurile reale"
say "data: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
say "boți ceruți: $PLAYERS, ținuți: ${SECONDS_TO_HOLD}s"
say ""

shopt -s nullglob
jars=("$JARS"/*.jar)
if [ ${#jars[@]} -eq 0 ]; then
  say "NICIO problemă de măsurat: nu s-a descărcat niciun jar."
  exit 1
fi

verdicts=()

for jar in "${jars[@]}"; do
  name=$(basename "$jar" .jar)
  dir="$OUT/$name"
  rm -rf "$dir"
  mkdir -p "$dir"

  say "=== $name ==============================================="

  # Forge's installer produces a launcher, not a runnable jar in place. Detect
  # it by the absence of a main class rather than by the filename, because the
  # filename is whatever the mirror called it.
  cp "$jar" "$dir/server.jar"
  echo "eula=true" > "$dir/eula.txt"
  cat > "$dir/server.properties" <<'PROPS'
online-mode=false
max-players=400
spawn-protection=0
view-distance=8
simulation-distance=8
network-compression-threshold=256
level-name=world
sync-chunk-writes=false
enable-command-block=false
motd=oxihybrid hold
PROPS

  if ! python3 - "$dir/server.jar" <<'PY'
import sys, zipfile
z = zipfile.ZipFile(sys.argv[1])
sys.exit(0 if "META-INF/MANIFEST.MF" in z.namelist() and
         any(n.endswith("Main.class") or n == "net/minecraft/server/Main.class"
             for n in z.namelist()) else 1)
PY
  then
    say "  nu pare a avea o clasă principală -- încerc installerul Forge"
    ( cd "$dir" && java -jar server.jar --installServer >>install.log 2>&1 ) || true
    # After --installServer, Forge leaves a launcher jar named like forge-*.jar
    launcher=$(find "$dir" -maxdepth 1 -name 'forge-*.jar' ! -name '*installer*' | head -1)
    if [ -n "$launcher" ]; then
      say "  installerul a produs $(basename "$launcher")"
      cp "$launcher" "$dir/server.jar"
    fi
  fi

  # --- boot ---------------------------------------------------------------
  start=$(date +%s)
  ( cd "$dir" && exec java -Xms1024M -Xmx1024M -XX:+UseG1GC \
      -Xlog:gc*:file=gc.log:time,uptime,level,tags \
      -jar server.jar nogui > boot.log 2>&1 ) &
  pid=$!
  done_s=0
  for _ in $(seq 1 330); do          # 330 x 2s = 11 min ceiling
    if grep -q 'Done (' "$dir/boot.log" 2>/dev/null; then
      done_s=$(( $(date +%s) - start )); break
    fi
    if ! kill -0 "$pid" 2>/dev/null; then
      say "  PROCESUL A MURIT înainte de Done"
      break
    fi
    sleep 2
  done

  if [ "$done_s" -eq 0 ]; then
    say "  BOOT: nu a ajuns la Done -- nu se măsoară jucători pe el"
    boot_bytes=$(stat -c%s "$dir/boot.log" 2>/dev/null || echo 0)
    say "  boot.log: ${boot_bytes} bytes, $(wc -l < "$dir/boot.log" 2>/dev/null || echo 0) linii"
    # A log that big is a loop. Name the loop instead of dumping a tail.
    loud=$(grep -oE '(Exception|Error|Caused by)[^ ]*' "$dir/boot.log" 2>/dev/null \
           | sort | uniq -c | sort -rn | head -3 | sed 's/^/    /')
    if [ -n "$loud" ]; then
      say "  ce se repetă cel mai des:"
      say "$loud"
    fi
    say "  ultimele linii:"
    tail -6 "$dir/boot.log" 2>/dev/null | cut -c1-160 | sed 's/^/    /' | tee -a "$RECEIPT"
    # keep a bounded sample, never the whole 300 MB
    head -c 400000 "$dir/boot.log" > "$dir/boot-head.log" 2>/dev/null || true
    tail -c 400000 "$dir/boot.log" > "$dir/boot-tail.log" 2>/dev/null || true
    rm -f "$dir/boot.log"
    verdicts+=("$name: NU A BOOTAT (vezi $dir/boot.log)")
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
    continue
  fi
  say "  BOOT: Done în ${done_s}s"
  # NOT deleted here. The server keeps writing to this file during the hold,
  # and the reason it closes each connection lands in it *after* the hold
  # starts. Trimming it now threw away the only witness to why 30 bots
  # dropped. It is trimmed to a bounded tail at the very end instead.

  # --- hold, TWICE: once as a Forge client, once as a vanilla client -------
  #
  # WHY BOTH, AND WHY THE SECOND ONE IS THE INTERESTING ONE
  # -----------------------------------------------------
  # A Forge-marked client makes the server run the mod-registry handshake for
  # that player. On the hybrids that path throws, at connect time:
  #
  #   java.util.NoSuchElementException: packet_handler
  #     at NetworkFilters.injectIfNecessary(NetworkFilters.java:34)
  #     at NetworkHooks.sendMCRegistryPackets(NetworkHooksMixin.java:107)
  #     at PlayerList.func_72355_a(PlayerListMixin.java:150)
  #
  # That is Forge, on the server, failing to find a pipeline handler by name --
  # not a malformed packet from us. server.properties has online-mode=false and
  # a hybrid's entire purpose is to accept clients without the mod pack, so a
  # vanilla client is a real player and the population the owner is asking
  # about, not a concession.
  #
  # Running both also separates two numbers that were being conflated: how many
  # players a server can HOLD, and how many modded handshakes it can survive.
  run_hold() {
    local label="$1"; shift
    python3 tools/ci/loadbot.py \
      --port 25565 --count "$PLAYERS" --seconds "$SECONDS_TO_HOLD" \
      --play hold --warmup 10 --report "$dir/hold-$label.json" "$@" \
      > "$dir/hold-$label.txt" 2>&1 || true
    python3 - "$name" "$label" "$dir/hold-$label.json" <<'PYV'
import json, pathlib, sys
name, label, path = sys.argv[1], sys.argv[2], pathlib.Path(sys.argv[3])
if not path.is_file():
    print(f"{name} [{label}]: BOT-PROCESUL N-A SCRIS NIMIC -- nu e o măsurătoare")
    raise SystemExit
r = json.loads(path.read_text())
req = r.get("requested", 0)
joined = r.get("joined", 0)
alive = r.get("still_connected", 0)
ticks = r.get("ticks_sent", 0)
expect = r.get("ticks_expected", 0)
errs = r.get("errors") or []
print(f"{name} [{label}]: ceruți {req}, intrați {joined}, încă conectați {alive}, "
      f"tick-uri bot {ticks}/{expect}")
if errs:
    print(f"{name} [{label}]: erori bot ({len(errs)}): {errs[:2]}")
if joined < req:
    print(f"VERDICT {name} [{label}]: SERVER-A REFUZAT {req-joined} din {req} la intrare")
elif alive < joined:
    print(f"VERDICT {name} [{label}]: BOȚII AU MURIT -- {joined-alive} au căzut; "
          f"rândul NU măsoară un plafon al serverului")
else:
    print(f"VERDICT {name} [{label}]: A ȚINUT -- toți {joined} încă conectați")
PYV
  }

  # vanilla first: if a hybrid cannot take a client without the mod pack it has
  # not got a player population to measure at all
  v_vanilla=$(run_hold vanilla)
  say "$v_vanilla"
  say ""
  verdicts+=("$(echo "$v_vanilla" | grep '^VERDICT' | sed 's/^VERDICT //' | head -1)")

  # then the Forge-marked client, on the same running server. This is the path
  # the modded population takes, and on the hybrids it was the one that threw.
  v_forge=$(run_hold forge --fml)
  say "$v_forge"
  say ""
  verdicts+=("$(echo "$v_forge" | grep '^VERDICT' | sed 's/^VERDICT //' | head -1)")


  kill "$pid" 2>/dev/null || true
  for _ in $(seq 1 15); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  kill -9 "$pid" 2>/dev/null || true
  wait "$pid" 2>/dev/null || true

  # WHY THE SERVER'S OWN LOG IS THE ONLY WITNESS THAT MATTERS
  # --------------------------------------------------------
  # The bot can say "EOF" and nothing else: the other end of the socket does
  # not explain itself. The server log does. On the previous run every jar,
  # plain Forge included, closed the connection after join, and the bot could
  # only report that it was closed. Whatever the server wrote at that moment
  # is the reason, and it was being deleted unread.
  say "  ce a spus SERVERUL despre fiecare ieșire:"
  if [ -s "$dir/logs/latest.log" ] || [ -s "$dir/boot.log" ]; then
    srvlog="$dir/logs/latest.log"
    [ -s "$srvlog" ] || srvlog="$dir/boot.log"
    # The truncated reason was not enough: "DecoderException" says a bad frame
    # arrived but not WHICH id, and guessing at ids across four runs is how a
    # 20-minute loop gets spent. The stack trace names the lookup that failed.
    grep -aiE "lost connection" "$srvlog" 2>/dev/null | sed 's/^\[[^]]*\] \[//' \
      | cut -c1-260 | sort | uniq -c | sort -rn | head -4 | sed 's/^/    /' | tee -a "$RECEIPT"
    if grep -qa "packet_handler" "$srvlog" 2>/dev/null; then
      say "    --- stack trace-ul din spatele lui packet_handler ---"
      grep -a -A 14 "NoSuchElementException: packet_handler" "$srvlog" \
        | head -22 | cut -c1-170 | sed 's/^/    /' | tee -a "$RECEIPT"
    fi
    if grep -qa "DecoderException" "$srvlog" 2>/dev/null; then
      say "    --- ce a refuzat decoderul ---"
      grep -a -A 6 "DecoderException" "$srvlog" | head -12 | cut -c1-170 \
        | sed 's/^/    /' | tee -a "$RECEIPT"
    fi
    say "    (din $(basename "$srvlog"))"
  else
    say "    serverul n-a scris niciun log -- nu pot spune de ce a închis"
  fi
  say ""

  # now that the reason has been read, bound the log before it is uploaded
  if [ -s "$dir/boot.log" ]; then
    tail -c 400000 "$dir/boot.log" > "$dir/boot-tail.log" 2>/dev/null || true
    head -c 100000 "$dir/boot.log" > "$dir/boot-head.log" 2>/dev/null || true
    rm -f "$dir/boot.log"
  fi

  if [ -s "$dir/gc.log" ]; then
    say "  GC: $(python3 tools/ci/gc_parse.py "$dir/gc.log" 2>&1 | head -3 | tr '\n' ' ')"
  else
    say "  GC: nemăsurat (fără gc.log) -- nu zero"
  fi
  say ""
done

say "================ REZUMAT ================"
for v in "${verdicts[@]}"; do say "  $v"; done
say ""
say "Fișierele fiecărui jar sunt în $OUT/<nume>/ (hold-vanilla.json, hold-forge.json, gc.log)."
say "Un rând BOTS-DIED nu spune nimic despre server: spune despre procesul de boți."
say ""
say "Două rânduri per jar, deliberat: [vanilla] = client fără modpack,"
say "[forge] = client care se prezintă ca Forge. Pe hibrizi, calea [forge]"
say "trece prin sendMCRegistryPackets, care a aruncat NoSuchElementException;"
say "dacă [vanilla] ține și [forge] nu, serverul are o problemă de handshake"
say "pentru jucătorii cu modpack, nu o limită de capacitate."
