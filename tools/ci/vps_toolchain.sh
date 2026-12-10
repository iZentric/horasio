#!/usr/bin/env bash
# The toolchain this measurement needs, put in $HOME, without sudo.
#
# Why this file exists
# --------------------
# The first three runs on the VPS runner died with exit 127 and the log, once it
# was finally readable, said exactly this:
#
#   cargo  MISSING
#   rustc  MISSING
#   java   /usr/bin/java
#   javac  MISSING      <-- a JRE, not a JDK
#   node   MISSING
#
# That is not a broken measurement, it is a machine that runs Minecraft servers
# and nothing else. The friend's VPS is not ours: no apt, no sudo, no system
# packages, no service files, no touching the shell profile of the runner user
# beyond one line appended idempotently.
#
# So everything is fetched into $HOME/.oxi-tools and $HOME/.cargo, used from
# there, and left in place for next time. If the tools are already present
# anywhere on disk, they are used as they are -- nothing is installed twice and
# nothing is ever installed if an existing one will do.
#
# Every action prints one line so the receipt says what happened.
set -uo pipefail

TOOLS="${OXI_TOOLS:-$HOME/.oxi-tools}"
mkdir -p "$TOOLS"
say() { echo "[toolchain] $*"; }

# ---------------------------------------------------------------- disk guard
# rustup + a JDK + node is roughly 1.5 GB. Refusing early is better than filling
# the friend's disk: this machine also runs his game servers.
FREE_MB=$(df -Pm "$HOME" | awk 'NR==2{print $4}')
say "free on $HOME: ${FREE_MB} MB"
if [ "${FREE_MB:-0}" -lt 3000 ]; then
  say "REFUZ: sub 3000 MB liberi. Nu instalez nimic; masuratoarea are nevoie de ~1.5 GB."
  exit 1
fi

# ------------------------------------------------------------ find, or fetch
# javac first: /usr/bin/java exists but the JDK half does not, which is the
# failure that actually stopped the build.
find_tool() { # name, then candidate globs
  local name="$1"; shift
  command -v "$name" >/dev/null 2>&1 && { command -v "$name"; return 0; }
  local c
  for c in "$@"; do
    [ -x "$c" ] && { echo "$c"; return 0; }
  done
  return 1
}

JAVAC=$(find_tool javac /usr/lib/jvm/*/bin/javac /opt/*/bin/javac /usr/local/*/bin/javac "$TOOLS"/jdk*/bin/javac 2>/dev/null)
if [ -z "$JAVAC" ] || [ ! -x "$JAVAC" ]; then
  say "javac: absent. Descarc Temurin 17 in $TOOLS (fara sudo, fara pachete de sistem)."
  URL="https://api.adoptium.net/v3/binary/latest/17/ga/linux/x64/jdk/hotspot/normal/eclipse"
  curl -fsSL --retry 3 --max-time 900 -o "$TOOLS/jdk.tgz" "$URL" || { say "ESEC: nu am putut descarca JDK-ul"; exit 1; }
  mkdir -p "$TOOLS/jdk" && tar -xzf "$TOOLS/jdk.tgz" -C "$TOOLS/jdk" --strip-components=1 || { say "ESEC: arhiva JDK nu s-a dezarhivat"; exit 1; }
  rm -f "$TOOLS/jdk.tgz"
  JAVAC="$TOOLS/jdk/bin/javac"
  [ -x "$JAVAC" ] || { say "ESEC: javac tot nu exista dupa dezarhivare"; exit 1; }
  say "javac: $("$JAVAC" -version 2>&1)"
else
  say "javac: exista deja la $JAVAC"
fi
export JAVA_HOME="$(dirname "$(dirname "$JAVAC")")"
export PATH="$JAVA_HOME/bin:$PATH"

