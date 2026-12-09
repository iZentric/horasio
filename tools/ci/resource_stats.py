#!/usr/bin/env python3
"""What a server cost while it held players, from its own /proc accounting.

WHY THIS FILE EXISTS
--------------------
Every capacity receipt this project produced had one kind of number: how many
bots stayed connected. That answers "where does it break". It does not answer
"what does it cost to be there", and the owner's question was explicitly
consumption -- lower CPU, lower memory, more players. A VERDICT line cannot
answer that, and GC pause totals are not CPU: a server can burn four cores and
pause for 200 ms, or sit at one core and pause for three seconds.

Two numbers, both from /proc, both about the process and not about a heap:

  CPU  utime+stime from /proc/<pid>/stat, divided by elapsed wall time. 100%
     means one core fully busy. That is core-fraction, which is the only form
     that stays comparable between a 2-core runner and a 16-core one, so the
     machine's core count is reported beside it.
  RSS  VmRSS from /proc/<pid>/status: bytes the process actually holds, not
     the heap it reserved. A server that reserves 8 GB and touches 1.2 GB costs
     1.2 GB, and reporting 8 would be a claim about the command line.

WHAT IS THROWN AWAY
-------------------
The first third of the samples. That window is the ramp: joins arriving,
chunks loading, the JIT still compiling. It is real cost, but it is not the
cost of standing still at a player count, and it is always the largest number
in the file -- including it would make every server look expensive and would
make two servers with different join speeds look different for the wrong
reason.

Median, not mean: one unlucky tick does not move it, and a mean is dragged by
exactly the ramp this file already tried to exclude.
"""
import statistics
import sys


def main(argv):
    if len(argv) < 2:
        print("usage: resource_stats.py SAMPLES.tsv [RECEIPT]", file=sys.stderr)
        return 2
    rows = []
    for line in open(argv[1], encoding="utf-8", errors="replace"):
        parts = line.rstrip("\n").split("\t")
        if len(parts) != 4:
            continue
        try:
            rows.append((int(parts[0]), int(parts[1]), int(parts[2]), int(parts[3] or 1)))
        except ValueError:
            continue
    if not rows:
        print("  consum: nemăsurat (niciun eșantion)")
        return 0

    cores = rows[0][3]
    steady = rows[len(rows) // 3:] or rows
    # cpu_percent is already hundredths-of-a-core-as-integer from the sampler
    # (25000 = 250% = two and a half cores). Dividing by 100 gives core-fraction;
    # dividing by 100 again turns 2.5 cores into 1% of a core, which is what
    # this file did on its first run -- a burning process reported as idle.
    cpu = statistics.median(r[1] for r in steady) / 100.0
    rss = statistics.median(r[2] for r in steady) / 1024.0
    minutes = rows[-1][0] / 60000.0

    line = (f"  consum: CPU {cpu:.1f} nuclee "
            f"({cpu / cores * 100:.0f}% din {cores} nuclee) | "
            f"RSS {rss:.0f} MB | {len(steady)} eșantioane în {minutes:.1f} min")
    print(line)
    if len(argv) > 2:
        with open(argv[2], "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
