#!/usr/bin/env python3
"""Prove a bot can join a Forge server with channel mods, before a CI run says so.

WHY
---
Every bot on the market speaks vanilla and is thrown out by
`NetworkRegistry.listRejectedVanillaMods` with
    "This server has mods that require Forge to be installed on the client"
and that ended every attempt to measure the owner's real server. The same
sentence, three times, from three different tools.

The fix is tools/ci/fml_handshake.py -- the FML negotiation, read out of the
Forge 1.16.x source. This test proves it in both directions against
tools/ci/fake_fml_server.py, which implements Forge's two decisions:

  1. no \\0FML\\0 marker      -> Disconnect with Forge's exact sentence
  2. marker, wrong versions  -> "mismatched mod channel list"
  3. marker, correct echo    -> S2CRegistry per registry, acknowledged,
                                then Login Success

A test that cannot fail is a claim, so every branch above is asserted, and the
bot path (loadbot.py --fml) is asserted too, not only the standalone probe.

Run: python3 bench/verify_fml_handshake.py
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


def start_server(port: int, seconds: float = 25, hold: float = 3, channels: str = "",
                 expect_settings: bool = False, expect_seconds: float = 15.0):
    tmp = Path(tempfile.mkdtemp())
    rep = tmp / "srv.json"
    log = open(tmp / "srv.log", "w")
    cmd = [sys.executable, str(ROOT / "tools/ci/fake_fml_server.py"),
           "--port", str(port), "--seconds", str(seconds), "--hold", str(hold),
           "--report", str(rep)]
    if channels:
        cmd += ["--channels", channels]
    if expect_settings:
        cmd += ["--expect-settings", "--expect-seconds", str(expect_seconds)]
    p = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
    time.sleep(1.5)
    return p, rep


def probe(port: int, extra: list[str] | None = None, name: str = "Probe") -> dict:
    tmp = Path(tempfile.mkdtemp())
    rep = tmp / "probe.json"
    cmd = [sys.executable, str(ROOT / "tools/ci/fml_handshake.py"),
           "--port", str(port), "--name", name, "--seconds", "15", "--report", str(rep)]
    subprocess.run(cmd + (extra or []), capture_output=True, text=True, timeout=120)
    return json.loads(rep.read_text()) if rep.exists() else {}


def main() -> int:
    # ---- 1. the probe, against a server with channel mods -------------------
    print("== the FML probe")
    srv, rep = start_server(25901)
    out = probe(25901)
    srv.wait(timeout=60)
    s = json.loads(rep.read_text()) if rep.exists() else {}
    check("probe joins a server with 3 channel mods", out.get("result") == "joined",
          str(out.get("result")))
    check("the server accepted the mod list", any("mod list accepted" in e for e in s.get("events", [])),
          str(s.get("events", [])[-3:]))
    check("every registry was acknowledged",
          sum(1 for e in s.get("events", []) if "C2SAcknowledge" in e) >= 3,
          str(sum(1 for e in s.get("events", []) if "C2SAcknowledge" in e)))
    check("the mod list named the server's mods", out.get("mods", 0) >= 3, str(out.get("mods")))
    check("the channel versions came from the server",
          all(v for v in (out.get("channels") or {}).values()), str(out.get("channels")))

    # ---- 2. a vanilla client (no marker) must be rejected -------------------
    print("== a vanilla client is rejected, with Forge's own sentence")
    from importlib import import_module
    sys.path.insert(0, str(ROOT / "tools/ci"))
    fh = import_module("fml_handshake")

    srv, rep = start_server(25902, seconds=20)
    c = fh.ForgeClient("127.0.0.1", 25902, "VanillaBot")
    # send the handshake WITHOUT the marker: this is what every other bot does
    import socket as _s
    import struct as _st
    c.sock = _s.create_connection(("127.0.0.1", 25902), timeout=20)
    c.sock.settimeout(20)
    hs = fh.vn(fh.PROTOCOL) + fh.pack_str(c.host) + _st.pack(">H", 25902) + fh.vn(2)
    c.send(0x00, hs)
    c.send(0x00, fh.pack_str("VanillaBot"))
    res = None
    try:
        for _ in range(4):
            pid, body = c.read_packet()
            if pid == 0x00:
                r = fh.Reader(body)
                res = r.string(0x8000)
                break
    except Exception as exc:  # noqa: BLE001
        res = f"exception: {exc}"
    c.close()
    srv.wait(timeout=60)
    check("a marker-less handshake is disconnected", res is not None, str(res))
    check("...with Forge's exact reason", bool(res) and "require Forge" in str(res), str(res)[:160])

    # ---- 3. wrong channel versions must be refused -------------------------
    print("== a client that lies about channel versions is refused")
    class Liar(fh.ForgeClient):
        def send_modlist_reply(self):
            body = bytearray()
            body += fh.vn(len(self.server_mods))
            for m in self.server_mods:
                body += fh.pack_str(m)
            body += fh.vn(len(self.server_channels))
            for k in self.server_channels:
                body += fh.pack_str(k) + fh.pack_str("999")   # wrong on purpose
            body += fh.vn(0)
            self.send(fh.LOGIN_CUSTOM_PAYLOAD,
                      fh.pack_str(fh.FML_CHANNEL) + fh.vn(0) + fh.vn(2) + bytes(body))

    srv, rep = start_server(25903, seconds=20)
    liar = Liar("127.0.0.1", 25903, "Liar")
    out2 = liar.run(seconds=15)
    liar.close()
    srv.wait(timeout=60)
    s = json.loads(rep.read_text()) if rep.exists() else {}
    check("wrong versions are refused, not accepted", out2.get("result") != "joined",
          str(out2.get("result")))
    check("...by name: mismatched mod list",
          any("mismatched" in e for e in s.get("events", [])), str(s.get("events", [])[-3:]))

    # ---- 4. the real bot path: loadbot.py --fml ----------------------------
    print("== the load bot itself, with --fml")
    srv, rep = start_server(25904, seconds=40, hold=25)
    tmp = Path(tempfile.mkdtemp())
    brep = tmp / "bot.json"
    subprocess.run([sys.executable, str(ROOT / "tools/ci/loadbot.py"),
                    "--port", "25904", "--count", "6", "--seconds", "12",
                    "--play", "hold", "--fml", "--warmup", "2",
                    "--report", str(brep)],
                   capture_output=True, text=True, timeout=180)
    srv.wait(timeout=60)
    b = json.loads(brep.read_text()) if brep.exists() else {}
    check("6 bots joined a modded server", b.get("joined") == 6, str(b.get("joined")))
    check("all 6 stayed connected", b.get("still_connected") == 6, str(b.get("still_connected")))
    check("the bot learned the server's mod list", b.get("fml_mods_known", 0) >= 3,
          str(b.get("fml_mods_known")))
    check("the bot acknowledged registries", b.get("fml_registries_acked", 0) >= 18,
          str(b.get("fml_registries_acked")))
    check("no bot errors", not b.get("errors"), str(b.get("errors"))[:160])

    # ---- 4b. 60 bots, the same density as a real 300-bot run --------------
    # WHY THIS CASE EXISTS. 3 bots on a quiet server passed every check while
    # 300 bots on a runner died with DecoderException: IndexOutOfBounds. The
    # difference was two threads writing to one socket at 20 Hz: rare at 3 bots,
    # steady state at 300. The write lock in Client._send fixes it, and this
    # case is the one that would have caught it -- 60 bots, uncompressed, with a
    # fake server that decodes every play packet strictly and would log the
    # malformed one by name.
    print("== 60 bots, every play packet decoded strictly")
    srv, rep = start_server(25906, seconds=90, hold=30, expect_settings=True,
                            expect_seconds=20.0)
    import subprocess as _sp
    brep3 = tmp / "bot3.json"
    _sp.run([sys.executable, str(ROOT / "tools/ci/loadbot.py"),
             "--port", "25906", "--count", "60", "--seconds", "15",
             "--play", "full", "--fml", "--warmup", "2",
             "--report", str(brep3)],
            capture_output=True, text=True, timeout=300)
    srv.wait(timeout=120)
    b3 = json.loads(brep3.read_text()) if brep3.exists() else {}
    check("60 bots joined", b3.get("joined") == 60, str(b3.get("joined")))
    check("the bots actually sent gameplay packets",
          (b3.get("ticks_sent") or 0) > 60 * 20 * 5, str(b3.get("ticks_sent")))
    check("no malformed frame reached the server", (b3.get("bad_packets") or 0) == 0,
          str(b3.get("bad_packets")))

    # ---- 5. and without --fml it must be refused, so the flag matters ------
    print("== without --fml the same bot is refused (the flag is not decoration)")
    srv, rep = start_server(25905, seconds=30)
    brep2 = tmp / "bot2.json"
    subprocess.run([sys.executable, str(ROOT / "tools/ci/loadbot.py"),
                    "--port", "25905", "--count", "3", "--seconds", "8",
                    "--play", "hold", "--warmup", "1", "--report", str(brep2)],
                   capture_output=True, text=True, timeout=120)
    srv.wait(timeout=60)
    b2 = json.loads(brep2.read_text()) if brep2.exists() else {}
    check("without --fml, no bot joins", b2.get("joined", 0) == 0, str(b2.get("joined")))
    check("...and the reason is Forge's", any("require Forge" in e for e in
          [str(x) for x in b2.get("errors", [])]), str(b2.get("errors"))[:200])

    print(f"\n{'all' if not failures else str(len(failures)) + ' failed of'} {checks} checks"
          + ("" if not failures else ": " + ", ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
