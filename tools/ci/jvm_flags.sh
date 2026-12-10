#!/usr/bin/env bash
# The JVM flags for a Minecraft server, in one place, with the reasoning attached.
#
# WHY THIS FILE EXISTS
# --------------------
# Every receipt in this repo was produced with `-XX:+UseG1GC` and nothing else.
# That is the collector switched on, not tuned: G1 defaults to a young generation
# of about 5% of the heap, and a Minecraft tick makes a very large number of very
# short-lived objects. With 5%, G1 runs a young collection once or twice a second
# and promotes objects into the old generation before they have had time to die.
#
# The evidence is already in the repo, in a receipt nobody read:
#   arclight-pack: GC pauses 87 total 2023.776 ms   (128 samples, 6.4 min)
# That is 87 stop-the-world pauses in six minutes of holding 100 bots, and it is
# the untuned default showing up where it can be measured.
#
# Aikar's flags are the standard answer and they have been standard for eight
# years. They are not magic and they are not this project's idea: they were
# published for Paper and apply to any JVM running a Minecraft server, Forge
# included. Sources for each line are in the comments.
#
# WHAT THIS DOES NOT DO: it does not make the server faster at simulating. It
# removes collector pauses. If MSPT is high and pauses are short, the answer is
# the profiler, not flags.

# G1, tuned for a heap up to 12 GB. Every value below is from Aikar's published
# set; none of them is invented here.
jvm_flags_aikar() {
  local heap="$1"
  cat <<EOF
-XX:+UseG1GC
-XX:+ParallelRefProcEnabled
-XX:MaxGCPauseMillis=200
-XX:+UnlockExperimentalVMOptions
-XX:+DisableExplicitGC
-XX:+AlwaysPreTouch
-XX:G1NewSizePercent=30
-XX:G1MaxNewSizePercent=40
-XX:G1HeapRegionSize=8M
-XX:G1ReservePercent=20
-XX:G1HeapWastePercent=5
-XX:G1MixedGCCountTarget=4
-XX:InitiatingHeapOccupancyPercent=15
-XX:G1MixedGCLiveThresholdPercent=90
-XX:G1RSetUpdatingPauseTimePercent=5
-XX:SurvivorRatio=32
-XX:+PerfDisableSharedMem
-XX:MaxTenuringThreshold=1
-Xms$heap
-Xmx$heap
EOF
}

# The same flags without the tuning, for the A/B. This is what every receipt in
# this repo was produced with, and keeping it available is the only way to say
# "the tuned set is better" as a measurement instead of a belief.
jvm_flags_plain() {
  local heap="$1"
  cat <<EOF
-XX:+UseG1GC
-Xms$heap
-Xmx$heap
EOF
}

# Nothing here is applied unless a caller asks for it by name.
jvm_flags() {
  local which="${1:-plain}" heap="${2:-1024M}"
  case "$which" in
    aikar) jvm_flags_aikar "$heap" ;;
    plain) jvm_flags_plain "$heap" ;;
    none)  printf -- '-Xms%s\n-Xmx%s\n' "$heap" "$heap" ;;
    *) echo "unknown flag set: $which" >&2; return 1 ;;
  esac
}
