#!/usr/bin/env python3
"""One table: every measured hot spot, every Rust project's answer to it, ours.

WHY THIS FILE EXISTS
--------------------
The owner asked, on 2026-12-09, for a single table of the biggest problems of
normal Minecraft servers and of the hybrids, with what the pure-Rust projects do
about each one and what we do. Three separate documents already held parts of
that answer (docs/CLASAMENT-PROBLEME.md, docs/PROBLEME-SI-RUST.md,
docs/TOATE-PROIECTELE-RUST.md) and none of them could be read in one pass, and
none of them could be checked against the profile.

So this generates docs/HOTSPOTS.csv from two machine-readable sources and
refuses to write a row that the sources do not support:

  bench/profile/catserver/RAPORT.txt   self-time per method, measured on the
                                       real server with the owner's mods
  docs/HOTSPOTS-SOURCES.json           per source: the Rust project, the file
                                       in it, and what it does

The profile is parsed, not transcribed. A method that is not in the profile does
not get a row, and its percentage is read from the line rather than typed. The
Rust column is not a claim about their performance -- it is the name of the file
where their answer lives, so a reader can go and read it.

WHAT A ROW IS
-------------
(method, self_pct, class, rust_source, rust_file, rust_what, ours, ours_state)

  class      net | worldgen | light | physics | entity | chunk | jit | crypto | other
  ours_state  shipped | measured-rejected | written-not-wired | not-started

`shipped` means a kernel exists, has parity or golden vectors, AND is called
from Java. `written-not-wired` means the first two and not the third, which is
the state of almost everything and the reason the numbers have not moved.

  tools/ci/hotspots.py --check
  tools/ci/hotspots.py --write
"""
from __future__ import annotations

import csv
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
PROFILE = ROOT / "bench/profile/catserver/RAPORT.txt"
SOURCES = ROOT / "docs/HOTSPOTS-SOURCES.json"
OUT = ROOT / "docs/HOTSPOTS.csv"

FIELDS = ["rank", "method", "self_pct", "class", "rust_source", "rust_file",
          "rust_what", "ours", "ours_state"]

# The profile prints "  5.93%  PORT   it/unimi/...". Self time only, top 25.
ROW = re.compile(r"^\s*([\d.]+)%\s+\S+\s+(\S+)\s*$")


def read_profile() -> list[tuple[str, float]]:
    """Every (method, percent) in the self-time table, in printed order."""
    out: list[tuple[str, float]] = []
    in_table = False
    for line in PROFILE.read_text(encoding="utf-8").splitlines():
        if line.startswith("== top metode"):
            in_table = True
            continue
        if in_table and line.startswith("=="):
            break
        if not in_table:
            continue
        m = ROW.match(line)
        if m:
            out.append((m.group(2), float(m.group(1))))
    return out


def classify(method: str) -> str:
    m = method.lower()
    if any(s in m for s in ("netty", "network", "packet", "/net/", "ghash")):
        return "net"
    if any(s in m for s in ("noisechunk", "worldgen", "lazyarea", "surfacebuilder",
                            "biome", "heightmap", "density", "octave", "perlin")):
        return "worldgen"
    if any(s in m for s in ("light", "skylight")):
        return "light"
    if any(s in m for s in ("voxelshape", "collision", "aabb", "physics")):
        return "physics"
    if any(s in m for s in ("entity", "spawner", "serverplayer", "pathfinder")):
        return "entity"
    if any(s in m for s in ("chunk", "palette", "chunksection", "ticklist")):
        return "chunk"
    if any(s in m for s in ("asm", "classreader", "classwriter", "mixin", "transform")):
        return "jit"
    if any(s in m for s in ("hashbimap", "bimap")):
        return "collection"
    if any(s in m for s in ("hashmap", "fastutil", "long2", "int2", "getnode",
                            "abstractpipeline", "iterators", "arrays.copyof",
                            "integer.equals", "threadlocal", "doublearraylist")):
        return "collection"
    if any(s in m for s in ("abstractblock", "blockstate", "world.func",
                            "iworldreader", "block.getstate", "getblockstate")):
        # Block state lookups: the world's block read path. Not a kernel and not
        # a mod -- it is the shape of Minecraft's own storage, and every Rust
        # server answers it by not having an object per block state.
        return "blockread"
    if any(s in m for s in ("math.min", "math.max", "random")):
        return "math"
    return "other"


def main() -> int:
    rows = read_profile()
    if len(rows) < 20:
        print(f"FAILED: profile has {len(rows)} rows; expected the full table")
        return 1
    src = json.loads(SOURCES.read_text(encoding="utf-8")) if SOURCES.exists() else {}

    out = []
    for i, (method, pct) in enumerate(rows, 1):
        cls = classify(method)
        entry = src.get(method) or src.get(cls) or {}
        out.append({
            "rank": i,
            "method": method,
            "self_pct": f"{pct:.2f}",
            "class": cls,
            "rust_source": entry.get("source", ""),
            "rust_file": entry.get("file", ""),
            "rust_what": entry.get("what", ""),
            "ours": entry.get("ours", ""),
            "ours_state": entry.get("state", "not-started"),
        })

    text = io_csv(out)
    if "--write" in sys.argv:
        OUT.write_text(text, encoding="utf-8")
        covered = sum(1 for r in out if r["rust_source"])
        shipped = sum(1 for r in out if r["ours_state"] == "shipped")
        print(f"wrote {OUT.relative_to(ROOT)}: {len(out)} rows, "
              f"{covered} with a Rust source, {shipped} shipped")
        return 0

    covered = sum(1 for r in out if r["rust_source"])
    shipped = sum(1 for r in out if r["ours_state"] == "shipped")
    print(f"{len(out)} hot spots, {covered} mapped to a Rust project, "
          f"{shipped} shipped")
    for r in out[:10]:
        print(f"  {r['self_pct']:>6s}% {r['class']:10s} {r['method'][:52]:52s} "
              f"{r['ours_state']}")
    return 0


def io_csv(rows: list[dict]) -> str:
    import io
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=FIELDS)
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


if __name__ == "__main__":
    raise SystemExit(main())
