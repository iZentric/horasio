#!/usr/bin/env bash
# Fetch fast-anything (the profile → port → verify → enable tool) and check that
# it runs here.
#
# WHY THE TOOL IS NOT IN THE REPO
#
# It is a Rust binary distributed as a per-platform npm package, MIT OR
# Apache-2.0, ~9 KB for the wrapper and a platform binary for the real thing.
# It belongs to its authors; this repo vendors no foreign binaries. One command
# fetches it, and `bench/verify_fast_anything.py` records exactly which parts of
# its pipeline work in this environment and which do not.
#
# WHAT WORKS HERE, AND WHAT DOES NOT
#
#   scan    ✓ runs. It profiles the app and ranks the hot functions with a
#             verdict per function ("✓ port it" / "✗ the entry point").
#   port    ✓ runs. It replays the app, records real calls to the chosen
#             function, and scaffolds a Rust crate with a TASK.md, the
#             recordings, and a JSON-in/JSON-out C entry point.
#   verify  ✗ needs `cargo`. There is no rustc in this sandbox:
#             static.rust-lang.org is unreachable (TLS reset), and the npm
#             package `rustc` is only an installer that downloads from there.
#   enable  ✗ depends on verify.
#   bench   ✗ depends on enable.
#
# So the pipeline is exercised from "profile" to "a Rust crate with recorded
# calls and a written port.rs", and the last two steps are blocked by the same
# missing toolchain that blocks `cargo test` everywhere else in this project.
# That is one blocker, not two, and it is recorded as such.
#
# A note on the binary: it prints a GLIBC_2.39 warning on stderr here (the
# sandbox has an older glibc) and then runs correctly anyway. The warning is
# harmless and is filtered in the verifier's output.
set -euo pipefail

DEST=${1:-/tmp/fa}
mkdir -p "$DEST"
cd "$DEST"

# PINNED, WITH A CHECKSUM
# ----------------------
# The first version of this script asked npm for whatever the wrapper package
# forgot to pin and got 1.5.1 from a project whose latest is 1.7.0 -- so the
# verifier below was measuring a binary two minor versions behind the tool it
# claimed to describe. A pinned version with a checksum is the only form of
# this that can be re-run and believed.
FA_VERSION=${FA_VERSION:-1.8.1}
FA_TARBALL="fast-anything-x86_64-unknown-linux-gnu.tar.gz"
# sha256 for v1.8.1, taken from the release asset digest published by the
# GitHub API (`assets[].digest`), not computed from a download in this sandbox.
FA_SHA256="d626c1710a31e54518a0e20e1ec98098bbe665ee51fc0af3279af2654a973be0"
FA_URL="https://github.com/EL4CTEO/fast-anything/releases/download/v${FA_VERSION}/${FA_TARBALL}"

# TWO SOURCES, IN THIS ORDER, BECAUSE ONE OF THEM IS BLOCKED SOMEWHERE
# --------------------------------------------------------------------
# GitHub release assets are served from release-assets.githubusercontent.com,
# which some environments (including the one this was written in) cannot reach:
# curl gets SSL_ERROR_SYSCALL, gh gets EOF. The npm registry is reachable
# nearly everywhere. So: try the pinned npm package first, fall back to the
# pinned release tarball, and if BOTH fail say so with the two commands a
# person can run themselves -- rather than failing inside a pipeline whose
# only message is "the binary is present: false".
echo "Fetching fast-anything ${FA_VERSION} (npm first, then the release tarball)..."
ok=0
if command -v npm >/dev/null 2>&1; then
    if npm i --silent --no-save --prefix "$DEST" \
            "@el4cteo/fast-anything-linux-x64@${FA_VERSION}" >/dev/null 2>&1; then
        BIN="$DEST/node_modules/@el4cteo/fast-anything-linux-x64/bin/fast-anything"
        if [ -f "$BIN" ]; then
            chmod +x "$BIN"
            ok=1
            echo "source: npm @el4cteo/fast-anything-linux-x64@${FA_VERSION}"
        fi
    fi
fi

if [ "$ok" -eq 0 ]; then
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 2 -o "$DEST/$FA_TARBALL" "$FA_URL" || true
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$DEST/$FA_TARBALL" "$FA_URL" || true
    fi
    if [ -s "$DEST/$FA_TARBALL" ]; then
        if command -v sha256sum >/dev/null 2>&1; then
            if ! echo "$FA_SHA256  $DEST/$FA_TARBALL" | sha256sum -c - >/dev/null 2>&1; then
                echo "FAIL: checksum mismatch. The asset changed; not running it." >&2
                rm -f "$DEST/$FA_TARBALL"
                exit 1
            fi
            echo "checksum: sha256 ok"
        else
            echo "NOTE: no sha256sum here; skipping the checksum, not claiming it passed."
        fi
        tar xzf "$DEST/$FA_TARBALL" -C "$DEST"
        BIN=$(find "$DEST" -type f -name 'fast-anything' | head -1)
        [ -n "$BIN" ] && ok=1
        echo "source: release tarball v${FA_VERSION}"
    fi
fi

if [ "$ok" -eq 0 ]; then
    echo "FAIL: could not fetch fast-anything ${FA_VERSION}." >&2
    echo "  npm:  npm i @el4cteo/fast-anything-linux-x64@${FA_VERSION}" >&2
    echo "  or:   $FA_URL" >&2
    exit 1
fi

chmod +x "$BIN"
echo "Binary: $BIN"
echo "Version: $("$BIN" --version 2>/dev/null || echo '(no --version)')"

echo
echo "Binary: $BIN"
echo "Next:  python3 bench/verify_fast_anything.py"
