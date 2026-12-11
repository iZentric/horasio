#!/usr/bin/env bash
# Serverul care sta pornit. Pornit de live.yml cu setsid, nu de systemd,
# pentru ca runner-ul nu e root si pentru ca un job GitHub nu poate gazdui
# un proces de 24h -- dar un proces detasat, da.
#
# Restart la iesire, cu numaratoare si motiv. Un server care reporneste de
# noua ori intr-o noapte e o informatie; unul care reporneste in tacere e un
# mister. Exact lectia de pe 6 decembrie: un diagnostic care nu poate
# raspunde e mai rau decat lipsa lui.
set -uo pipefail
cd "$(dirname "$0")"

FLAGS="${OXI_FLAGS:--Xms4G -Xmx4G -XX:+UseG1GC -XX:MaxGCPauseMillis=50 -Dlog4j2.formatMsgNoLookups=true -Dfile.encoding=UTF-8}"
JAR="${OXI_JAR:-catserver.jar}"
# Calea catre java vine din live.yml: Java 8 pentru 1.16.5, nu Java 21.
# Masina are 21 si serverul moare la primul mixin cu 21 (ASM citeste pana
# la versiunea 61 de clasa; 21 scrie 65).
JAVA="${OXI_JAVA:-$(cat java-path 2>/dev/null || echo java)}"
MAX_STARTS="${OXI_MAX_STARTS:-20}"

echo "[watchdog $(date -u +%FT%TZ)] flags: $FLAGS"
echo "[watchdog $(date -u +%FT%TZ)] jar:   $JAR ($(stat -c%s "$JAR" 2>/dev/null || echo '?') bytes)"

n=0
while :; do
  n=$((n + 1))
  echo "[watchdog $(date -u +%FT%TZ)] start #$n"
  # shellcheck disable=SC2086 # FLAGS se imparte intentionat in argumente
  "$JAVA" $FLAGS -jar "$JAR" nogui >> live.log 2>&1
  rc=$?
  echo "[watchdog $(date -u +%FT%TZ)] exited rc=$rc after start #$n"

  # Iesire curata = cineva a cerut stop. Nu se reporneste.
  if [ "$rc" -eq 0 ]; then
    echo "[watchdog] clean stop; not restarting"
    break
  fi

  # O bucla de porniri esuate e mai rea decat un server oprit: consuma CPU,
  # scrie in log si ascunde motivul. Se opreste si spune de ce.
  if [ "$n" -ge "$MAX_STARTS" ]; then
    echo "[watchdog] $MAX_STARTS starts and still failing; giving up rather than thrashing"
    break
  fi

  # OOP-ul de memorie e singurul caz in care asteptarea scurta nu ajuta:
  # heap-ul nu se elibereaza daca pornim imediat.
  if [ "$rc" -eq 137 ] || [ "$rc" -eq 143 ]; then
    echo "[watchdog] killed (rc=$rc) -- likely OOM or a signal; waiting 60s"
    sleep 60
  else
    sleep 10
  fi
done
