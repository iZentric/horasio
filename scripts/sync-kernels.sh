#!/usr/bin/env bash
# Mirror the C transliterations into compat/kernels/.
#
# Why a mirror at all: `bench/` is where measurements live and gets rewritten
# freely; `compat/` is what an embedder would actually vendor. Two copies is a
# rot risk, so `bench/verify_kernels_c.py` asserts they are byte-identical and
# fails if they are not. This script is the only sanctioned way to make them
# equal again.
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p compat/kernels
# net_stage and packet_codec are NOT mirror pairs: `compat/kernels/` holds the
# extracted library, `bench/` holds the harness that measured it. Their drift
# guard is the parity test (`bench/netstage_parity.c`, `bench/packet_parity.c`),
# not a byte comparison -- see check_net_stage / check_packet_codec.
for pair in "stovesim.c:stove_cook.c" "afksim.c:afk_idle.c" "spatialsim.c:spatial_hash.c"; do
    src="bench/${pair%%:*}"
    dst="compat/kernels/${pair##*:}"
    cp "$src" "$dst"
    echo "  $src -> $dst"
done
echo
echo "Mirrored. Now: python3 bench/verify_kernels_c.py"
