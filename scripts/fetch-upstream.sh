#!/usr/bin/env bash
# Fetch the two upstream projects and put them where `verify_ports.py` expects.
#
# Upstream sources are NOT committed here. They are 1.7 MB each, they belong to
# their authors, and this repo has no business carrying a copy that will go
# stale. What IS committed is the patch that turns them into our version, plus a
# verifier that applies that patch to a fresh download and parses the result.
#
# Run this once on a machine with network access, then `python3
# bench/verify_ports.py` will check the hunks, apply them, and parse the output.
set -euo pipefail

DEST="${1:-/tmp/upstream}"
mkdir -p "$DEST"

echo "Fetching Farmer's Delight (branch 1.16.5) into $DEST/farmers-delight"
curl -sSL -o /tmp/fd.tar.gz \
    "https://codeload.github.com/vectorwing/FarmersDelight/tar.gz/refs/heads/1.16.5"
rm -rf "$DEST/farmers-delight" /tmp/fd-x
mkdir -p /tmp/fd-x
tar xzf /tmp/fd.tar.gz -C /tmp/fd-x
mv /tmp/fd-x/FarmersDelight-1.16.5 "$DEST/farmers-delight"

echo "Fetching EssentialsX (branch 2.x) into $DEST/essentialsx"
curl -sSL -o /tmp/ess.tar.gz \
    "https://codeload.github.com/EssentialsX/Essentials/tar.gz/refs/heads/2.x"
rm -rf "$DEST/essentialsx" /tmp/ess-x
mkdir -p /tmp/ess-x
tar xzf /tmp/ess.tar.gz -C /tmp/ess-x
mv /tmp/ess-x/Essentials-2.x "$DEST/essentialsx"

echo
echo "Done. Next:"
echo "  python3 bench/verify_ports.py"
echo
echo "To get the Java grammar for the parse check (optional but recommended):"
echo "  mkdir -p /tmp/jp && cd /tmp/jp && npm i java-parser"
