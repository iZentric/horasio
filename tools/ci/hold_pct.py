#!/usr/bin/env python3
"""Turn a hold into the percentage the owner actually asked for.

WHY THIS FILE EXISTS
====================
Every receipt before it answered "how many bots stayed connected". That question
has one weakness that has cost this project days: a server that holds everything
asked of it reports the same number whatever it costs, and a server that is
cheap and a server that is expensive look identical in the file. The owner's
words were "la maxim %" and "cat la %", so the receipt has to answer in percent.

TWO PERCENTAGES, AND THEY ARE NOT THE SAME PRODUCT
==================================================
  1. cost per player  = CPU cores (and RSS) divided by players held.
     Going down by X% means the same machine carries 1/(1-X) times the players.
     This is the number that transfers to another machine, because it does not
     depend on how many cores this runner had.

  2. headroom at a fixed core budget.
     The absolute player count on a 2-core server pinned by taskset says more
     about the runner than about the code. The per-player cost is the part that
     is a property of the software.

WHAT IT REFUSES TO DO
=====================
It does not invent a rung that was never measured. If the server broke at 60,
the number reported is 60 and the word is "broke", not the 100 that was asked
for. A percentage computed from a rung the server did not reach is exactly the
kind of number this repository keeps having to retract.

Usage: hold_pct.py <dir with hold.jsonl + resource.tsv> [receipt to append to]
"""
import json
import os
import re
import subprocess
import sys


def read_rows(directory):
    rows = []
    path = os.path.join(directory, "hold.jsonl")
    if not os.path.exists(path):
        return rows
    for line in open(path, encoding="utf-8", errors="replace"):
        line = line.strip()
        # mf_hold.sh already strips the marker, but a shard's raw output can
        # reach this file unstripped when a run is rebuilt by hand. Accept both
        # spellings rather than silently reporting "no hold" on a real one.
        if line.startswith("HOLD_JSON "):
            line = line[len("HOLD_JSON "):].strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def read_costs(directory):
    """Median cores and RSS from resource_stats.py, the same file the receipt uses."""
    tsv = os.path.join(directory, "resource.tsv")
    if not os.path.exists(tsv) or os.path.getsize(tsv) == 0:
        return None, None
    try:
        out = subprocess.run(
            [sys.executable, "tools/ci/resource_stats.py", tsv, "/dev/null"],
            capture_output=True, text=True, timeout=30,
        ).stdout
    except Exception:
        return None, None
    cores = rss = None
    m = re.search(r"CPU ([0-9.]+) nuclee", out)
    if m:
        cores = float(m.group(1))
    m = re.search(r"RSS ([0-9.]+) MB", out)
    if m:
        rss = float(m.group(1))
    return cores, rss


def main():
    if len(sys.argv) < 2:
        print("usage: hold_pct.py <dir> [receipt]", file=sys.stderr)
        return 2
    directory = sys.argv[1]
    receipt = sys.argv[2] if len(sys.argv) > 2 else None

    rows = read_rows(directory)
    if not rows:
        # no doubling: this string is printed, not formatted
        print("  %: nemasurat (niciun hold.jsonl)")
        return 0

    # The population held is the sum of each shard's last successful rung. A
    # shard that broke reports its own break; the first break across shards is
    # the break for the run, because the shards climb together.
    held = 0
    asked = 0
    broke = None
    for r in rows:
        rungs = r.get("rungs") or []
        if rungs:
            held += int(rungs[-1].get("alive") or 0)
        asked = max(asked, int(r.get("requested") or 0))
        b = r.get("broke_at")
        if b:
            broke = b if broke is None else min(broke, int(b))
    if held <= 0:
        print("  %: niciun jucator tinut; nu exista procent")
        return 0

    cores, rss = read_costs(directory)
    ncpu = os.cpu_count() or 4

    lines = ["  == procentul, nu numarul de boti:"]
    lines.append("    tinut: %d jucatori din %d ceruti%s" % (
        held, asked or held,
        "" if broke is None else "; s-a rupt la %d" % broke))

    if cores:
        lines.append("    CPU/jucator: %.4f nuclee (%.1f%% din %d nuclee, la %d jucatori)"
                     % (cores / held, 100.0 * cores / ncpu, ncpu, held))
        # The transferable number: at this per-player cost, how much of a fixed
        # 4-core budget does one player take?
        lines.append("    pe un server de 4 nuclee, la acest cost: %.0f jucatori"
                     % (4.0 * held / cores))
    if rss:
        lines.append("    RSS/jucator: %.1f MB (%.2f GB pentru %d jucatori)"
                     % (rss / held, rss / 1024.0, held))
    rtts = [r["rtt_median_ms"] for r in rows if r.get("rtt_median_ms") is not None]
    if rtts:
        # Worst shard, never median-of-medians: a shard that cannot keep up is
        # the fact worth reporting.
        lines.append("    rtt cel mai slab proces: %s ms" % (max(rtts) if len(rtts) > 1 else rtts[0]))
    errors = [e for r in rows for e in (r.get("errors") or [])]
    if errors:
        lines.append("    erori la boti: %d feluri (vezi mai sus)" % len(set(str(e)[:60] for e in errors)))

    for line in lines:
        print(line)
        if receipt:
            with open(receipt, "a", encoding="utf-8") as f:
                f.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
