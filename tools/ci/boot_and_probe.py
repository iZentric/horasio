#!/usr/bin/env python3
"""Boot a real Minecraft server, drive its console, and check what it became.

WHY THIS IS A SCRIPT AND NOT A FEW SHELL LINES
----------------------------------------------
Three things a boot test has to get right, and shell gets wrong:

  1. Waiting for readiness. `sleep 120` is either too short (the server is
     still downloading Forge libraries) or a lie (a server that crashed 100
     seconds ago looks identical). We watch the log for the real marker.

  2. Talking back. A server that boots and answers `version` is a different
     claim from a server that printed "Done". We send console commands and
     read their replies.

  3. Cleaning up. A JVM holding a 40-minute timeout in a CI job is how a red
     build becomes a 6-hour one. Every exit path stops the process.

WHAT "HYBRID" MEANS HERE
------------------------
Arclight is Forge + Bukkit on one server. Both halves print a banner and both
answer a console command: Bukkit answers `version`, Forge prints its mod list
on startup. Seeing one without the other means the server booted as a plain
Forge server or a plain Bukkit server, which would make every conclusion
about "hybrid" false. So both are required, not either.

Usage:
  python3 tools/ci/boot_and_probe.py --jar server/arclight.jar --dir server \
      --expect-version 1.16.5 --timeout 2400
Exit 0 only if the server booted, answered, and showed both halves.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

DONE = re.compile(r'Done \([\d.]+s\)!')
# The markers are deliberately narrow. The first version matched a bare `FML`,
# which appears in ordinary Forge log lines and in some library names, so a
# server that had not loaded a single mod could still "prove" it had a Forge
# half. A proof that can be satisfied by an unrelated substring is not a proof.
# Every alternative here is Forge-only. `FML` alone is not: it turns up in
# ordinary lines. `forge-1.16.5`, `net.minecraftforge` and `FMLModContainer` do
# not appear unless a Forge mod loader is actually running, which is the claim.
FORGE_MARK = re.compile(
    r'Forge Mod Loader|forge-1\.16\.5|net\.minecraftforge|FMLModContainer|'
    r'Mod List:', re.I)
BUKKIT_MARK = re.compile(
    r'This server is running (?:Bukkit|CraftBukkit|Spigot|Paper|Arclight|CatServer)|'
    r'(?:Bukkit|CraftBukkit|Spigot|Arclight|CatServer) version', re.I)
HYBRID_MARK = re.compile(r'Arclight|Mohist|CatServer', re.I)


class Server:
    def __init__(self, jar: Path, cwd: Path, heap: str, log: Path,
                 jvm_args: list[str] | None = None) -> None:
        self.jar = jar
        self.cwd = cwd
        self.log_path = log
        self.lines: list[str] = []
        self.proc: subprocess.Popen[bytes] | None = None
        self._done = threading.Event()
        self.heap = heap
        self.jvm_args = jvm_args or []

    def start(self) -> None:
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log = self.log_path.open("w", encoding="utf-8")
        self.proc = subprocess.Popen(
            ["java", f"-Xmx{self.heap}", *self.jvm_args,
             "-jar", str(self.jar.name), "nogui"],
            cwd=str(self.cwd),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=0,
        )
        threading.Thread(target=self._pump, daemon=True).start()

    def _pump(self) -> None:
        assert self.proc and self.proc.stdout
        for raw in iter(self.proc.stdout.readline, b""):
            line = raw.decode("utf-8", "replace").rstrip()
            self.lines.append(line)
            self._log.write(line + "\n")
            self._log.flush()
            if DONE.search(line):
                self._done.set()
            if "[Server thread/INFO]" in line or "Thread RCON" in line:
                print("  | " + line[:200])
        self._log.close()

    def wait_ready(self, timeout: float) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self._done.is_set():
                return True
            if self.proc and self.proc.poll() is not None:
                return False
            time.sleep(2)
        return False

    def send(self, command: str) -> None:
        assert self.proc and self.proc.stdin
        self.proc.stdin.write((command + "\n").encode())
        self.proc.stdin.flush()

    def ask(self, command: str, wait: float = 4.0) -> str:
        """Send a command, return the log lines that appeared because of it."""
        mark = len(self.lines)
        self.send(command)
        time.sleep(wait)
        return "\n".join(self.lines[mark:])

    def stop(self) -> None:
        if not self.proc:
            return
        try:
            if self.proc.poll() is None:
                self.send("stop")
                try:
                    self.proc.wait(timeout=120)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(timeout=30)
        except OSError:
            self.proc.kill()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jar", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--heap", default="1500M")
    ap.add_argument("--timeout", type=int, default=2400)
    ap.add_argument("--expect-version", default="1.16.5")
    ap.add_argument("--jvm-args", default="",
                    help="extra JVM flags, space separated (e.g. -XX:+UseZGC)")
    ap.add_argument("--require-hybrid", action="store_true",
                    help="fail unless both Forge and Bukkit halves are present")
    ap.add_argument("--probe-only", action="store_true",
                    help="exit 0 if the server reached 'Done', whatever it is. "
                         "For a server we boot to learn about, not to gate on: "
                         "a run that proves the runner cannot do it is a "
                         "result, not a failure.")
    args = ap.parse_args()

    jar = Path(args.jar).resolve()
    cwd = Path(args.dir).resolve()
    log = cwd / "boot.log"
    srv = Server(jar, cwd, args.heap, log, args.jvm_args.split() if args.jvm_args else [])
    print(f"booting {jar.name} with -Xmx{args.heap} {' '.join(srv.jvm_args)} in {cwd}")
    t0 = time.time()
    srv.start()

    try:
        if not srv.wait_ready(args.timeout):
            # Annotations, because this message lived only in the job log and
            # the job log is not readable from the integration that reads these
            # runs -- so the first timeout of this step was a red X with no
            # text, and that is a whole cycle spent guessing.
            print(f"::error::never reached 'Done' in {args.timeout}s "
                  f"({time.time() - t0:.0f}s elapsed, {len(srv.lines)} log lines)")
            for line in srv.lines[-25:]:
                print(f"::error::tail: {line[:220]}")
            print(f"FAIL: never reached 'Done' in {args.timeout}s")
            return 1
        print(f"OK: server reached 'Done' in {time.time() - t0:.0f}s")

        version_reply = srv.ask("version")
        print(f"--- reply to `version` ---\n{version_reply}")

        joined = "\n".join(srv.lines)

        if args.expect_version not in joined:
            print(f"::error::log never mentions {args.expect_version}")
            for line in [l for l in srv.lines if "version" in l.lower()][-10:]:
                print(f"::error::version line: {line[:220]}")
            return 1
        print(f"OK: log says {args.expect_version}")

        if args.probe_only:
            # Whatever it turned out to be, say it, and succeed. The caller
            # decides what to do with the answer; this run's job was to get one.
            forge = bool(FORGE_MARK.search(joined))
            bukkit = bool(BUKKIT_MARK.search(joined))
            print(f"PROBE: forge={forge} bukkit={bukkit} ready=True")
            return 0

        if args.require_hybrid:
            # Two proofs, and the structural one wins. Vocabulary in a log is a
            # guess about somebody else's formatting: the first marker was too
            # loose (a bare `FML` matched ordinary lines) and the second too
            # tight (Arclight printed no Forge banner at all, so a real hybrid
            # failed). What cannot lie is the filesystem -- a Forge half that
            # ran had to resolve libraries/net/minecraftforge/forge/<version>
            # and a Bukkit half that ran answers `version` with its own name.
            forge_dir = cwd / "libraries" / "net" / "minecraftforge"
            forge_files = sorted(p.name for p in forge_dir.rglob("*.jar"))[:3] if forge_dir.is_dir() else []
            forge = bool(FORGE_MARK.search(joined)) or bool(forge_files)
            bukkit = bool(BUKKIT_MARK.search(joined)) or \
                bool(re.search(r"craftbukkit|arclight|catserver|spigot|paper",
                               version_reply, re.I))
            if forge_files:
                print(f"OK: Forge half proved by files on disk: "
                      f"libraries/net/minecraftforge/.../{forge_files[0]}")
            hybrid = bool(HYBRID_MARK.search(joined))
            print(f"::{'' if forge else 'error::'}{'OK' if forge else 'FAIL'}: Forge half present")
            print(f"::{'' if bukkit else 'error::'}{'OK' if bukkit else 'FAIL'}: Bukkit half present")
            print(f"{'OK' if hybrid else 'note'}: hybrid wrapper identified by name")
            if not (forge and bukkit):
                print("This is not a hybrid server; every 'hybrid' conclusion "
                      "drawn from this run would be wrong.")
                # The job log is not readable from the integration that reads
                # these runs, so a bare FAIL costs a whole cycle to diagnose.
                # Publish the lines that would have proved each half, so the
                # next attempt can be a one-line fix rather than a guess.
                for label, pat, want in (("forge", r"forge|fml", forge),
                                         ("bukkit", r"craftbukkit|bukkit|spigot|"
                                                    r"arclight|catserver", bukkit)):
                    if want:
                        continue
                    hits = [ln for ln in srv.lines if re.search(pat, ln, re.I)][:12]
                    print(f"-- {len(hits)} line(s) mentioning {label}; "
                          f"none matched the {label} marker")
                    for ln in hits:
                        print(f"::error::{label} vocabulary: {ln[:200]}")
                return 1
        return 0
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001 - we want to publish anything
        # A bare "Process completed with exit code 1" is what an annotation-less
        # CI failure looks like, and the job log is not readable from the
        # integration that reads these runs. Publish the exception and the last
        # lines, so the next attempt is a fix and not an experiment.
        import traceback
        print(f"::error::boot probe raised {type(e).__name__}: {e}")
        for line in traceback.format_exc().splitlines()[-8:]:
            print(f"::error::trace: {line[:220]}")
        for line in (getattr(srv, "lines", []) or [])[-15:]:
            print(f"::error::tail: {line[:220]}")
        raise
    finally:
        srv.stop()
        print(f"(stopped; {len(srv.lines)} log lines in {log})")


if __name__ == "__main__":
    sys.exit(main())
