#!/usr/bin/env python3
"""Run a real server live, keep it up, and report what it costs.

WHY
---
The owner wants to join a test server and see what it consumes. That is not
something a CI assertion can answer: "MSPT" and "RAM with a player on it" are
observations, not pass/fail. So this script's job is to keep a server alive for
a while, sample what it costs, and print a table at the end -- including the
public address to join, which it has to discover because a self-hosted runner
does not know its own public IP.

WHAT IT DOES
------------
  1. starts the jar with G1 at the heap asked for (measured: docs/GC-SI-RUST.md)
  2. waits for the real readiness marker ('Done ('), not a sleep
  3. every N seconds: RSS, VmHWM, threads, and the tail of the log
  4. writes a running summary to $GITHUB_STEP_SUMMARY so the number is visible
     in the UI while it is still true, not only after
  5. when the time is up, stops the server and prints the table

WHAT IT IS NOT
--------------
Not a benchmark. A player walking around for ten minutes is not a load test,
and this does not pretend otherwise: it reports idle vs. peak RSS and says how
long it observed. TPS/MSPT numbers need boťs and a profile (HOTPATHS.md).

Usage:
  python3 tools/ci/live_server.py --jar server/arclight.jar --dir server \\
      --heap 1500M --minutes 60 --port 41999
"""

from __future__ import annotations

import argparse
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

READY = re.compile(r"Done \([\d.]+s\)!")
DONE_LINE = re.compile(r"Done \(([\d.]+)s\)")


def mem_kb(pid: int, key: str) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith(key):
                return int(re.search(r"(\d+)", line).group(1))
    except (FileNotFoundError, ProcessLookupError, AttributeError):
        pass
    return 0


def threads(pid: int) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text().splitlines():
            if line.startswith("Threads:"):
                return int(line.split()[1])
    except (FileNotFoundError, ProcessLookupError):
        pass
    return 0


def port_is_listening(port: int) -> bool:
    """Is anything bound to `port` right now, on any address?

    Read from `/proc/net/tcp` rather than `ss`, because `ss` may not exist on a
    minimal runner and because this needs no privileges: the table is world
    readable and a LISTEN entry (state 0A) is unambiguous.
    """
    want = f"{port:04X}"
    for name in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            for line in Path(name).read_text().splitlines()[1:]:
                f = line.split()
                if len(f) > 3 and f[3] == "0A" and f[1].split(":")[1] == want:
                    return True
        except (OSError, IndexError):
            continue
    return False


def public_ip() -> str:
    """The address a player would type. A self-hosted runner has no idea, so
    ask somebody neutral rather than guess from `hostname -I` (which returns
    the private address and would send the owner to a socket that is not
    listening on anything they can reach)."""
    for url in ("https://api.ipify.org", "https://ifconfig.me/ip"):
        try:
            with urllib.request.urlopen(url, timeout=10) as r:  # noqa: S310
                ip = r.read().decode().strip()
                if re.fullmatch(r"[\d.]+", ip):
                    return ip
        except Exception:  # noqa: BLE001
            continue
    return "unknown (ask the owner of the machine for its public address)"


def write_status(path: Path, data: dict) -> None:
    """Write the live state where a machine can read it.

    The step summary is for a human in a browser; the GitHub API that would let
    an agent read it needs a `contents` scope this integration does not have.
    Annotations appear only when a STEP finishes, which for a server kept up for
    an hour means they do not exist while the server is worth joining.

    So the runner commits its own status file and pushes it. That channel is
    readable by anything that can `git fetch`, which is the widest audience and
    the one that keeps working when everything else is blocked.
    """
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2) + "\n")
    except OSError as e:
        print(f"::warning::could not write {path}: {e}")


