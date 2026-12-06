#!/usr/bin/env python3
"""Run every hybrid 1.16.5 server jar through the same test and rank them.

WHY THIS EXISTS
---------------
The owner asked for one thing that is not negotiable: the server on the VPS must
always be the most performant candidate, with the lowest overall consumption. That
is a selection problem, not an opinion, so it needs a measurement that is:

  - the same for every candidate (same world, same config, same JVM flags),
  - available without any client or bot (nothing has to join),
  - a number a player would recognise as "cost".

The one that satisfies all three is CPU time consumed while the server is IDLE,
read from /proc/<pid>/stat. Idle CPU is the tick loop plus whatever background
work the server chose to do; it is exactly what "consumption" means when nobody
is online, and it does not depend on having players to generate load.

RSS and boot time are recorded too, because "low consumption" also means RAM, and
because a fast boot is cheap evidence that the launch path is sane.

WHAT THIS DOES NOT MEASURE, AND SAYS SO
---------------------------------------
Ticks per second under load. That needs simulated players, which needs a client
implementation, which is a project of its own. Any MSPT number produced without
load would be a guess dressed as a measurement, so this reports idle cost and
labels it idle. The load benchmark is a separate, later thing.

    python3 tools/ci/bench_farm.py --candidates candidates.json --seconds 90
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

TICK = os.sysconf("SC_CLK_TCK") if hasattr(os, "sysconf") else 100


def port_open(port: int) -> bool:
    s = socket.socket()
    s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def cpu_seconds(pid: int) -> float | None:
    """Total CPU time of the process, from /proc. None if it is gone."""
    try:
        fields = Path(f"/proc/{pid}/stat").read_text().split()
    except OSError:
        return None
    # Fields 14 and 15 are utime and stime, in clock ticks. They are behind the
    # process name, which can contain spaces in parentheses, hence the split on
    # the LAST ')' rather than a naive index into the whole line.
    try:
        rest = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        utime, stime = int(rest[11]), int(rest[12])
    except (OSError, IndexError, ValueError):
        return None
    return (utime + stime) / TICK


def rss_mb(pid: int) -> int | None:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) // 1024
    except OSError:
        pass
    return None


def threads(pid: int) -> int | None:
    try:
        return len(list(Path(f"/proc/{pid}/task").iterdir()))
    except OSError:
        return None


def run_one(c: dict, seconds: int, out_dir: Path) -> dict:
    name, jar, port = c["name"], Path(c["jar"]), c["port"]
    result = {"name": name, "port": port, "state": "not-started"}

    if not jar.exists() or jar.stat().st_size < 1_000_000:
        result["state"] = "no-jar"
        return result

    game_dir = out_dir / name
    if game_dir.exists():
        shutil.rmtree(game_dir, ignore_errors=True)
    game_dir.mkdir(parents=True)
    (game_dir / "eula.txt").write_text("eula=true\n")
    (game_dir / "server.properties").write_text(
        # Identical for every candidate. A world generated on the spot, no
        # plugins, no mods: the comparison is of the SERVER, not of a modpack.
        f"server-port={port}\nserver-ip=\nonline-mode=false\nlevel-name=world\n"
        "level-type=DEFAULT\nview-distance=6\nsimulation-distance=4\n"
        "max-players=20\ngenerate-structures=true\nspawn-protection=0\n"
    )

    log = open(game_dir / "boot.log", "wb")
    t0 = time.time()
    proc = subprocess.Popen(
        [c.get("java", "java"), "-Xms512M", "-Xmx1500M", "-XX:+UseG1GC",
         "-jar", str(jar.resolve()), "nogui"],
        cwd=str(game_dir), stdout=log, stderr=subprocess.STDOUT,
        start_new_session=True,   # survives a signal to this process
    )

    booted = False
    deadline = t0 + 300
    while time.time() < deadline:
        if proc.poll() is not None:
            result["state"] = "died"
            break
        if port_open(port):
            booted = True
            result["state"] = "up"
            break
        time.sleep(2)

    result["boot_seconds"] = round(time.time() - t0, 1) if booted else None
    if not booted:
        try:
            tail = (game_dir / "boot.log").read_text(errors="replace").splitlines()[-6:]
            result["tail"] = [ln.strip()[:160] for ln in tail]
        except OSError:
            pass
        proc.kill()
        log.close()
        return result

    # Let it settle: JVM warm-up and first chunk generation happen in the first
    # seconds and would otherwise be counted as idle cost.
    time.sleep(20)
    c0 = cpu_seconds(proc.pid)
    s0 = time.time()
    time.sleep(seconds)
    c1 = cpu_seconds(proc.pid)
    s1 = time.time()

    result["rss_mb"] = rss_mb(proc.pid)
    result["threads"] = threads(proc.pid)
    if c0 is not None and c1 is not None:
        cpu = c1 - c0
        wall = s1 - s0
        # This is the headline number: percent of ONE core burned by an empty
        # server. Lower is better, and it is directly comparable across
        # candidates because every one of them ran the same config.
        result["idle_cpu_pct"] = round(100.0 * cpu / wall, 2)
        result["cpu_seconds_per_min"] = round(cpu / wall * 60, 2)
    else:
        result["idle_cpu_pct"] = None

    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
    except OSError:
        pass
    for _ in range(20):
        if proc.poll() is not None:
            break
        time.sleep(1)
    if proc.poll() is None:
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        except OSError:
            pass
    log.close()
    result["state"] = "measured"
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidates", required=True)
    ap.add_argument("--seconds", type=int, default=90)
    ap.add_argument("--out", default=".live/bench")
    a = ap.parse_args()

    out_dir = Path(a.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    cands = json.loads(Path(a.candidates).read_text())

    results = []
    for c in cands:
        print(f"== {c['name']}", flush=True)
        r = run_one(c, a.seconds, out_dir)
        print("   " + json.dumps(r), flush=True)
        results.append(r)

    # Rank by idle CPU, which is the number this farm exists to produce.
    ranked = sorted(
        [r for r in results if r.get("idle_cpu_pct") is not None],
        key=lambda r: (r["idle_cpu_pct"], r.get("rss_mb") or 10**6),
    )
    table = ["| server | boot s | idle CPU % | RAM MB | threads | state |",
             "|---|---|---|---|---|---|"]
    for r in results:
        table.append(
            f"| {r['name']} | {r.get('boot_seconds') or '—'} | "
            f"{r.get('idle_cpu_pct') if r.get('idle_cpu_pct') is not None else '—'} | "
            f"{r.get('rss_mb') or '—'} | {r.get('threads') or '—'} | {r['state']} |"
        )
    table.append("")
    table.append("Idle cost only. Ticks per second under player load is **nemăsurat** — "
                 "it needs simulated clients, which this does not have.")
    table.append("")
    if ranked:
        table.append(f"**Winner:** {ranked[0]['name']} — lowest idle CPU "
                     f"({ranked[0]['idle_cpu_pct']}%), {ranked[0].get('rss_mb')} MB RAM.")
    else:
        table.append("**Winner:** none — no candidate produced a measurement.")

    report = "\n".join(table)
    (out_dir / "report.md").write_text(report + "\n")
    (out_dir / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    Path(".live/bench-report.md").write_text(report + "\n")
    print(report, flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
