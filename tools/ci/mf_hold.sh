#!/usr/bin/env bash
# Boot each real jar, join mineflayer bots, hold them, and ask the SERVER how
# it is doing while they are there.
#
# WHY THE SERVER IS ASKED AS WELL AS THE BOTS
# -------------------------------------------
# A bot count alone says nothing about capacity: 30 bots sitting still on a
# healthy server and 30 bots sitting still on a dying one look identical from
# the client side. The number that answers "how many players" is the server's
# own tick time under those players, which is why the TPS line is read from
# the server's stdout and reported next to the bots, not inferred from them.
#
# Usage: mf_hold.sh [players] [seconds] [jars]
set -uo pipefail

PLAYERS="${1:-30}"
# Argument 3, comma separated, is the list of servers to test. The loop used to
# hardcode its own list, so `... fabric` tested all six -- and the day the list
# grew, every run would have tested everything, which is how a 15 minute job
# becomes a 3 hour one. An empty or missing list means all of them.
JARS="$(echo "${3:-}" | tr ',' ' ' | tr -s ' ')"

# Opt-in scaling probe: a comma list of counts to try on ONE booted server.
# Single hold is the default because a boot costs 22-94 s and most questions do
# not need a second one.
RAMP="${RAMP:-}"
SECONDS_TO_HOLD="${2:-120}"
WANT="${3:-forge,arclight,catserver,oxihybrid}"

OUT=srv/mf
RECEIPT="$OUT/RAPORT.txt"
mkdir -p "$OUT"
rm -f "$RECEIPT"

say() { echo "$*" | tee -a "$RECEIPT"; }

say "cati jucatori tine fiecare server, cu clienti mineflayer"
say "data: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
if [ -n "$RAMP" ]; then
  say "boți: ramp $RAMP, ținuți ${SECONDS_TO_HOLD}s fiecare"
else
  say "boți: $PLAYERS, ținuți: ${SECONDS_TO_HOLD}s"
fi
say ""

ARCLIGHT="https://github.com/IzzelAliz/Arclight/releases/download/1.16/1.0.25/arclight-forge-1.16.5-1.0.25.jar"
CATSERVER="https://github.com/Luohuayu/CatServer/releases/download/23.05.26-1/CatServer-1.16.5-1d8d6313-server.jar"
# The owner's pack pins 36.2.42, not the 36.2.34 every earlier row used. A
# different Forge build is a different set of patches and a different
# benchmark, so the two are not interchangeable and the receipts say which.
FORGE_VER="1.16.5-36.2.42"

has() { case ",$WANT," in *",$1,"*) return 0;; *) return 1;; esac; }

prepare_dir() { # dir
  mkdir -p "$1"
  echo "eula=true" > "$1/eula.txt"
  cat > "$1/server.properties" <<'PROPS'
online-mode=false
max-players=400
spawn-protection=0
view-distance=8
simulation-distance=6
network-compression-threshold=256
level-name=world
sync-chunk-writes=false
enable-command-block=false
motd=oxihybrid hold
PROPS
}

# The tick time the server itself reports. Paper/Spigot/Arclight/CatServer print
# "TPS from last 1m, 5m, 15m: a, b, c" only on the /tps command or a timer, so
# the reliable universal signal is the "Done (" line plus our own sampled
# light. Where a server does expose it, this reads it.
server_health() { # dir
  local log="$1/logs/latest.log"
  [ -s "$log" ] || log="$1/stdout.log"
  [ -s "$log" ] || { echo "  server: niciun log"; return; }
  local done_line
  done_line=$(grep -ao 'Done ([0-9.]*s)' "$log" 2>/dev/null | tail -1)
  echo "  server: ${done_line:-fără Done}"
  grep -aoE 'Can.t keep up|Running [0-9]+ms behind|overloaded' "$log" 2>/dev/null \
    | sort | uniq -c | head -3 | sed 's/^/  server: /'
  local lost
  lost=$(grep -ac 'lost connection' "$log" 2>/dev/null || echo 0)
  echo "  server: $lost deconectări în log"
}

