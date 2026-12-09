#!/usr/bin/env bash
# Fetch the javac-in-WebAssembly toolchain.
#
# 7.8 MB, Apache-2.0, from @live-codes/java-wasm (a fork of teavm-javac that
# bundles OpenJDK 25's javac). Not committed: it is a build tool, it belongs to
# its authors, and it would add 7.8 MB to every clone of a repo whose own
# source is smaller than that.
#
# Unpacks to /tmp/lcj/package/dist, which is where bench/verify_java_wasm.py
# looks. The `lcj` name is historical (LiveCodes Java); the path is stable.
set -euo pipefail

DEST=/tmp/lcj
mkdir -p "$DEST"
cd "$DEST"

# PINNED. `npm pack @live-codes/java-wasm` with no version takes whatever is
# newest at the moment the command runs, which means the compiler under a
# passing test can change without a commit. It happened to be 0.1.0 and it is
# still 0.1.0; the point is that the next publish would have changed it
# silently. bench/verify_tool_versions.py fails on an unpinned tool.
JW_VERSION=${JW_VERSION:-0.1.0}

echo "Fetching @live-codes/java-wasm@$JW_VERSION..."
npm pack "@live-codes/java-wasm@$JW_VERSION" --silent >/dev/null
TARBALL=$(ls -t live-codes-java-wasm-*.tgz 2>/dev/null | head -1)
if [ -z "$TARBALL" ]; then
    echo "FAILED: npm pack produced no tarball" >&2
    exit 1
fi
rm -rf package
tar xzf "$TARBALL"

echo "Unpacked to $DEST/package/dist ($(du -sh "$DEST/package/dist" | cut -f1))"
echo
echo "Next: python3 bench/verify_java_wasm.py"