def write_summary(lines: list[str]) -> None:
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    try:
        Path(path).write_text("\n".join(lines) + "\n")
    except OSError:
        pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jar", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--heap", default="1500M")
    ap.add_argument("--minutes", type=float, default=60)
    ap.add_argument("--port", type=int, default=41999)
    ap.add_argument("--sample-seconds", type=float, default=15)
    ap.add_argument("--jvm-args", default="-XX:+UseG1GC -XX:MaxGCPauseMillis=50")
    ap.add_argument("--status", default=".live/status.json",
                    help="where to keep a machine-readable live state")
    args = ap.parse_args()

    jar = Path(args.jar).resolve()
    cwd = Path(args.dir).resolve()
    log = cwd / "live.log"
    if not jar.is_file():
        print(f"::error::no jar at {jar}")
        return 1

    # Say up front whether the port is actually free. The most embarrassing
    # failure mode here is a server that boots happily and nobody can join,
    # because another process already owns the socket.
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind(("0.0.0.0", args.port))
            print(f"port {args.port} is free")
        except OSError as e:
            print(f"::error::port {args.port} is in use on this machine: {e}")
            return 1

    cmd = ["java", f"-Xms512M", f"-Xmx{args.heap}",
           *args.jvm_args.split(), "-jar", jar.name, "nogui"]
    print(f"$ {' '.join(cmd)}   (cwd {cwd})")
    fh = log.open("w")
    t0 = time.time()
    proc = subprocess.Popen(cmd, cwd=cwd, stdout=fh, stderr=subprocess.STDOUT,
                            start_new_session=True)

    lines: list[str] = []
    try:
        while time.time() - t0 < 900:
            if proc.poll() is not None:
                print(f"::error::server exited during boot with {proc.returncode}")
                print("".join(log.read_text(errors="replace").splitlines(True)[-20:]))
                return 1
            if READY.search(log.read_text(errors="replace")):
                break
            time.sleep(2)
        else:
            print("::error::never reached 'Done' in 900s")
            return 1

        boot = DONE_LINE.search(log.read_text(errors="replace"))
        boot_s = boot.group(1) if boot else "?"
        ip = public_ip()
        print(f"::notice::server is up in {boot_s}s at {ip}:{args.port}")
        status_path = Path(args.status)
        base = {
            "state": "up",
            "join": f"{ip}:{args.port}",
            "ip": ip,
            "port": args.port,
            "heap": args.heap,
            "boot_seconds": boot_s,
            "started_epoch": int(t0),
            "will_stop_epoch": int(t0 + args.minutes * 60),
            "samples": [],
        }
        write_status(status_path, base)

        join = [
            "## Server live",
            "",
            f"**Join:** `{ip}:{args.port}` — try `{args.port}` first; if the "
            "machine is behind a firewall, the tunnel in `deploy/vps/` is the "
            "other way in.",
            "",
            f"- booted in **{boot_s}s**",
            f"- heap `-Xmx{args.heap}`, G1",
            f"- kept up for **{args.minutes:.0f} min**",
            "",
            "| t | RSS | peak RSS | threads |",
            "|---|---|---|---|",
        ]

        samples: list[tuple[float, int, int, int]] = []
        deadline = time.time() + args.minutes * 60
        while time.time() < deadline and proc.poll() is None:
            rss = mem_kb(proc.pid, "VmRSS")
            hwm = mem_kb(proc.pid, "VmHWM")
            th = threads(proc.pid)
            samples.append((time.time() - t0, rss, hwm, th))
            # Full text, not the last 4000 characters: a 60-minute run writes far
            # more than that, so a join in the first minute scrolled out of the
            # window and the run reported joins=0 for a server somebody joined.
            text_so_far = log.read_text(errors="replace")
            joins_so_far = len(re.findall(r"joined the game", text_so_far))
            mark = f" *({joins_so_far} joined)*" if joins_so_far else ""
            print(f"::notice::t={samples[-1][0]:5.0f}s RSS={rss // 1024} MB "
                  f"peak={hwm // 1024} MB threads={th}{mark}")
            join.append(f"| {samples[-1][0]:.0f}s | {rss // 1024} MB | "
                        f"{hwm // 1024} MB | {th} |")
            write_summary(join)
            base["samples"] = [
                {"t": round(t), "rss_mb": r // 1024, "peak_mb": h // 1024, "threads": n}
                for t, r, h, n in samples[-20:]
            ]
            base["last_sample_epoch"] = int(time.time())
            base["joins"] = joins_so_far
            # Liveness is not "the process object exists". A JVM can exit and
            # leave a Popen that has not been reaped yet, and a status file
            # written once will happily say "up" about a dead server -- which is
            # exactly what happened on 2026-12-06: the file said up, the machine
            # said the port was not listening, and the owner could not join.
            # So: ask the socket table, every sample.
            alive = port_is_listening(args.port)
            base["listening"] = alive
            if not alive:
                base["state"] = "died"
                base["died_at_epoch"] = int(time.time())
                write_status(status_path, base)
                print(f"::error::port {args.port} stopped listening at "
                      f"t={samples[-1][0]:.0f}s; the server is down")
                for line in log.read_text(errors="replace").splitlines()[-15:]:
                    print(f"::error::tail: {line[:220]}")
                return 1
            write_status(status_path, base)
            time.sleep(args.sample_seconds)

        text = log.read_text(errors="replace")
        joins = len(re.findall(r"joined the game", text))
        quits = len(re.findall(r"left the game", text))

        print()
        print(f"{'elapsed':>9} {'RSS MB':>8} {'peak MB':>8} {'threads':>8}")
        for t, rss, hwm, th in samples:
            print(f"{t:>8.0f}s {rss // 1024:>8} {hwm // 1024:>8} {th:>8}")

        idle = samples[0][1] // 1024 if samples else 0
        peak = max((s[2] for s in samples), default=0) // 1024
        print(f"\nidle {idle} MB, peak {peak} MB over {len(samples)} samples; "
              f"{joins} join(s), {quits} quit(s).")
        print(f"::notice::SUMMARY idle={idle}MB peak={peak}MB "
              f"joins={joins} minutes={args.minutes:.0f}")

        base.update(state="done", joins=joins, quits=quits,
                    idle_mb=idle, peak_mb=peak)
        write_status(status_path, base)
        join += ["", f"**Idle {idle} MB, peak {peak} MB**, {joins} join(s), "
                     f"{quits} quit(s) over {args.minutes:.0f} minutes.",
                 "", "This is not a load test: it says what an idle-to-lightly-"
                     "used server costs, not what it does at 100 players."]
        write_summary(join)
        return 0
    finally:
        # Every exit path stops the JVM. A live test server nobody is watching
        # is somebody else's machine running our process, and on a shared VPS
        # that is the one thing this project said it would not do.
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGINT)
        except (ProcessLookupError, PermissionError):
            pass
        for _ in range(60):
            if proc.poll() is not None:
                break
            time.sleep(1)
        else:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError):
                pass
        fh.close()
        print(f"(stopped; {len(log.read_text(errors='replace').splitlines())} "
              f"log lines in {log})")


if __name__ == "__main__":
    sys.exit(main())
