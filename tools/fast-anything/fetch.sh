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

echo "Fetching @el4cteo/fast-anything..."
npm pack @el4cteo/fast-anything --silent >/dev/null 2>&1 || true
tar xzf el4cteo-fast-anything-*.tgz 2>/dev/null || true

echo "Fetching the linux-x64 binary..."
npm i --silent @el4cteo/fast-anything-linux-x64@1.5.1 >/dev/null 2>&1

BIN="$DEST/node_modules/@el4cteo/fast-anything-linux-x64/bin/fast-anything"
chmod +x "$BIN"
"$BIN" --version 2>/dev/null

echo
echo "Binary: $BIN"
echo "Next:  python3 bench/verify_fast_anything.py"
