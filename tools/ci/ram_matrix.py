#!/usr/bin/env python3
"""Measure what the JVM flags actually do to memory, on a real server.

WHY MEASURED AND NOT RECOMMENDED
--------------------------------
"Use ZGC and 4 GB" is free advice. It is also, on a 1.16.5 server, a claim
about three things at once: that the collector exists on the JDK installed,
that it holds the pauses, and that it costs what the author says it costs.
Those are measurable in about four minutes each, so they are measured.

WHAT THIS DOES
--------------
Starts the same server jar, world and settings N times, once per JVM flag
set, waits for 'Done', lets it idle for a fixed window, then reads from the
server's own `/proc`:

    VmRSS     resident memory -- what the host actually gives away
    VmHWM     peak resident    -- what it needed at its worst, boot included

and from the server's log, the collector the JVM reports and the pause times
it printed. Nothing here is sampled by guesswork: each number is a `grep` of
/proc/<pid>/status or a line the JVM wrote.

WHAT IT CANNOT SAY
------------------
  * TPS or tick time under load: no players, no world traffic, no bots. This
    is idle memory and idle pauses. A field server is a different machine.
  * That a flag is "better": memory and pause are two axes and they trade.
  * Anything about Windows.

Usage:
  python3 tools/ci/ram_matrix.py --jar server/arclight.jar --dir server/world-data
Exit 0 if every set booted and the numbers were read, 1 otherwise (with the
reason). The numbers go to bench/results/ram_matrix.csv.
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

# Each set is a real choice someone makes, with the reason in a comment.
FLAG_SETS = [
    ("g1-default", "2G", [],
     "the default on Java 11: G1, no tuning. The baseline everything is "
     "compared against."),
    ("g1-aikar", "2G",
     # `-XX:+UnlockExperimentalVMOptions` must come FIRST: on JDK 17 the two
     # young-generation percentages are experimental, and the JVM refuses to
     # start if the unlock follows them. Found by the matrix, not by reading.
     ["-XX:+UseG1GC", "-XX:+UnlockExperimentalVMOptions",
      "-XX:G1NewSizePercent=30", "-XX:G1MaxNewSizePercent=40",
      "-XX:G1HeapRegionSize=8M", "-XX:G1ReservePercent=20",
      "-XX:MaxGCPauseMillis=50", "-XX:InitiatingHeapOccupancyPercent=15"],
     "the flag set Aikar published for 1.16-era Paper servers. Wider young "
     "generation, earlier concurrent start."),
    ("zgc-2g", "2G", ["-XX:+UseZGC"],
     "ZGC on a small heap: sub-10 ms pauses, at the cost of more resident "
     "memory and a throughput hit. Exists on 11+."),
    ("zgc-4g", "4G", ["-XX:+UseZGC"],
     "ZGC with the headroom it is actually designed for."),
    ("shenandoah-2g", "2G", ["-XX:+UseShenandoahGC"],
     "the other low-pause collector. Not in every JDK build."),
]


def read_status(pid: int) -> dict[str, int]:
    out: dict[str, int] = {}
    try:
        text = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return out
    for key in ("VmRSS", "VmHWM", "VmSize", "VmPeak"):
        m = re.search(rf"^{key}:\s+(\d+) kB", text, re.M)
        if m:
            out[key] = int(m.group(1))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jar", required=True)
    ap.add_argument("--dir", required=True, help="a prepared server directory")
    ap.add_argument("--idle-seconds", type=int, default=45,
                    help="how long the server sits at 'Done' before the reading")
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--out", default=str(ROOT / "bench/results/ram_matrix.csv"))
    ap.add_argument("--only", default="", help="comma-separated set names")
    args = ap.parse_args()

    jar = Path(args.jar).resolve()
    work = Path(args.dir).resolve()
    if not jar.is_file():
        print(f"FAIL: no jar at {jar}")
        return 1
    if not (work / "eula.txt").is_file():
        print(f"FAIL: {work} is not a prepared server directory (no eula.txt)")
        return 1

    chosen = [s for s in FLAG_SETS
              if not args.only or s[0] in args.only.split(",")]
    rows: list[dict[str, object]] = []

    # `heap` is the SIZE ("2G"); the -Xmx is added here and nowhere else. The
    # first version of this table wrote "-Xmx2G" and the code prepended
    # "-Xmx" again, so every JVM exited with "Invalid maximum heap size:
    # -Xmx-Xmx2G" and the matrix reported three rows of booted=0.
    for name, heap, flags, why in chosen:
        print(f"\n=== {name}: {heap} {' '.join(flags)}")
        print(f"    why: {why}")
        log = work / f"ram-{name}.log"
        cmd = ["java", f"-Xmx{heap}", *flags, "-jar", jar.name, "nogui"]
        print(f"    $ {' '.join(cmd)}   (cwd {work})")
        with log.open("w") as fh:
            proc = subprocess.Popen(cmd, cwd=str(work), stdin=subprocess.DEVNULL,
                                    stdout=fh, stderr=subprocess.STDOUT)
        booted = False
        t0 = time.time()
        while time.time() - t0 < args.timeout:
            if proc.poll() is not None:
                break
            text = log.read_text(errors="replace")
            if re.search(r"Done \([\d.]+s\)!", text):
                booted = True
                break
            time.sleep(3)

        row: dict[str, object] = {
            "set": name, "heap": f"-Xmx{heap}", "flags": " ".join(flags),
            "booted": int(booted),
        }
        if booted:
            time.sleep(args.idle_seconds)
            st = read_status(proc.pid)
            row.update(st)
            text = log.read_text(errors="replace")
            gc = re.search(r"Using (?:the )?(\w[\w ]*GC)\b", text)
            row["collector"] = gc.group(1).strip() if gc else ""
            # Pause lines: G1 prints "Pause Young (Normal) ... 12.345ms".
            pauses = [float(m) for m in re.findall(r"(\d+\.\d+)ms", text)]
            row["pause_lines"] = len(pauses)
            row["pause_max_ms"] = round(max(pauses), 1) if pauses else ""
            print(f"    booted in {time.time() - t0:.0f}s; "
                  f"RSS {st.get('VmRSS', 0) // 1024} MB, "
                  f"peak {st.get('VmHWM', 0) // 1024} MB, "
                  f"collector {row['collector'] or '?'}")
        else:
            why = log.read_text(errors="replace")
            unsupported = re.search(
                r"Unrecognized VM option '(\w+)'|not supported|unknown flag", why)
            if unsupported:
                # Not a boot failure. This JDK does not ship that collector,
                # and saying "the server did not boot" about a flag the JVM
                # rejected before it started would be a wrong finding.
                row["booted"] = "unsupported"
                row["note"] = unsupported.group(0)[:80]
                print(f"    NOT AVAILABLE on this JDK: {unsupported.group(0)[:80]}")
                try:
                    proc.terminate()
                    proc.wait(timeout=60)
                except Exception:
                    proc.kill()
                rows.append(row)
                continue
            print(f"    FAILED to boot (exit {proc.poll()})")
            print(f"    command: {' '.join(cmd)}  (cwd {work})")
            text = log.read_text(errors="replace")
            head = [l for l in text.splitlines() if l.strip()][:12]
            tail = [l for l in text.splitlines() if l.strip()][-12:]
            # Annotations, because the job log cannot be downloaded here and a
            # matrix row that says "booted=0" with no reason is what cost the
            # first run of this file.
            for line in head:
                print(f"::error::RAM {name} head: {line[:220]}")
            for line in tail:
                print(f"::error::RAM {name} tail: {line[:220]}")
            for line in (head + tail):
                print("      " + line[:160])

        try:
            proc.terminate()
            proc.wait(timeout=60)
        except Exception:
            proc.kill()
        rows.append(row)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    fields: list[str] = []
    for r in rows:
        for k in r:
            if k not in fields:
                fields.append(k)
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    print(f"\nwrote {out}")

    failed = [r for r in rows if r["booted"] in (0, "0", False)]
    na = [r for r in rows if r["booted"] == "unsupported"]
    for r in na:
        print(f"::notice::RAM {r['set']}: not available on the JDK on this runner "
              f"({r['note']}). Not a boot failure, and not counted as one.")
    if failed:
        print(f"FAIL: {len(failed)} of {len(rows)} sets did not boot: "
              f"{', '.join(str(r['set']) for r in failed)}")
        return 1
    measured = [r for r in rows if r["booted"] in (1, "1", True)]
    print(f"{len(measured)} sets booted and were measured; {len(na)} not available "
          f"here. Idle figures only: no players, no world traffic.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
