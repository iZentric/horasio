#!/usr/bin/env python3
"""Prove the load bot survives a compressed 1.16.5 server before CI spends 20 minutes.

WHY
---
In run 48003901226 the lineup had 100 bots join, send 200 ticks in total, and
then die at once with "BrokenPipeError", while the server logged "lost
connection: Timed out" 100 times. Four separate bugs produced that, and three of
them were in this project's own bot:

  1. every OUTGOING packet was framed as if compression were off, while every
     incoming one was framed as if it were on;
  2. the reader thread returned on any exception, so one mis-read packet ended
     keep-alive answers for good;
  3. keep-alive was answered on 0x21; the serverbound id is 0x10, and the
     clientbound one is 0x1F;
  4. teleport_confirm (0x00) was never sent, so movement after a teleport was
     not applied.

Each of those is invisible until a real server with compression is on the other
end, which is why this test runs one. It starts tools/ci/strict_server.py (a
1.16.5 server that refuses wrong packets by name), runs 6 bots for 12 s, and
asserts the numbers that would have caught every one of those bugs.

Run: python3 bench/verify_loadbot_survives.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
checks = 0
failures: list[str] = []


def check(what: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    if ok:
        print(f"  [ok  ] {what}")
    else:
        failures.append(what)
        print(f"  [FAIL] {what}" + (f" — {detail}" if detail else ""))


def run(compression: int, bots: int, seconds: float, port: int,
        warmup: float = 2.0) -> tuple[dict, dict]:
    with tempfile.TemporaryDirectory() as tmp:
        srv_report = Path(tmp) / "srv.json"
        bot_report = Path(tmp) / "bot.json"
        srv = subprocess.Popen(
            [sys.executable, str(ROOT / "tools/ci/strict_server.py"),
             "--port", str(port), "--seconds", str(seconds + 14),
             "--compression", str(compression), "--report", str(srv_report)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(2.0)
        subprocess.run(
            [sys.executable, str(ROOT / "tools/ci/loadbot.py"),
             "--port", str(port), "--count", str(bots), "--seconds", str(seconds),
             "--play", "full", "--warmup", str(warmup), "--report", str(bot_report)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
        srv.wait(timeout=60)
        b = json.loads(bot_report.read_text()) if bot_report.exists() else {}
        s = json.loads(srv_report.read_text()) if srv_report.exists() else {}
        return b, s


def main() -> int:
    bots, seconds = 6, 12

    print("== with compression (the case that killed all 100 bots)")
    b, s = run(compression=256, bots=bots, seconds=seconds, port=25801)
    ticks_expected = b.get("ticks_expected", 1) or 1
    ratio = b.get("ticks_sent", 0) / ticks_expected
    check("all bots joined", b.get("joined") == bots, str(b.get("joined")))
    check("all bots still connected at the end", b.get("still_connected") == bots,
          str(b.get("still_connected")))
    check("no bot reported an error", not b.get("errors"), str(b.get("errors"))[:200])
    check("tick throughput >= 90 % of 20 tps", ratio >= 0.9, f"{ratio:.2%}")
    check("every bot confirmed a teleport", b.get("teleports_confirmed") == bots,
          str(b.get("teleports_confirmed")))
    check("every bot got a server position", b.get("bots_with_server_position") == bots,
          str(b.get("bots_with_server_position")))
    check("no malformed packets", b.get("bad_packets") == 0, str(b.get("bad_packets")))
    check("keep-alives were answered", b.get("rtt_samples", 0) > 0, str(b.get("rtt_samples")))
    check("the server kept everyone (no timeout)",
          s.get("problems", {}).get("timed_out", 0) == 0,
          str(s.get("problems")))
    check("the server saw movement packets", s.get("moves", 0) > bots * 10, str(s.get("moves")))
    check("the server saw digging", s.get("digs", 0) > 0, str(s.get("digs")))
    check("the server saw placing", s.get("places", 0) > 0, str(s.get("places")))
    check("the server saw keep-alive answers", s.get("keeps_answered", 0) >= bots,
          str(s.get("keeps_answered")))
    check("the reader was running before play() started",
          b.get("reader_started_at_login", 0) == bots,
          f"bots with a reader at login: {b.get('reader_started_at_login')}")
    check("no packet length the server calls wrong",
          not any("bad_length" in k for k in s.get("problems", {})),
          str(s.get("problems")))

    print("== with a 25 s warmup (the gap that killed 88 of 100 bots in production)")
    # Production numbers: login at 08:48:49, "lost connection: Timed out" at
    # 08:49:15 -- 26 s. The harness waited 20 s of warmup plus ~1 s of connect
    # stagger before play() started the reader, so a warmup this long is the
    # condition, not an exaggeration.
    b3, s3 = run(compression=256, bots=bots, seconds=10, port=25803, warmup=25)
    check("warmup: bots are still connected after a warmup longer than 15 s",
          b3.get("still_connected") == bots, str(b3.get("still_connected")))
    check("warmup: the server did not time anyone out",
          s3.get("problems", {}).get("timed_out", 0) == 0, str(s3.get("problems")))
    # THE DISCRIMINATING CHECK. A bot whose reader starts at play() answers no
    # keep-alive during a 20 s warm-up, so this number is 0 for the old code and
    # >0 for the fixed one -- which is exactly what the 88 dead bots were.
    check("warmup: bots answered keep-alives before they ever moved",
          s3.get("answered_keepalive_before_moving", 0) >= 1,
          f"answered before moving: {s3.get('answered_keepalive_before_moving')}")

    print("== without compression (the plain case)")
    b2, s2 = run(compression=0, bots=bots, seconds=seconds, port=25802)
    check("uncompressed: all joined", b2.get("joined") == bots, str(b2.get("joined")))
    check("uncompressed: all still connected", b2.get("still_connected") == bots,
          str(b2.get("still_connected")))
    check("uncompressed: tick throughput >= 90 %",
          (b2.get("ticks_sent", 0) / (b2.get("ticks_expected", 1) or 1)) >= 0.9,
          f"{b2.get('ticks_sent', 0)}/{b2.get('ticks_expected', 0)}")

    print(f"\n{'all' if not failures else str(len(failures)) + ' failed of'} {checks} checks"
          + ("" if not failures else ": " + ", ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
