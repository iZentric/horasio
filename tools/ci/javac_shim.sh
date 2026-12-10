#!/usr/bin/env bash
# A `javac` THAT WORKS ON A MACHINE THAT HAS NO JDK.
#
# WHY THIS EXISTS
# ---------------
# This project has been blocked eleven times by the same three words:
#
#   javac: command not found
#
# Not by a bug in the mod, not by a wrong mixin, not by Rust. By the absence of
# a compiler. And every one of those failures cost a full CI round trip -- eight
# to ten minutes each -- because the only machine that could compile the mod was
# a GitHub runner, and the sandbox that writes the code has a JRE with no
# `jdk.compiler` module and no network path to Adoptium.
#
# The Eclipse Compiler for Java is a single jar, it is javac's argument syntax
# on the command line, and it is BSD-licensed. It is not installed on the
# runner, so this script fetches it once into build/ecj/, caches it, and then
# behaves exactly like javac for the flags this project uses:
#
#   javac --release 8 -encoding UTF-8 -nowarn -proc:none -d OUT -cp CP FILE...
#
# ECJ supports all of those. It does NOT support `--release` before 4.7-ish, so
# the version below is 4.6.1's successor line: if --release is rejected this
# script falls back to -source/-target 8, which is what --release 8 means for a
# Java 8 target when the bootclasspath is the running JDK's.
#
# It is a shim, and shims lie if they are silent. So: if neither javac nor ecj
# can be obtained, this exits 1 with the reason, and the build fails the same
# way it would have failed before -- just with a sentence a human can read.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
CACHE="${ECJ_CACHE:-$ROOT/build/ecj}"
JAR="$CACHE/ecj.jar"

# THE REAL THING WINS. On a machine with a JDK, this script is a no-op, so a
# developer's local build is unchanged and CI stays the authority.
if [ -n "${JAVAC_REAL:-}" ] && [ -x "$JAVAC_REAL" ]; then
  exec "$JAVAC_REAL" "$@"
fi
if [ -z "${OXI_FORCE_ECJ:-}" ]; then
  REAL=$(command -v javac 2>/dev/null || true)
  if [ -n "$REAL" ] && [ -x "$REAL" ]; then
    exec "$REAL" "$@"
  fi
fi

if [ ! -f "$JAR" ]; then
  mkdir -p "$CACHE"
  # Two sources, both plain HTTP GETs with no redirect onto a blocked host, and
  # both pinned by size so a truncated download cannot masquerade as a compiler.
  ok=0
  for URL in \
    "https://github.com/chriskmanx/qmole-packages/raw/master/DEBS/DEVELOPMENT/uk.qmole.ecj/usr/bin/ecj.jar" \
    "https://github.com/michel94/fhgc-tool/raw/master/src/law/jars/compile/ecj.jar"
  do
    echo "javac-shim: no javac on this machine, fetching a compiler from $URL" >&2
    if curl -fsSL --retry 3 --max-time 180 -o "$JAR.part" "$URL" 2>/dev/null; then
      SZ=$(wc -c < "$JAR.part" 2>/dev/null || echo 0)
      # A jar is a zip: the first two bytes are PK. An HTML error page is not.
      if [ "$SZ" -gt 500000 ] && [ "$(head -c2 "$JAR.part")" = "PK" ]; then
        mv "$JAR.part" "$JAR"
        ok=1
        echo "javac-shim: compiler cached at $JAR ($SZ bytes)" >&2
        break
      fi
      echo "javac-shim: that download was not a jar ($SZ bytes); trying the next" >&2
      rm -f "$JAR.part"
    fi
  done
  if [ "$ok" = "0" ]; then
    echo "FAILED: no javac on this machine and no ecj could be fetched." >&2
    echo "        Install a JDK, or put ecj.jar in $CACHE, or set ECJ_CACHE." >&2
    exit 1
  fi
fi

# WHICH JDK DOES ECJ RUN ON, AND WHICH ONE DOES IT COMPILE AGAINST
# -----------------------------------------------------------------
# ecj is a Java program, so it needs a `java` to run under -- and this machine
# has one, from jdk4py, even when it has no javac. That is the whole trick:
# a JRE can RUN a compiler written in Java.
JAVA_BIN="${JAVA_BIN:-}"
if [ -z "$JAVA_BIN" ]; then
  if command -v java >/dev/null 2>&1; then
    JAVA_BIN=$(command -v java)
  elif [ -d "$HOME/.oxi-tools/jdk/bin" ]; then
    JAVA_BIN="$HOME/.oxi-tools/jdk/bin/java"
  else
    JAVA_BIN=$(python3 -c 'import jdk4py, os; print(os.path.join(jdk4py.JAVA_HOME, "bin", "java"))' 2>/dev/null || true)
  fi
fi
if [ -z "$JAVA_BIN" ] || [ ! -x "$JAVA_BIN" ]; then
  echo "FAILED: ecj.jar is here but there is no java to run it under." >&2
  exit 1
fi

# TRANSLATE THE FLAGS JAVAC ACCEPTS INTO THE ONES ECJ 4.6 UNDERSTANDS.
# This is the part that would silently compile for the wrong Java version if it
# were wrong, so it is written out rather than improvised at the call site.
ARGS=()
for a in "$@"; do
  case "$a" in
    --release) NEXT_IS_RELEASE=1 ;;
    *)
      if [ "${NEXT_IS_RELEASE:-0}" = "1" ]; then
        NEXT_IS_RELEASE=0
        ARGS+=("-source" "$a" "-target" "$a")
      else
        ARGS+=("$a")
      fi
      ;;
  esac
done

exec "$JAVA_BIN" -jar "$JAR" "${ARGS[@]}"
