#!/usr/bin/env python3
"""The owner's mod set must keep meaning what it meant when it was written.

WHY
---
tools/ci/owner_pack.py names nine files in SERVER_MODS and six in CLIENT_ONLY.
That naming is the whole point: the pack's own manifest calls rubidium and
oculus "server: required", and trusting it puts an OpenGL mod on a headless
machine. If someone later deletes a name, or a client-only mod appears in the
server list, the boot job gets slower and fails in a way nobody reads twice.

This is the cheap test that keeps the two lists honest against the pack that
was actually extracted from the owner's mrpack.

Run: python3 bench/verify_owner_pack.py
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "bench/lineup/modpack/CUANTIC-1.7.7.json"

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


def main() -> int:
    if not PACK.exists():
        print(f"BLOCKED: {PACK} is missing")
        return 2
    pack = json.loads(PACK.read_text())
    files = {f["file"]: f for f in pack["files"]}

    sys.path.insert(0, str(ROOT / "tools/ci"))
    import owner_pack  # noqa: E402

    check("pack is 1.16.5", pack["_source"]["minecraft"] == "1.16.5")
    check("pack forge is 36.2.x", pack["_source"]["forge"].startswith("36.2."))
    check("nine server mods", len(owner_pack.SERVER_MODS) == 9, str(len(owner_pack.SERVER_MODS)))
    check("no duplicates in the server list",
          len(set(owner_pack.SERVER_MODS)) == len(owner_pack.SERVER_MODS))
    check("no file is both server and client only",
          not set(owner_pack.SERVER_MODS) & set(owner_pack.CLIENT_ONLY))

    for name in owner_pack.SERVER_MODS:
        f = files.get(name)
        check(f"in the pack: {name}", f is not None)
        if not f:
            continue
        check(f"  has a sha1: {name}", bool(f.get("sha1")))
        check(f"  has a url:  {name}", bool(f.get("download")))
        check(f"  has a size: {name}", (f.get("bytes") or 0) > 0)

    # The manifest trap, asserted rather than remembered: these are the entries
    # the pack wrongly calls server-required, and they must stay out.
    for trap in ("rubidium-mc1.16.5-0.2.13.jar", "oculus-mc1.16.5-1.4.7.jar"):
        check(f"renderer kept off the server: {trap}",
              files.get(trap, {}).get("server") == "required"
              and trap not in owner_pack.SERVER_MODS)
        check(f"  ...and named in CLIENT_ONLY: {trap}", trap in owner_pack.CLIENT_ONLY)

    # Two mods use custom packets and the owner said their bytes must not change.
    check("player-animation-lib is on the server", "player-animation-lib-forge-0.4.0+1.16.5.jar" in owner_pack.SERVER_MODS)
    check("emotecraft is on the server", "emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar" in owner_pack.SERVER_MODS)

    # The tool must run its own consistency check without a network.
    r = subprocess.run([sys.executable, str(ROOT / "tools/ci/owner_pack.py"), "check"],
                       capture_output=True, text=True, timeout=60)
    check("owner_pack.py check exits 0", r.returncode == 0, r.stderr[-300:])
    check("owner_pack.py check sees 9 mods", "9 server mods" in r.stdout, r.stdout[-300:])

    print(f"\n{'all' if not failures else str(len(failures)) + ' failed of'} {checks} checks"
          + ("" if not failures else ": " + ", ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