JAVA=$(command -v java || echo "$JAVA_HOME/bin/java")
# A TOOLCHAIN WITHOUT A JDK IS NOT A TOOLCHAIN.
# ---------------------------------------------
# The step reported success for nine runs while no java existed on the machine.
# Everything downstream then "measured" a server that never started. If the JVM
# is missing, this step fails -- loudly, here, where the cause is obvious.
if [ ! -x "$JAVA" ]; then
  say "ESEC: java lipseste dupa instalare (JAVA_HOME=$JAVA_HOME)"
  ls -la "$JAVA_HOME/bin" 2>&1 | head -5
  exit 4
fi
say "java:  $("$JAVA" -version 2>&1 | head -1)  ($JAVA)"
# The mod is compiled with --release 8 and the server must boot on this JVM.
# If it is not a JDK 17, say so loudly but keep going: the build will tell.

# ------------------------------------------------------------ a C linker
# `cargo build --release` on a machine with a JDK and no build tools says:
#   error: linker `cc` not found
# and stops at the first crate. rustc needs a system linker to produce a cdylib;
# it does not bundle one, and it cannot link without one. Checked before rustup,
# because installing Rust on a machine that cannot link anything is a downloaded
# toolchain that fails one step later.
CCBIN=$(find_tool cc /usr/bin/cc /usr/bin/gcc /usr/bin/clang "$TOOLS"/zig/zig)
if [ -z "$CCBIN" ] || [ ! -x "$CCBIN" ]; then
  say "cc: absent. Descarc zig 0.13 si il folosesc ca linker (fara sudo, fara pachete)."
  ZV="0.13.0"
  curl -fsSL --retry 3 --max-time 600 -o "$TOOLS/zig.tar.xz" \
    "https://ziglang.org/download/$ZV/zig-linux-x86_64-$ZV.tar.xz" \
    || { say "ESEC: zig nu s-a descarcat"; exit 1; }
  mkdir -p "$TOOLS/zig" && tar -xJf "$TOOLS/zig.tar.xz" -C "$TOOLS/zig" --strip-components=1 \
    || { say "ESEC: arhiva zig nu s-a dezarhivat"; exit 1; }
  rm -f "$TOOLS/zig.tar.xz"
  CCBIN="$TOOLS/zig/zig"
  [ -x "$CCBIN" ] || { say "ESEC: zig tot nu exista"; exit 1; }
  # A wrapper named `cc`, because that is the name rustc looks for by default
  # and it does not read CC for every target. -target keeps zig on glibc 2.17,
  # the oldest the server's own distribution is likely to satisfy, so the .so
  # loads on the machine that built it and on older ones.
  mkdir -p "$TOOLS/bin"
  cat > "$TOOLS/bin/cc" <<WRAP
#!/bin/sh
exec "$CCBIN" cc -target x86_64-linux-gnu.2.17 -fno-sanitize=all "\$@"
WRAP
  chmod +x "$TOOLS/bin/cc"
  export PATH="$TOOLS/bin:$PATH"
  say "cc: $("$TOOLS/bin/cc" --version 2>&1 | head -1) (zig, wrapper in $TOOLS/bin)"
else
  say "cc: exista deja la $CCBIN"
fi
# Prove it links a trivial file, with the same command cargo will run. A
# toolchain that is present but cannot link is worse than an absent one: it
# fails five minutes into a build instead of here.
printf 'int main(void){return 0;}' > "$TOOLS/t.c"
if "$TOOLS/bin/cc" "$TOOLS/t.c" -o "$TOOLS/t.bin" >"$TOOLS/t.log" 2>&1; then
  say "cc links a test binary: yes"
else
  say "cc links a test binary: NO -- $(head -3 "$TOOLS/t.log")"
  say "REFUZ: un linker care nu leaga nimic ar pierde cinci minute din build."
  exit 1
fi

