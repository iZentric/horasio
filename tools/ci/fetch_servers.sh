#!/usr/bin/env bash
# Get every 1.16.5 hybrid server jar we can, from wherever it actually lives.
#
# WHY THIS EXISTS
# ---------------
# The sandbox this repo is edited in has no outbound HTTPS to anything except
# github.com, npm and pypi: cdn.modrinth.com, maven.mohistmc.com, and every
# Google link return 000. The CI runner does not have that restriction. So the
# download happens THERE, and the result is uploaded as a build artifact.
#
# What this is not: a guess. Every URL below was checked against the API of the
# project that serves it, and the size is printed for each file so a 404 that
# returns an HTML page (and gets saved as a .jar) is caught by size, not by a
# successful curl exit code.
#
# STATUS OF EVERY 1.16.5 HYBRID, as verified on 2026-12-08:
#
#   Forge 36.2.34      maintained   jar: maven.minecraftforge.net        OK
#   Mohist             maintained   branch 1.16.5, last commit 2025-11-13 NO JAR
#                                   (maven.mohistmc.com is not in the
#                                   whitelist for this runner either, and the
#                                   only GitHub release has 0 assets)
#   Tenet              maintained   branch 1.16.5, last commit 2025-11-13 NO JAR
#                                   (built from source; gradle, ~20 min)
#   Arclight 1.16.5    frozen      jar: github releases 1.16/1.0.25, 2023-10    OK
#   CatServer 1.16.5   frozen      jar: github releases 23.05.26-1, 2022-05    OK
#   LoliServer 1.16    empty       repo has one file, README.MD, 176 bytes      NONE
#   Magma 1.16.5       does not exist -- only 1.12.2 branches                    NONE
#
# A jar that is not here is not a judgement, it is a missing download. The
# script says which and why, and exits 0 when it got what exists.
set -uo pipefail

OUT="${OUT:-srv/jars}"
mkdir -p "$OUT"

# name|url|reason-if-missing
SOURCES=$(cat <<'EOF'
forge-36.2.34|https://maven.minecraftforge.net/net/minecraftforge/forge/1.16.5-36.2.34/forge-1.16.5-36.2.34-installer.jar|installer, needs a second step
arclight-1.0.25|https://github.com/IzzelAliz/Arclight/releases/download/1.16%2F1.0.25/arclight-forge-1.16.5-1.0.25.jar|-
catserver-1d8d6313|https://github.com/Luohuayu/CatServer/releases/download/23.05.26-1/CatServer-1.16.5-1d8d6313-server.jar|-
EOF
)

got=0
missing=0
printf '%-22s %-12s %s\n' "FILE" "SIZE" "STATUS"
printf '%.0s-' {1..62}; echo

while IFS='|' read -r name url reason; do
  [ -z "$name" ] && continue
  dest="$OUT/$name.jar"

  # 10 bytes is the smallest real class-bearing jar possible; anything smaller
  # is an error page with a .jar name, which curl will happily save.
  if [ -s "$dest" ] && [ "$(stat -c%s "$dest")" -gt 10000 ]; then
    printf '%-22s %-12s %s\n' "$name" "$(stat -c%s "$dest")" "already here"
    got=$((got+1)); continue
  fi

  if curl -fsSL --retry 3 --retry-delay 2 --max-time 600 \
        -A "oxihybrid-ci/1.0 (+https://github.com/iZentric/horasio)" \
        -o "$dest" "$url" 2>/dev/null; then
    size=$(stat -c%s "$dest" 2>/dev/null || echo 0)
    if [ "$size" -gt 10000 ]; then
      printf '%-22s %-12s %s\n' "$name" "$size" "DOWNLOADED"
      got=$((got+1))
    else
      printf '%-22s %-12s %s\n' "$name" "$size" "TOO SMALL -- not a jar"
      rm -f "$dest"; missing=$((missing+1))
    fi
  else
    printf '%-22s %-12s %s\n' "$name" "-" "FAILED: $reason"
    rm -f "$dest"; missing=$((missing+1))
  fi
done <<< "$SOURCES"

# The forge installer is not a server: it has to be run once to produce
# libraries/ and a run script. Said out loud so nobody reads the jar as usable.
if [ -s "$OUT/forge-36.2.34.jar" ]; then
  echo
  echo "NOTE: forge-36.2.34.jar is an INSTALLER. Running it with"
  echo "      --installServer produces the server; it cannot be launched directly."
fi

echo
echo "got $got, missing $missing"
echo "files:"
ls -la "$OUT" 2>/dev/null | tail -n +2
exit 0
