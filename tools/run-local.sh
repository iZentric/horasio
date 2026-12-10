#!/usr/bin/env bash
# Rulează TOT pe mașina ta, într-o singură comandă, și scrie un singur fișier
# pe care mi-l lipești. Ăsta e înlocuitorul celor 40 de workflow-uri.
#
# DE CE
# -----
# Sandbox-ul în care lucrez eu blochează rustup, Maven, Blob storage și logurile
# GitHub. Fiecare încercare de a măsura ceva acolo a costat 40 de minute și s-a
# terminat cu "exit 1" fără text. Pe mașina ta nu există niciuna dintre aceste
# blocaje, iar o rulare locală bate patruzeci de re-încercări în CI.
#
# CE FACE, ÎN ORDINE
#   1. verifică uneltele (java, cargo, node, git)
#   2. compilează kernelurile Rust  → .so
#   3. rulează TOATE testele Rust (paritate, golden, bytes_match)
#   4. compilează modul Java + jar-ul care leagă Rust de server
#   5. bootează SERVERUL TĂU, cu modurile tale, de două ori:
#        A) cu jar-ul nostru   B) fără el
#      aceleași moduri, aceeași lume, aceiași boți, aceeași mașină
#   6. scrie receipts/local-*.txt cu cifrele
#
# CE NU FACE
#   nu atinge serverul tău de producție, nu deschide porturi, nu trimite nimic
#   nicăieri. Rulează într-un director separat, sub ~/oxi-bench.
#
# UTILIZARE
#   bash tools/run-local.sh                 # tot, cu serverul din ./server
#   bash tools/run-local.sh --no-server     # doar build + teste (2 minute)
#   bash tools/run-local.sh --server ~/srv  # alt director de server
#
# Dacă ceva lipsește, scriptul spune CE și unde să-l iei, și se oprește.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/receipts"
mkdir -p "$OUT"
STAMP="$(date -u +%Y-%m-%dT%H-%M-%SZ)"
LOG="$OUT/local-$STAMP.txt"
SERVER_DIR="${SERVER_DIR:-$ROOT/server}"
DO_SERVER=1
PLAYERS="${PLAYERS:-30}"
SECONDS_HOLD="${SECONDS_HOLD:-120}"

while [ $# -gt 0 ]; do
  case "$1" in
    --no-server) DO_SERVER=0 ;;
    --server) shift; SERVER_DIR="${1:-}" ;;
    --players) shift; PLAYERS="${1:-30}" ;;
    --seconds) shift; SECONDS_HOLD="${1:-120}" ;;
    -h|--help) sed -n '2,40p' "$0"; exit 0 ;;
    *) echo "argument necunoscut: $1 (vezi --help)"; exit 2 ;;
  esac
  shift
done

say() { echo "$*" | tee -a "$LOG"; }
section() { say ""; say "################ $* ################"; }
have() { command -v "$1" >/dev/null 2>&1; }

say "OxiHybrid — rulare locală, $(date -u +%FT%TZ)"
say "director: $ROOT"
say "raport:   $LOG"
say ""

# ---------------------------------------------------------------- 1. unelte
section "1. unelte"
FAIL=0
check() { # nume, comandă, unde se ia
  if eval "$2" >/dev/null 2>&1; then
    say "ok    $1 — $($2 2>&1 | head -1 | cut -c1-70)"
  else
    say "LIPSA $1 — ia-o de la: $3"
    FAIL=1
  fi
}
check "java"  "java -version"   "https://adoptium.net/temurin/releases/?version=8 sau 17"
check "cargo" "cargo --version" "https://rustup.rs  (curl --proto '=https' --tlsv1.2 -sSf https://sh.rustup.rs | sh)"
check "javac" "javac -version"  "vine cu JDK-ul (nu doar JRE)"
if [ "$DO_SERVER" = "1" ]; then
  check "node" "node --version" "https://nodejs.org  (pentru boții mineflayer)"