CARGO=$(find_tool cargo "$HOME/.cargo/bin/cargo" "$TOOLS"/cargo/bin/cargo)
if [ -z "$CARGO" ] || [ ! -x "$CARGO" ]; then
  say "cargo: absent. Instalez rustup in \$HOME/.cargo, profil minimal, fara sudo."
  # --no-modify-path: the runner's shell profile is not mine to edit.
  curl -fsSL --retry 3 --max-time 900 https://sh.rustup.rs -o "$TOOLS/rustup.sh" || { say "ESEC: rustup.sh nu s-a descarcat"; exit 1; }
  sh "$TOOLS/rustup.sh" -y --no-modify-path --profile minimal --default-toolchain stable >"$TOOLS/rustup.log" 2>&1 \
    || { say "ESEC: rustup a refuzat; ultimele linii:"; tail -5 "$TOOLS/rustup.log"; exit 1; }
  CARGO="$HOME/.cargo/bin/cargo"
  [ -x "$CARGO" ] || { say "ESEC: cargo tot nu exista"; exit 1; }
else
  say "cargo: exista deja la $CARGO"
fi
export PATH="$(dirname "$CARGO"):$PATH"
say "cargo: $("$CARGO" --version 2>&1)"
say "rustc: $("$HOME/.cargo/bin/rustc" --version 2>&1 || rustc --version 2>&1)"

NODE=$(find_tool node /usr/local/bin/node /opt/node*/bin/node "$TOOLS"/node/bin/node)
if [ -z "$NODE" ] || [ ! -x "$NODE" ]; then
  say "node: absent. Descarc Node 20 LTS in $TOOLS (boții au nevoie de el)."
  # 20.x is the line mineflayer 4.20 is tested on and the line the hosted
  # runner used for every successful hold, so the bots behave identically.
  NV="v20.19.5"
  curl -fsSL --retry 3 --max-time 600 -o "$TOOLS/node.txz" "https://nodejs.org/dist/$NV/node-$NV-linux-x64.tar.xz" \
    || { say "ESEC: node nu s-a descarcat"; exit 1; }
  tar -xJf "$TOOLS/node.txz" -C "$TOOLS" || { say "ESEC: arhiva node nu s-a dezarhivat"; exit 1; }
  mv -f "$TOOLS/node-$NV-linux-x64" "$TOOLS/node"
  rm -f "$TOOLS/node.txz"
  NODE="$TOOLS/node/bin/node"
  [ -x "$NODE" ] || { say "ESEC: node tot nu exista"; exit 1; }
else
  say "node: exista deja la $NODE"
fi
export PATH="$(dirname "$NODE"):$PATH"
say "node: $("$NODE" --version 2>&1)"

# ------------------------------------------------------------------ evidence
say "--- ce va folosi masuratoarea ---"
say "JAVA_HOME=$JAVA_HOME"
say "java=$(command -v java)  javac=$(command -v javac)"
say "cargo=$(command -v cargo)  rustc=$(command -v rustc || true)"
say "node=$(command -v node)  npm=$(command -v npm || true)"
say "free after: $(df -Pm "$HOME" | awk 'NR==2{print $4}') MB"

# GitHub gives each step its own shell, so the PATH has to reach the next step
# through $GITHUB_ENV. This is the one place a process-wide setting is touched
# and it lasts only for this job.
if [ -n "${GITHUB_ENV:-}" ]; then
  {
    echo "JAVA_HOME=$JAVA_HOME"
    echo "PATH=$TOOLS/bin:$JAVA_HOME/bin:$(dirname "$NODE"):$(dirname "$CARGO"):$PATH"
    # cargo looks for `cc` on PATH (above) AND reads these for the host target.
    # Build scripts that probe the C compiler -- num-traits via autocfg, and
    # every -sys crate after it -- ask this variable, not `cc`, and a build
    # script that cannot link is a crate that fails before any of our code does.
    echo "CC=$TOOLS/bin/cc"
    echo "CXX=$TOOLS/bin/cc"
    echo "CARGO_TARGET_X86_64_UNKNOWN_LINUX_GNU_LINKER=$TOOLS/bin/cc"
  } >> "$GITHUB_ENV"
  say "PATH scris in \$GITHUB_ENV pentru pasii urmatori"
fi
