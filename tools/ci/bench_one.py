#!/usr/bin/env python3
"""Measure one server candidate and write one JSON file.

Split out from bench_farm.py so it can run as a single matrix job: one candidate
per runner, all of them at the same time, on identical machines. A matrix job
that measures N candidates sequentially on one box is not parallel, and a
sequential run on a shared box is the thing that made the previous numbers
untrustworthy.

What is measured, and what is not, is documented in bench_farm.py; this is the
same measurement with a different delivery.

    python3 tools/ci/bench_one.py --name arclight --jar j.jar --port 25599
"""
from __future__ import annotations

import argparse
import json
import os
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
    try:
        rest = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return (int(rest[11]) + int(rest[12])) / TICK
    except (OSError, IndexError, ValueError):
        return None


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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--jar", required=True)
    ap.add_argument("--port", type=int, default=25599)
    ap.add_argument("--seconds", type=int, default=120)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    jar = Path(a.jar).resolve()
    work = Path("work") / a.name
    work.mkdir(parents=True, exist_ok=True)
    (work / "eula.txt").write_text("eula=true\n")
    (work / "server.properties").write_text(
        f"server-port={a.port}\nserver-ip=\nonline-mode=false\nlevel-name=world\n"
        "level-type=DEFAULT\nview-distance=6\nsimulation-distance=4\n"
        "max-players=20\ngenerate-structures=true\nspawn-protection=0\n"
    )

    result: dict = {"name": a.name, "port": a.port, "state": "not-started"}
    log = open(work / "boot.log", "wb")
    t0 = time.time()
    proc = subprocess.Popen(
        ["java", "-Xms512M", "-Xmx1500M", "-XX:+UseG1GC", "-jar", str(jar), "nogui"],
        cwd=str(work), stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
    )

    booted = False
    while time.time() - t0 < 320:
        if proc.poll() is not None:
            result["state"] = "died"
            break
        if port_open(a.port):
            booted = True
            result["state"] = "up"
            break
        time.sleep(2)

    result["boot_seconds"] = round(time.time() - t0, 1) if booted else None
    if booted:
        # Warm-up, first chunk generation and JIT are not idle cost.
        time.sleep(25)
        c0, s0 = cpu_seconds(proc.pid), time.time()
        time.sleep(a.seconds)
        c1, s1 = cpu_seconds(proc.pid), time.time()
        result["rss_mb"] = rss_mb(proc.pid)
        result["threads"] = threads(proc.pid)
        if c0 is not None and c1 is not None:
            result["idle_cpu_pct"] = round(100.0 * (c1 - c0) / (s1 - s0), 2)
            result["cpu_seconds_per_min"] = round((c1 - c0) / (s1 - s0) * 60, 2)
        result["state"] = "measured"
    else:
        try:
            result["tail"] = [
                ln.strip()[:160]
                for ln in (work / "boot.log").read_text(errors="replace").splitlines()[-8:]
            ]
        except OSError:
            pass

    for sig in (signal.SIGTERM, signal.SIGKILL):
        if proc.poll() is not None:
            break
        try:
            os.killpg(os.getpgid(proc.pid), sig)
        except OSError:
            pass
        for _ in range(15):
            if proc.poll() is not None:
                break
            time.sleep(1)
    log.close()

    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