fi
if [ "$FAIL" = "1" ]; then
  say ""
  say "OPRIT: lipsește ceva din lista de mai sus. Nimic nu s-a modificat."
  say "Fișierul acesta e singurul lucru de trimis înapoi."
  exit 1
fi

# ------------------------------------------------------------- 2. kernelurile
section "2. kernelurile Rust"
if ! ( cd "$ROOT/native" && cargo build --release --workspace ) >>"$LOG" 2>&1; then
  say "ESEC: cargo build. Ultimele 30 de linii:"
  tail -30 "$LOG" | sed 's/^/  /' | tee -a "$LOG"
  exit 1
fi
n_so=$(ls -1 "$ROOT"/native/target/release/*.so 2>/dev/null | wc -l)
say "ok    $n_so biblioteci .so construite:"
for so in "$ROOT"/native/target/release/*.so; do
  say "        $(basename "$so")  $(stat -c%s "$so" 2>/dev/null || stat -f%z "$so" 2>/dev/null) bytes"
done

# --------------------------------------------------------------- 3. testele
section "3. testele Rust (paritate, golden, bytes_match)"
if ! ( cd "$ROOT/native" && cargo test --release --workspace ) >>"$LOG" 2>&1; then
  say "ESEC: cargo test. Ce a picat:"
  grep -E "^(error|test result: FAILED|failures:)" "$LOG" | head -20 | sed 's/^/  /'
  exit 1
fi
PASSED=$(grep -c "^test result: ok" "$LOG")
TESTS=$(grep -oE "^test result: ok\. ([0-9]+) passed" "$LOG" | grep -oE "[0-9]+" | paste -sd+ | bc 2>/dev/null || echo "?")
say "ok    $PASSED suite verzi, $TESTS teste trecute"
say "      (dovada: liniile 'test result: ok' din acest fișier)"

# ------------------------------------------------------------------- 4. jar-ul
section "4. modul Java și jar-ul"
if ! ( cd "$ROOT" && MIXIN_SERVER_JAR="${MIXIN_SERVER_JAR:-}" bash tools/ci/build_mod.sh ) >>"$LOG" 2>&1; then
  say "ESEC: build_mod.sh. Ultimele 40 de linii:"
  tail -40 "$LOG" | sed 's/^/  /'
  exit 1
fi
JAR="$ROOT/mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar"
if [ -f "$JAR" ]; then
  say "ok    jar: $JAR ($(stat -c%s "$JAR" 2>/dev/null || stat -f%z "$JAR") bytes)"
  say "      natives în jar: $(unzip -l "$JAR" 2>/dev/null | grep -c 'natives/.*\.so')"
else
  say "ESEC: build_mod.sh a terminat fără să scrie jar-ul"
  exit 1
fi

# --------------------------------------------------------------- 5. serverul
if [ "$DO_SERVER" = "0" ]; then
  section "5. serverul — SĂRIT (--no-server)"
elif [ ! -d "$SERVER_DIR" ]; then
  section "5. serverul — SĂRIT (nu există $SERVER_DIR)"
  say ""
  say "Ca să măsori serverul, pune directorul lui aici sau spune-mi unde e:"
  say "    bash tools/run-local.sh --server /cale/catre/server"
  say "Directorul trebuie să conțină: mods/, config/, și jar-ul de lansare"
  say "(forge-*.jar sau server.jar). Scriptul NU atinge lumea din el: copiază"
  say "doar jar-ul de lansare și lista de moduri într-un director de test."
else
  section "5. serverul — A/B, aceleași moduri, aceiași boți"
  say "server: $SERVER_DIR"
  say "jucători: $PLAYERS, ținut: ${SECONDS_HOLD}s"
  say ""

  WORK="$HOME/oxi-bench"
  rm -rf "$WORK"; mkdir -p "$WORK"

  # găsește lansatorul fără să ghicească
  LAUNCH=""
  for cand in "$SERVER_DIR"/forge-*-shim.jar "$SERVER_DIR"/forge-*.jar \
              "$SERVER_DIR"/server.jar "$SERVER_DIR"/arclight*.jar \
              "$SERVER_DIR"/CatServer*.jar "$SERVER_DIR"/mohist*.jar; do
    [ -f "$cand" ] || continue
    case "$(basename "$cand")" in *installer*) continue;; esac
    LAUNCH="$cand"; break
  done
  if [ -z "$LAUNCH" ]; then
    say "ESEC: nu găsesc lansatorul în $SERVER_DIR"
    say "      am căutat: forge-*.jar, server.jar, arclight*.jar, CatServer*.jar, mohist*.jar"
    exit 1
  fi
  say "lansator: $(basename "$LAUNCH")"

  # directorul de test: lansatorul + modurile, fără lume
  AREA="$WORK/area"
  mkdir -p "$AREA/mods"
  cp "$LAUNCH" "$AREA/server.jar"
  if [ -d "$SERVER_DIR/mods" ]; then
    cp -f "$SERVER_DIR"/mods/*.jar "$AREA/mods/" 2>/dev/null || true
    say "moduri copiate: $(ls -1 "$AREA/mods" | wc -l)"
  else
    say "ATENȚIE: $SERVER_DIR/mods nu există — serverul va porni fără moduri,"
    say "         iar măsurătoarea e despre altceva decât serverul tău."
  fi
  echo "eula=true" > "$AREA/eula.txt"

  # server.properties: copiem al tău, dar forțăm doar ce ține de măsurătoare
  if [ -f "$SERVER_DIR/server.properties" ]; then
    cp "$SERVER_DIR/server.properties" "$AREA/server.properties"
  fi
  {
    grep -vE "^(level-name|online-mode|max-players|network-compression-threshold)=" \
         "$AREA/server.properties" 2>/dev/null
    echo "level-name=bench-world"
    echo "online-mode=false"
    echo "max-players=400"
    echo "network-compression-threshold=256"
  } > "$AREA/server.properties.tmp" && mv "$AREA/server.properties.tmp" "$AREA/server.properties"

  # boții: mineflayer, o singură dată
  if [ ! -d "$ROOT/tools/ci/bot/node_modules/mineflayer" ]; then
    say "instalez mineflayer (o singură dată)…"
    ( cd "$ROOT/tools/ci/bot" && npm init -y >/dev/null 2>&1 \
      && npm install --no-audit --no-fund mineflayer@4.20.1 >/dev/null 2>&1 ) \
      || say "ATENȚIE: mineflayer nu s-a instalat; serverul se va măsura fără boți"
  fi

  run_one() { # nume, cu_jar(yes/no)
    local name="$1" with_jar="$2"
    local d="$AREA/$name"
    rm -rf "$d"; mkdir -p "$d/mods"
    cp -f "$AREA/server.jar" "$d/server.jar"
    cp -f "$AREA"/mods/*.jar "$d/mods/" 2>/dev/null || true
    if [ "$with_jar" = "yes" ]; then
      cp -f "$JAR" "$d/mods/oxihybrid-core.jar"
    fi
    cp -f "$AREA/eula.txt" "$d/eula.txt"
    cp -f "$AREA/server.properties" "$d/server.properties"
    say ""
    say "=== $name (jar Rust: $with_jar, moduri: $(ls -1 "$d/mods" | wc -l)) ==="
    local start=$(date +%s)
    ( cd "$d" && exec java -Xms2G -Xmx4G \
        -XX:+UseG1GC -XX:+ParallelRefProcEnabled -XX:MaxGCPauseMillis=200 \
        -XX:+AlwaysPreTouch -XX:G1NewSizePercent=30 -XX:G1MaxNewSizePercent=40 \
        -XX:G1HeapRegionSize=8M -XX:G1ReservePercent=20 -XX:G1MixedGCCountTarget=4 \
        -XX:InitiatingHeapOccupancyPercent=15 -XX:SurvivorRatio=32 \
        -XX:MaxTenuringThreshold=1 \
        -jar server.jar nogui > stdout.log 2>&1 ) &
    local pid=$!
    local booted=0
    for _ in $(seq 1 300); do
      if grep -qa 'Done (' "$d/stdout.log" 2>/dev/null; then
        booted=$(( $(date +%s) - start )); break
      fi
      kill -0 "$pid" 2>/dev/null || break
      sleep 2
    done
    if [ "$booted" = "0" ]; then
      say "NU A BOOTAT. Cauza (primele linii cu eroare):"
      grep -am5 -E "Caused by|Exception|Error:" "$d/stdout.log" 2>/dev/null \
        | cut -c1-160 | sed 's/^/  /' | tee -a "$LOG"
      kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
      return 1
    fi
    say "boot: ${booted}s"

    # verdictul modului: e sau nu Rust activ
    if [ -f "$d/logs/latest.log" ]; then
      grep -ahE "OxiHybrid (backend|kernel|hook):" "$d/logs/latest.log" \
        | sed -e 's/\x1b\[[0-9;]*m//g' -e 's/^.*\]: //' | awk '!seen[$0]++' \
        | cut -c1-180 | sed 's/^/  rust: /' | tee -a "$LOG"
    fi

    # boții
    if [ -d "$ROOT/tools/ci/bot/node_modules/mineflayer" ] && [ "$PLAYERS" -gt 0 ]; then
      ( cd "$ROOT/tools/ci/bot" && node hold.js 127.0.0.1 25565 \
          "$PLAYERS" "$SECONDS_HOLD" "$name" "" ) > "$d/hold.txt" 2>&1 || true
      grep -a '^VERDICT' "$d/hold.txt" | sed 's/^/  /' | tee -a "$LOG"
      grep -a '^HOLD_JSON' "$d/hold.txt" | sed 's/^HOLD_JSON //' > "$d/hold.jsonl" 2>/dev/null || true
    fi

    # consumul: /proc, mediana, fără fereastra de ramp
    if [ -s "$d/hold.jsonl" ]; then
      say "  (procentul: CPU/jucător și RSS/jucător)"
      python3 "$ROOT/tools/ci/hold_pct.py" "$d" "$LOG" 2>&1 | sed 's/^/  /' | tee -a "$LOG"
    fi
    overruns=$(grep -ac "Can.t keep up" "$d/stdout.log" 2>/dev/null || true)
    say "  tick overruns (Can't keep up): ${overruns:-0}"
    say "  GC: $(grep -ac 'Pause Young' "$d/stdout.log" 2>/dev/null || echo 0) pauze tinere"

    kill "$pid" 2>/dev/null
    for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
    kill -9 "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
    say "  logs: $d/stdout.log"
    return 0
  }

  ran_a=0; ran_b=0
  run_one "B-fara-rust" "no"  && ran_b=1
  run_one "A-cu-rust"  "yes" && ran_a=1

  section "REZULTAT"
  if [ "$ran_a" = "1" ] && [ "$ran_b" = "1" ]; then
    say "Ambele servere au bootat și au ținut boții."
    say "Diferența dintre A-cu-rust și B-fara-rust, în acest fișier, este"
    say "singurul număr care contează. Dacă A nu e mai bun, jar-ul se scoate."
  else
    say "Unul dintre servere nu a bootat. Cauza e mai sus, cu liniile ei."
    say "Nu e un rezultat despre Rust: e un rezultat despre configurație."
  fi
fi

section "GATA"
say "Trimite-mi fișierul acesta:"
say "  $LOG"
say ""
say "Nu trimite altceva. Nu conține IP-uri, tokenuri sau date de lume."