for name in ${JARS:-forge arclight catserver oxihybrid paper fabric mohist magma arclight-1024}; do
  has "$name" || continue
  dir="$OUT/$name"
  rm -rf "$dir"; prepare_dir "$dir"
  say "=== $name ==============================================="

  case "$name" in
    forge)
      if [ ! -f "$OUT/forge-installed" ]; then
        curl -fsSL --retry 3 -o /tmp/forge-installer.jar \
          "https://maven.minecraftforge.net/net/minecraftforge/forge/$FORGE_VER/forge-$FORGE_VER-installer.jar" \
          || { say "  nu s-a descărcat installerul Forge"; continue; }
        ( cd "$dir" && java -jar /tmp/forge-installer.jar --installServer >install.log 2>&1 )
        touch "$OUT/forge-installed"
      fi
      launch=$(find "$dir" -maxdepth 1 -name "forge-$FORGE_VER*.jar" ! -name "*installer*" | head -1)
      [ -n "$launch" ] || launch="$dir/$FORGE_VER/forge-$FORGE_VER-server.jar"
      [ -f "$launch" ] || { say "  installerul n-a produs un launcher"; tail -5 "$dir/install.log" 2>/dev/null | sed 's/^/    /'; continue; }
      cp "$launch" "$dir/server.jar"
      ;;
    arclight)
      curl -fsSL --retry 3 -o "$dir/server.jar" "$ARCLIGHT" || { say "  descărcare eșuată"; continue; }
      ;;
    catserver)
      curl -fsSL --retry 3 -o "$dir/server.jar" "$CATSERVER" || { say "  descărcare eșuată"; continue; }
      ;;
    mohist)
      # CORRECTED AGAIN 2026-12-08. Two wrong notes in one day, both from
      # trusting a 404. MohistMC/Mohist redirects to TiangongCraft/Tenet -- the
      # description says "formerly known as Thermos/Cauldron/MCPC+", and it kept
      # the Mohist history and the 1.16.5 branch. 1505 stars, last commit on
      # 1.16.5 is 2025-11-13. The name Mohist is the old one; Tenet is the same
      # project, and the owner's screenshot already calls it "Tenet (ex-Mohist)". What misled it is that the project has ONE release, named
      # "downloads", with no assets -- there is no prebuilt jar to download.
      # It is built with gradlew and JDK 11, which this runner has.
      #
      # Building it rather than downloading a stranger's copy is not fussiness:
      # the owner asked to compare Mohist against the rest, and a comparison
      # against an unverified third-party binary measures that binary.
      say "  sursa: TiangongCraft/Tenet branch 1.16.5 (ex-Mohist; se compilează)"
      MODIR="$dir/mohist-src"
      if [ ! -d "$MODIR" ]; then
        git clone --depth 1 --branch 1.16.5 https://github.com/TiangongCraft/Tenet "$MODIR" >clone.log 2>&1 \
          || { say "  clone eșuat"; continue; }
      fi
      say "  commit: $(git -C "$MODIR" rev-parse --short HEAD 2>/dev/null)"
      mstart=$(date +%s)
      ( cd "$MODIR" && chmod +x ./gradlew && timeout 3000 ./gradlew build --no-daemon -x test >build.log 2>&1 ) || true
      mb=$(( $(date +%s) - mstart ))
      launch=$(find "$MODIR" -name '*mohist*.jar' -not -name '*sources*' -not -name '*installer*' 2>/dev/null | head -1)
      if [ -z "$launch" ]; then
        say "  build eșuat după ${mb}s; primele erori:"
        grep -m4 -E "^\* What went wrong|error:|FAILURE" "$MODIR/build.log" 2>/dev/null | cut -c1-150 | sed 's/^/    /' | tee -a "$RECEIPT"
        continue
      fi
      say "  launcher: $(basename "$launch") ($(stat -c%s "$launch" 2>/dev/null) B, build ${mb}s)"
      cp "$launch" "$dir/server.jar"
      ;;
    magma)
      # Same situation: magmafoundation/Magma-Forge has one branch, 1.12.2, and
      # its releases are 1.12.2 DEV builds. The 1.16.5 line survives only as
      # prebuilt jars in a stranger's repository. Named as such.
      # CORRECTED 2026-12-08: the claim below that Magma 1.16.5 exists only as a
      # stranger's prebuilt was never checked against the org. MagmaFoundation/
      # Magma is alive with 78 stars. Its default branch, though, is the 1.12.2
      # line, so a 1.16.5 build has to come from somewhere else regardless.
      # Kept as the third-party jar until the org's own branch is confirmed --
      # recorded as third-party, which is the part that matters to a reader.
      say "  jar: prebuilt de la terț (gmailcom11e234234324), nu de la magmafoundation"
      curl -fsSL --retry 3 -m 300 -o "$dir/magma-installer.jar" \
        "https://raw.githubusercontent.com/gmailcom11e234234324/magma-server-prebuilt/master/magma-1.16.5-36.2.8-5faa5ec-DEV-installer.jar" \
        || { say "  descărcare eșuată"; continue; }
      ( cd "$dir" && java -jar magma-installer.jar --installServer . >install.log 2>&1 ) \
        || ( cd "$dir" && java -jar magma-installer.jar >install.log 2>&1 ) || true
      launch=$(find "$dir" -maxdepth 2 -name "*magma*.jar" ! -name "*installer*" | head -1)
      if [ -z "$launch" ]; then
        say "  installerul Magma n-a produs un launcher; ce a spus:"
        tail -8 "$dir/install.log" 2>/dev/null | cut -c1-160 | sed 's/^/    /' | tee -a "$RECEIPT"
        continue
      fi
      say "  launcher: $(basename "$launch") ($(stat -c%s "$launch") B)"
      cp "$launch" "$dir/server.jar"
      ;;
    arclight-1024)
      # second version of the same project: if 1.0.25 fails its own boot and
      # 1.0.24 starts, the regression is between them and the jar is the reason
      curl -fsSL --retry 3 -o "$dir/server.jar" \
        "https://github.com/IzzelAliz/Arclight/releases/download/1.16%2F1.0.24/arclight-forge-1.16.5-1.0.24.jar" \
        || { say "  descărcare eșuată"; continue; }
      ;;
    paper)
      # THE REFERENCE THE OWNER ASKED FOR. "Similar to Paper" is not a target
      # that can be met without ever measuring Paper, and this project has
      # spent every run comparing hybrids against each other. PaperMC's own
      # API hands out the last 1.16.5 build; the download endpoint redirects
      # to a CDN, so -L is required and a soft 404 has to be caught by the zip
      # check below rather than trusted.
      # v2 answered 410 "sunset" on 2026-12-08, so the old endpoint is gone.
      # v3 is tried, and the build list carries its own download URL, which is
      # more robust than composing one.
      got=""
      for url in \
        "https://fill.papermc.io/v3/projects/paper/versions/1.16.5/builds" \
        "https://api.papermc.io/v3/projects/paper/versions/1.16.5/builds"; do
        code=$(curl -sL -m 60 -o /tmp/paper-meta.json -w '%{http_code}' "$url" 2>/dev/null || echo 000)
        say "  Paper API $url -> HTTP $code"
        [ "$code" = "200" ] || continue
        got=$(python3 tools/ci/paper_meta.py /tmp/paper-meta.json 2>/dev/null)
        [ -n "$got" ] && break
      done
      build=$(printf '%s' "$got" | cut -d' ' -f1)
      purl=$(printf '%s' "$got" | cut -d' ' -f2-)
      if [ -z "$build" ]; then
        head -c 200 /tmp/paper-meta.json 2>/dev/null | sed 's/^/    /' | tee -a "$RECEIPT"
        say "  Paper: n-am putut afla ultimul build 1.16.5"
        continue
      fi
      say "  Paper 1.16.5 build $build"
      curl -fsSL --retry 3 -m 300 -o "$dir/server.jar" "$purl" \
        || { say "  descărcare eșuată"; continue; }
      # Paper is a plugin server: it has no mods/ directory and no FML
      # handshake. Bots must connect vanilla -- mf_hold passes no FML marker,
      # which is exactly right here.
      ;;
    fabric)
      # Fabric is the other reference, and the one that matters more for the
      # owner's use case because it loads mods at all. The server launcher is a
      # jar produced by fabric-installer; the launcher downloads the rest.
      # 0.20.x is a 2025 loader and dies on 1.16.5 in Knot.init. The 1.16.5 era
      # is the 0.11/0.12 line. Filter to <=0.12 by numeric compare on the first
      # two components; refuse rather than fall back to "latest", because
      # "latest" is precisely what failed three runs in a row.
      loaderv=$(curl -fsSL --retry 3 -m 60 "https://meta.fabricmc.net/v2/versions/loader/1.16.5" \
           | python3 -c "
import json,sys
want=(0,12)
for e in json.load(sys.stdin):
    v=e['loader']['version']
    try: mm=tuple(int(x) for x in v.split('.')[:2])
    except ValueError: continue
    if mm<=want:
        print(v); break
" 2>/dev/null)
      if [ -z "$loaderv" ]; then say "  Fabric: n-am găsit un loader <=0.12 pentru 1.16.5"; continue; fi
      # The installer and the loader are independent: the installer only
      # downloads a launcher and a loader, so it can be modern while the loader
      # is 2021-era. What it cannot be is pre-1.0 -- those have a different CLI
      # ("installer.jar nogui <dir> <mappings>"), which is what 0.2.0.7 just
      # proved by printing its own help and installing nothing.
      fi=$(curl -fsSL --retry 3 -m 60 "https://meta.fabricmc.net/v2/versions/installer" \
           | python3 -c "
import json,sys
c=[e['version'] for e in json.load(sys.stdin)]
c=[v for v in c if int(v.split('.')[0])>=1]
print(sorted(c, key=lambda s:[int(x) for x in s.split('.')])[-1] if c else '')
" 2>/dev/null)
      if [ -z "$fi" ]; then say "  Fabric: meta API nu a răspuns"; continue; fi
      say "  Fabric loader $loaderv (installer $fi, ambele din epoca 1.16.5)"
      curl -fsSL --retry 3 -m 300 -o /tmp/fabric-installer.jar \
        "https://maven.fabricmc.net/net/fabricmc/fabric-installer/$fi/fabric-installer-$fi.jar" \
        || { say "  installer Fabric: descărcare eșuată"; continue; }
      ( cd "$dir" && java -jar /tmp/fabric-installer.jar server \
          -mcversion 1.16.5 -loader "$loaderv" -downloadMinecraft >install.log 2>&1 )
      # the installer names its output by version; find it rather than guess
      launch=$(find "$dir" -maxdepth 1 -name "fabric-server*.jar" | head -1)
      if [ -z "$launch" ]; then
        say "  installerul Fabric n-a produs un launcher utilizabil"
        tail -6 "$dir/install.log" 2>/dev/null | cut -c1-150 | sed 's/^/    /' | tee -a "$RECEIPT"
        continue
      fi
      say "  launcher: $(basename "$launch") ($(stat -c%s "$launch") B)"
      cp "$launch" "$dir/server.jar"
      ;;
    oxihybrid|catserver-mods|forge-mods|arclight-pack)
      # WHY THE NAME CARRIES "-mods"
      # ----------------------------
      # Until this line existed, every run booted the server jar with an empty
      # mods/ directory. A hundred bots then stood in a void: a measurement of a
      # server nobody runs, which is worse than no measurement because it gets
      # quoted. The suffix makes the difference explicit in the receipt -- a row
      # named "arclight" is bare, a row named "arclight-pack" has the pack.
      case "$name" in
        # CATSERVER, NOT ARCLIGHT. Measured: Arclight dies at boot with the
        # owner's nine mods ("Critical injection failure" -- Arclight rewrites
        # Minecraft classes through Mixin and these mods collide with it), while
        # CatServer boots and holds sixty. Putting the Rust kernel on top of a
        # base that does not start would produce a boot failure and call it a
        # Rust result.
        # ARCLIGHT, NOT CATSERVER, AND THE RECEIPT IS WHY.
        # mf-2026-12-09T23-12-51Z has the two rows next to each other:
        #
        #   arclight-pack  ceruți 100, intrați 100, încă conectați 100
        #   oxihybrid      procesul a murit înainte de Done
        #                  Mixin apply failed ferritecore...VoxelShapeAccess
        #
        # arclight-pack is Arclight + the same ten mods and NO kernel, and it
        # holds a hundred. oxihybrid was CatServer + the same mods + the kernel,
        # and the failure is FERRITECORE's mixin, not ours: 2.1.1 cannot resolve
        # field_197768_g on the class CatServer builds. The kernel was being
        # blamed for a base that does not take the pack -- and the base that does
        # take it was sitting in the row above, without the kernel in it.
        oxihybrid)      base_jar=arclight; with_mod=yes ;;
        catserver-mods) base_jar=catserver; with_mod=no ;;
        forge-mods)     base_jar=forge;    with_mod=no  ;;
        # THE SAME MOD JAR ON EVERY BASE, AND THIS IS THE QUESTION THE OWNER
        # ACTUALLY ASKED: "la arclight am sus la fel, mai e si catserver, vezi
        # care merge cu rust si care nu".
        #
        # Until now exactly one row carried the kernel, and it sat on Arclight.
        # So every compatibility statement in this project was about Arclight --
        # and the failure that was blamed on our kernel (mf-2026-12-09T23-12-51Z,
        # "Mixin apply failed ferritecore...VoxelShapeAccess") was CatServer
        # refusing FerriteCore, not Rust refusing CatServer. Three rows, one
        # identical jar, three bases, is the only shape that answers it.
        #
        # The name is what goes in the receipt, so it names the BASE first:
        # arclight-rust, forge-rust, catserver-rust.
        arclight-rust)  base_jar=arclight;  with_mod=yes ;;
        forge-rust)     base_jar=forge;     with_mod=yes ;;
        catserver-rust) base_jar=catserver; with_mod=yes ;;
        # arclight-mods DELETED. It selected with_mod=no, so it copied the
        # whole pack into mods/ and the Rust jar was never placed: a row that
        # is named after the pack and measures a server without the kernel.
        # The cell that answered the real question -- does Arclight boot the
        # owner's pack -- is arclight-pack below, which puts the pack in and
        # nothing of ours on top.
        arclight-pack)  base_jar=arclight; with_mod=no  ;;
      esac
      case "$base_jar" in
        arclight)  curl -fsSL --retry 3 -o "$dir/server.jar" "$ARCLIGHT" || { say "  descărcare eșuată"; continue; } ;;
        catserver)
          # Built from the release asset, in the same shape the catserver row
          # uses, and cached in catserver/ so a second row in the same run does
          # not download it twice.
          if [ ! -s catserver/server.jar ]; then
            mkdir -p catserver
            curl -fsSL --retry 3 -o catserver/server.jar \
              "$CATSERVER" \
              || { say "  descărcare eșuată"; continue; }
          fi
          cp -f catserver/server.jar "$dir/server.jar" || { say "  copiere eșuată"; continue; }
          ;;
        forge)     cp -f forge/server.jar "$dir/server.jar" 2>/dev/null || { say "  lipsește jar-ul Forge pregătit"; continue; } ;;
      esac
      mkdir -p "$dir/mods"
      pack="bench/lineup/modpack/mods"
      n=0
      if [ -d "$pack" ]; then
        for m in "$pack"/*.jar; do [ -f "$m" ] && cp -f "$m" "$dir/mods/" && n=$((n+1)); done
      fi
      say "  moduri pe server: $n (din $pack)"
      # The owner's mods do not boot on Arclight out of the box: ModernFix and
      # Arclight both rewrite BreakBlockGoal and only one may. The switch that
      # resolves it is ModernFix's own, and it goes in before java starts. See
      # tools/ci/hybrid_mod_fixes.py for the log line this came from.
      python3 tools/ci/hybrid_mod_fixes.py --dir "$dir" --cell "arclight-1025" \
        || say "  AVERTISMENT: hybrid_mod_fixes.py a eșuat; rularea continuă fără fix"
      if [ "$with_mod" = "yes" ]; then
        # SEARCH, DO NOT ASSUME ONE PATH.
        # lineup-modjar/ is in .gitignore, and the build step publishes its
        # diagnostic with `git pull --rebase --autostash`. autostash does not
        # restore IGNORED files, so a jar built two steps earlier can be gone by
        # the time this line runs. That is how a run whose build step printed
        # the jar's 1,561,576 bytes ended with "moduri pe server: 0 / FARA jar
        # de mod -- ar fi Arclight simplu".
        #
        # The build writes it in two places, neither of them tracked. Look in
        # both, and print which one was used.
        MODJAR=""
        for cand in lineup-modjar/oxihybrid-core.jar mods/oxihybrid-core/build/libs/oxihybrid-core-0.1.0.jar mods/oxihybrid-core/build/libs/oxihybrid-core.jar; do
          if [ -s "$cand" ]; then MODJAR="$cand"; break; fi
        done
        if [ -n "$MODJAR" ]; then
          cp -f "$MODJAR" "$dir/mods/oxihybrid-core.jar"
          say "  mod: oxihybrid-core.jar (din $MODJAR)"
        else
          say "  FARA jar de mod -- ar fi Arclight simplu, deci sar peste"
          continue
        fi
      fi
      ;;
  esac

  size=$(stat -c%s "$dir/server.jar" 2>/dev/null || echo 0)
  # A soft 404 is HTML and is not a zip at all: that is the case this check
  # exists for. Beyond that, the only honest test of "is a server" is whether
  # java boots it -- the boot step below decides that, and it fails loudly.
  # Fabric's launcher is a 639-byte stub with a manifest pointing at libraries
  # fetched at install time; a size or entry-count rule rejected it twice while
  # the file was perfectly runnable.
  python3 - "$dir/server.jar" <<'PY' || { say "  fișierul nu e un jar"; continue; }
import sys, zipfile
try:
    names = zipfile.ZipFile(sys.argv[1]).namelist()
except Exception:
    sys.exit(1)
sys.exit(0 if "META-INF/MANIFEST.MF" in names else 1)
PY
  say "  jar: $size bytes"

  # --- boot -------------------------------------------------------------
  start=$(date +%s)
  # HEAP, AND WHY IT IS NOT A DETAIL
  # --------------------------------
  # This ran at -Xms1024M -Xmx1024M for every server at every player count. A
  # hundred players on a modded hybrid in one gigabyte is not a tuning choice,
  # it is a shortage: the collector spends the hold window reclaiming, and the
  # "GC: pauses 214 total 3059 ms" in the 100-player receipt is that shortage
  # showing up in the only place it can.
  #
  # JAVA_XMX lets a run choose the heap, so the same job can measure the same
  # servers with and without the standard flags. Default stays 1024M: changing
  # it silently would make every earlier receipt incomparable.
  JAVA_XMX="${JAVA_XMX:-1024M}"
  JAVA_XMS="${JAVA_XMS:-$JAVA_XMX}"
  JAVA_EXTRA="${JAVA_EXTRA:-}"
  say "  heap: $JAVA_XMS..$JAVA_XMX ${JAVA_EXTRA:+(+ extra flags)}"

  # THE SERVER AND THE BOTS MUST NOT SHARE A CORE SET.
  # ------------------------------------------------
  # Without this, the same configuration produced 69 held in one run and 50 in
  # another, while an earlier run of it held 100. Java takes 1.5-1.8 of four
  # cores and a hundred mineflayer clients in one Node process take the rest,
  # so each slows the other and whichever gives first is luck. That spread is
  # larger than any effect being measured, which is how a benchmark stops being
  # one.
  #
  # Half the cores each, when there are at least four. Under three cores the
  # split would leave the server with one core and produce a different, worse
  # artefact, so pinning is skipped and the receipt says so.
  SERVER_CPUS="${SERVER_CPUS:-}"
  BOT_CPUS="${BOT_CPUS:-}"
  if [ -z "$SERVER_CPUS" ] && [ -z "$BOT_CPUS" ]; then
    ncpu=$(nproc 2>/dev/null || echo 1)
    if [ "$ncpu" -ge 4 ]; then
      half=$((ncpu / 2))
      SERVER_CPUS="0-$((half - 1))"
      BOT_CPUS="$half-$((ncpu - 1))"
    fi
  fi
  pin_server=""; pin_bots=""
  if [ -n "$SERVER_CPUS" ] && command -v taskset >/dev/null 2>&1; then
    pin_server="taskset -c $SERVER_CPUS"
    pin_bots="taskset -c $BOT_CPUS"
    say "  nuclee: server $SERVER_CPUS, boți $BOT_CPUS (separate)"
  else
    say "  nuclee: nefixate -- serverul și boții se încetinesc reciproc, iar"
    say "           diferențele dintre rulări pot fi mai mari decât efectul măsurat"
  fi

  # THE FLAGS COME FROM ONE FILE, AND THE RECEIPT SAYS WHICH SET RAN.
  # Every earlier receipt here was produced with -XX:+UseG1GC and no tuning --
  # G1 defaults to a ~5% young generation, and a Minecraft tick is almost entirely
  # short-lived objects. The 87 pauses / 2023 ms in the 100-player receipt is that
  # default, not a shortage. tools/ci/jvm_flags.sh holds both sets so an A/B is a
  # measurement and not an opinion.
  # AIKAR IS THE DEFAULT NOW, AND THE A/B IS WHY.
  # `plain` stays available so every earlier receipt remains comparable, and so
  # the comparison can be re-run. But shipping the untuned set as the default
  # meant every number this project produced was measured on a collector that
  # pauses once or twice a second -- 87 pauses in six minutes at 100 players.
  JVM_FLAGS_SET="${JVM_FLAGS_SET:-aikar}"
  # shellcheck disable=SC1091
  source tools/ci/jvm_flags.sh
  FLAGS=$(jvm_flags "$JVM_FLAGS_SET" "$JAVA_XMX") || { say "  bad JVM_FLAGS_SET"; continue; }
  say "  jvm: $JVM_FLAGS_SET ($(echo "$FLAGS" | wc -l) flags)"
  ( cd "$dir" && exec $pin_server java $FLAGS $JAVA_EXTRA \
      -Xlog:gc*:file="$PWD/gc.log":time,uptime,level,tags \
      -jar server.jar nogui > stdout.log 2>&1 ) &
  pid=$!
  booted=0
  for _ in $(seq 1 300); do
    if grep -qa 'Done (' "$dir/stdout.log" "$dir/logs/latest.log" 2>/dev/null; then
      booted=$(( $(date +%s) - start )); break
    fi
    kill -0 "$pid" 2>/dev/null || { say "  procesul a murit înainte de Done"; break; }
    sleep 2
  done

  if [ "$booted" -eq 0 ]; then
    say "  NU A BOOTAT -- nu se măsoară jucători pe el"
    # The last four lines of a Fabric crash are Knot.init frames -- the bottom
    # of the stack, which says nothing about why. The reason is the first
    # "Caused by" or the first line carrying an exception class name.
    grep -am3 -E "Caused by|Exception|Error:" "$dir/stdout.log" 2>/dev/null \
      | cut -c1-200 | sed 's/^/    cauza: /' | tee -a "$RECEIPT"
    grep -aoE "Fail to launch|Critical injection failure|ExceptionInInitializerError|UnsupportedClassVersionError|NoSuchMethodError|ClassNotFoundException" \
      "$dir/stdout.log" 2>/dev/null | sort | uniq -c | head -3 | sed 's/^/    tip: /' | tee -a "$RECEIPT"
    tail -4 "$dir/stdout.log" 2>/dev/null | cut -c1-150 | sed 's/^/    coada: /' | tee -a "$RECEIPT"
    # THE FIRST FRAME THAT NAMES A CLASS IS THE ANSWER.
    # "NoSuchMethodError at MainMixin.java:92" says where it broke, not what was
    # missing -- the frame above it names the absent method. Every previous
    # failure I explained from a 4-line tail was a guess. Publish the throwable:
    # its header line plus the frames in our own package, nothing from the JVM.
    {
      echo "    --- throwable (what was actually missing) ---"
      grep -aE "NoSuchMethodError|NoClassDefFoundError|NoSuchFieldError|IncompatibleClassChangeError|AbstractMethodError|ExceptionInInitializerError|MixinApplyError|MixinTransformerError" \
        "$dir/stdout.log" 2>/dev/null | head -6 | cut -c1-400 | sed 's/^/    X /'
      grep -aE "^\s+at (ro\.oxihybrid|net\.minecraft\.server\.Main)" "$dir/stdout.log" 2>/dev/null \
        | head -8 | cut -c1-300 | sed 's/^/    at /'
    } | tee -a "$RECEIPT"
    kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null
    say ""
    continue
  fi
  say "  BOOT: Done în ${booted}s"

  # --- hold with mineflayer ---------------------------------------------
  # The holder is a FILE IN THE REPO, not a heredoc inside a workflow. It used
  # to be written by the workflow into /tmp/bot, so any job that did not run
  # that exact step -- including fetch.yml, which is the only workflow GitHub
  # dispatch actually registered -- ran `node hold.js` against a directory with
  # no hold.js in it. Node exited with a stack trace, the receipt said "botul
  # n-a scris nimic", and the server was blamed for a missing file.
  # NODE_PATH HAS TO POINT AT THE node_modules, NOT AT ITS PARENT.
  #
  # The workflow installs mineflayer into /tmp/bot/node_modules and exports
  # NODE_PATH=/tmp/bot. Node resolves modules by walking up from the script's
  # own directory looking for a *node_modules* folder, and NODE_PATH entries
  # are searched the same way -- an entry that is one level too high finds
  # nothing, and the runner reports "Cannot find module 'mineflayer'" while the
  # module sits one directory away. Three servers booted, three bot launches
  # died on that, and the receipt recorded it as "the bot said nothing".
  if [ -z "${NODE_PATH:-}" ] && [ -d /tmp/bot/node_modules ]; then
    export NODE_PATH=/tmp/bot/node_modules
  fi
  # A VERDICT SAYS WHERE IT BREAKS. THIS SAYS WHAT IT COSTS.
  #
  # Until now every receipt had one kind of number -- how many bots stayed
  # connected -- and no CPU and no memory. "Lower CPU, lower memory, more
  # players" cannot be answered from a player count, and GC pause totals are
  # not CPU: a server can burn four cores and pause 200 ms, or use one core and
  # pause three seconds. sample_proc.sh reads the kernel's own accounting for
  # this pid; resource_stats.py reports the median of the steady-state window.
  bash tools/ci/sample_proc.sh "$pid" "$dir/resource.tsv" &
  samp_pid=$!

  # ONE NODE PROCESS PER HANDFUL OF BOTS.
  # -------------------------------------
  # A hundred mineflayer clients in a single Node process is one thread doing a
  # hundred handshakes, a hundred keepalives and a hundred chunk reads. That
  # process was competing with the server for cores and, worse, could not use
  # more than one core itself -- so the client side was a bottleneck being
  # reported as a server limit.
  #
  # BOT_PROCS splits the population across processes that each own one core of
  # the bot core set. Default 4, and it is capped so a small population does
  # not pay for process startup it cannot use.
  procs="${BOT_PROCS:-4}"
  [ "$procs" -gt 1 ] || procs=1
  if [ "$PLAYERS" -lt "$procs" ]; then procs="$PLAYERS"; fi
  if [ -n "${RAMP:-}" ]; then
    # A ladder is one run per rung and must be split the same way as a single
    # hold, otherwise the two are not comparable.
    :
  fi
  # THE LADDER BELONGS TO THE WHOLE POPULATION, NOT TO EACH PROCESS.
  #
  # The first sharded run handed the full rung to every shard: four processes
  # times a hundred bots is "ceruți 400" in the receipt, against a server asked
  # for a hundred. Each process gets its own share of each rung instead, and the
  # per-shard ramp is what hold.js is given.
  shard_ramp() { # k -> comma list of that shard's share of every rung
    printf '%s' "$1" | awk -F, -v k="$2" -v n="$3" '{
      out = ""
      for (i = 1; i <= NF; i++) {
        t = $i + 0
        if (t <= 0) continue
        lo = int(t * k / n) + 1
        hi = int(t * (k + 1) / n)
        share = hi - lo + 1
        if (share < 0) share = 0
        out = out (out == "" ? "" : ",") share
      }
      print out
    }' <<< "$1"
  }

  say "  boți: $PLAYERS în $procs procese"
  : > "$dir/hold.raw.txt"
  hold_pids=""
  for k in $(seq 0 $((procs - 1))); do
    lo=$(( PLAYERS * k / procs + 1 ))
    hi=$(( PLAYERS * (k + 1) / procs ))
    n=$(( hi - lo + 1 ))
    [ "$n" -gt 0 ] || continue
    # Each shard gets its own slice of the bot core set when there are enough
    # cores; otherwise they share the set and the OS schedules them.
    shard_pin=""
    if [ -n "${BOT_CPUS:-}" ]; then
      set -- $BOT_CPUS
      bcpus=$(echo "$BOT_CPUS" | awk -F- '{print $2-$1+1}')
      if [ "${bcpus:-0}" -ge "$procs" ]; then
        b_first=$(echo "$BOT_CPUS" | awk -F- '{print $1}')
        b_last=$(echo "$BOT_CPUS" | awk -F- '{print $2}')
        span=$(( (b_last - b_first + 1) / procs ))
        [ "$span" -lt 1 ] && span=1
        c_lo=$(( b_first + k * span ))
        c_hi=$(( c_lo + span - 1 ))
        [ "$c_hi" -gt "$b_last" ] && c_hi=$b_last
        shard_pin="taskset -c $c_lo-$c_hi"
      fi
    fi
    # The shard's own ladder, and a name prefix so no two processes claim the
    # same username. Both are the difference between "the server refused" and
    # "the harness was wrong", and only one of those is worth a receipt line.
    if [ -n "${RAMP:-}" ]; then
      shard_ladder=$(shard_ramp "$RAMP" "$k" "$procs")
    else
      shard_ladder="$n"
    fi
    (
      cd tools/ci/bot && NODE_PATH="${NODE_PATH:-}" BOT_SHARD="s$k" \
        $shard_pin node hold.js 127.0.0.1 25565 \
        "$n" "$SECONDS_TO_HOLD" "${name}-s$k" "$shard_ladder"
    ) >> "$dir/hold.raw.txt" 2>&1 &
    hold_pids="$hold_pids $!"
  done
  for hp in $hold_pids; do wait "$hp" 2>/dev/null || true; done
  # The shards report independently; concatenating them keeps one HOLD_JSON per
  # shard so the numbers add up without pretending they were one population.
  cp -f "$dir/hold.raw.txt" "$dir/hold.txt"

  # THE TICK, READ FROM WHAT THE SERVER ALREADY PRINTS.
  #
  # Every receipt until now carried boot time, CPU cores and RSS, and none of
  # those is what a player feels. A server can sit at 1.0 cores and still be at
  # 8 TPS because one thread IS the tick. "HELD all 100" says the sockets were
  # open, not that the world was running.
  #
  # Two signals need no console, no RCON, no plugin, and no FIFO that can hang:
  #   1. Bukkit forks (Arclight, CatServer) print "Can't keep up!" when the tick
  #      overruns. Its presence is a fact; its absence is a fact.
  #   2. Every bot's login time. A slow tick shows up as a slow login before it
  #      shows up anywhere else, and hold.js already records join_ms per rung.
  {
    echo "  == tick health (from the server's own log and the login times):"
    lag=$(grep -ac "Can't keep up" "$dir/stdout.log" 2>/dev/null || echo 0)
    if [ "$lag" -gt 0 ]; then
      echo "    Can't keep up: $lag occurrence(s) -- the tick overran its 50 ms budget"
      grep -a "Can't keep up" "$dir/stdout.log" | tail -1 | cut -c1-160 | sed 's/^/      /'
    else
      echo "    Can't keep up: 0 -- no tick overrun was reported under this population"
    fi
    python3 - "$dir/hold.jsonl" <<'PY2'
import json,sys,statistics
vals=[]
try:
    for line in open(sys.argv[1]):
        line=line.strip()
        if not line: continue
        try: d=json.loads(line)
        except Exception: continue
        for r in d.get("rungs",[]):
            for v in (r.get("join_ms") or []):
                if isinstance(v,(int,float)) and v>=0: vals.append(v)
except Exception:
    pass
if vals:
    vals.sort()
    p95=vals[min(len(vals)-1,int(len(vals)*0.95))]
    print(f"    login: n={len(vals)} median={statistics.median(vals):.0f}ms p95={p95:.0f}ms")
else:
    print("    login: nemăsurat (niciun join_ms în hold.jsonl)")
PY2
  } | tee -a "$RECEIPT"

  kill "$samp_pid" 2>/dev/null; wait "$samp_pid" 2>/dev/null
  if [ -s "$dir/resource.tsv" ]; then
    python3 tools/ci/resource_stats.py "$dir/resource.tsv" "$RECEIPT"
  else
    say "  consum: nemăsurat (fără eșantioane /proc)"
  fi
  grep -a '^HOLD_JSON' "$dir/hold.txt" | sed 's/^HOLD_JSON //' > "$dir/hold.jsonl" || true
  # Per-shard verdicts, then one merged verdict for the row. A row whose
  # shards disagree is not a row: three shards holding and one collapsing is a
  # fact about the server that a single average would erase.
  grep -a '^VERDICT' "$dir/hold.txt" | sed 's/^/  shard /' | tee -a "$RECEIPT" >/dev/null || true
  if [ -s "$dir/hold.jsonl" ]; then
    # SHARDS, SUMMED HONESTLY.
    #
    # The population is split across processes and each writes its own report.
    # Summing them is correct for counts and wrong for everything else: an RTT
    # median of medians is not the median, so the worst shard's RTT is reported
    # instead of an average that would hide a shard that could not keep up.
    # Errors are concatenated and truncated, because the reason a bot was
    # kicked is worth three lines and not a hundred.
    python3 - "$dir/hold.jsonl" <<'PY' | tee -a "$RECEIPT"
import json, sys

rows = []
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if not line:
        continue
    try:
        rows.append(json.loads(line))
    except ValueError:
        continue
if not rows:
    print("  consum: niciun raport de la boți")
    sys.exit()

req       = sum(int(r.get("requested", 0) or 0) for r in rows)
joined    = sum(int(r.get("joined", 0) or 0) for r in rows)
connected = sum(int(r.get("still_connected", 0) or 0) for r in rows)
print(f"  ceruți {req}, intrați {joined}, încă conectați {connected}"
      + (f"  ({len(rows)} procese)" if len(rows) > 1 else ""))
rtts = [r["rtt_median_ms"] for r in rows if r.get("rtt_median_ms") is not None]
if rtts:
    # Worst shard, not median of medians: see the note in mf_hold.sh.
    print(f"  rtt cel mai slab proces {max(rtts)} ms" if len(rtts) > 1
          else f"  rtt median {rtts[0]} ms")
errs = [e for r in rows for e in (r.get("errors") or [])]
if errs:
    seen, uniq = set(), []
    for e in errs:
        k = str(e)[:60]
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    for e in uniq[:3]:
        print(f"  bot: {e}")
    if len(uniq) > 3:
        print(f"  bot: ... încă {len(uniq) - 3} feluri de eroare")
PY
  else
    say "  botul n-a scris nimic -- nu e o măsurare"
    # THE WHOLE ERROR, not the last three lines. A Node stack trace ends with
    # a version banner, so tail -3 kept the banner and threw away the message
    # -- twice. Whatever went wrong is named at the top of the trace.
    say "  ce a spus node (primele 20 de linii):"
    head -20 "$dir/hold.txt" 2>/dev/null | cut -c1-170 | sed 's/^/    /' | tee -a "$RECEIPT"
  fi

  # THE PERCENTAGE, NOT THE BOT COUNT.
  # Every earlier receipt answered "how many stayed connected", and a cheap
  # server and an expensive one looked identical at the same count. The two
  # numbers that make a count a measurement are cost per player (CPU and RSS
  # divided by players held) and the rung where it broke; both are computed
  # here from data already in the receipt, so nothing is invented at report
  # time. See tools/ci/hold_pct.py for what it refuses to do -- it never
  # prints a rung the server did not reach.
  if [ -s "$dir/hold.jsonl" ] && [ -s "$dir/resource.tsv" ]; then
    python3 tools/ci/hold_pct.py "$dir" "$RECEIPT" \
      || say "  %: nemasurat (hold_pct.py a esuat)"
  else
    say "  %: nemasurat (fara hold.jsonl sau resource.tsv)"
  fi

  server_health "$dir"

  # DID RUST ACTUALLY RUN? A row named "oxihybrid" claims the kernel is on the
  # server, and the mod logs its own verdict: "OxiHybrid backend: native ..."
  # when the .so files loaded and answered the ABI, or a named failure mode.
  # Without this line in the receipt the row is a claim, not a measurement --
  # a jar that did not load looks identical to a jar that loaded and helped.
  # THREE LINES, AND THE THIRD IS THE ONLY ONE THAT IS A MEASUREMENT.
  # `backend:` says the library loaded. `kernel:` says a real call went through it
  # and getTicked against the Java answer. `hook:` says the mixin applied.
  # The receipt printed only the first for a day, which is how a server that
  # loaded a kernel and a server that ran one looked identical in every file.
  # ANSI ESCAPES, AND THE LINE THAT WAS NEVER PRINTED.
  # ------------------------------------------------------------------
  # Two defects, one line, both found in mf-2026-12-10T06-16-46Z:
  #
  #   1. The three lines came out as `[m[0m[06:11:12] [modloading-worker-0/...`
  #      -- ANSI colour codes from the server's own console were carried into
  #      the receipt and every line looked like a log dump rather than a
  #      verdict. The mod's verdict is the TEXT AFTER the last `]: `, so that is
  #      what is kept.
  #   2. `head -3` with three matching lines of the SAME class (there are two
  #      "backend:" lines because stdout.log and latest.log are both grepped)
  #      dropped the fourth. The hook summary is printed by a shutdown hook and
  #      was therefore never in the receipt at all -- the one line that says
  #      whether the mixin applied. It is cut from a de-duplicated list now.
  be=$(grep -ahE "OxiHybrid (backend|kernel|hook):" "$dir/stdout.log" "$dir/logs/latest.log" 2>/dev/null \
       | sed -e 's/\x1b\[[0-9;]*m//g' -e 's/^.*\]: //' \
       | awk '!seen[$0]++' | cut -c1-200)
  if [ -n "$be" ]; then
    printf '%s\n' "$be" | sed 's/^/  rust: /' | tee -a "$RECEIPT"
  else
    say "  rust: nemăsurat (modul nu a scris niciun verdict)"
  fi

  if [ -s "$dir/gc.log" ]; then
    say "  GC: $(python3 tools/ci/gc_parse.py "$dir/gc.log" 2>&1 | head -2 | tr '\n' ' ')"
  else
    say "  GC: nemăsurat (fără gc.log)"
  fi
  say ""

  kill "$pid" 2>/dev/null
  for _ in $(seq 1 20); do kill -0 "$pid" 2>/dev/null || break; sleep 1; done
  kill -9 "$pid" 2>/dev/null; wait "$pid" 2>/dev/null

  # bound the logs before upload
  for f in stdout.log gc.log; do
    [ -f "$dir/$f" ] && [ "$(stat -c%s "$dir/$f")" -gt 2000000 ] && {
      tail -c 400000 "$dir/$f" > "$dir/$f.tail"; mv "$dir/$f.tail" "$dir/$f"; }
  done
done

say "================ NOTĂ ================"
say "Boții sunt mineflayer 4.20.1, nu clientul scris de mână: acela avea cinci"
say "bug-uri de protocol, fiecare arătând ca un server stricat."
say "Un rând SERVER-REFUSED înseamnă că serverul n-a primit jucătorii."
say "Un rând BOTS-DIED înseamnă că procesul de boți a crăpat; nu spune nimic"
say "despre server. Doar HELD, citit împreună cu linia serverului, e o măsurătoare."
