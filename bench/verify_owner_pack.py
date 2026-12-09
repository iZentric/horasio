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
# THE OWNER'S LIST, not the half-list. LISTA-TA.md (2026-12-08) says 29 jars
# are the spec, and CUANTIC-FULL.json is the manifest holding all 29. This
# verifier used to read CUANTIC-1.7.7.json, a 15-entry client manifest, and
# then report "pack is missing 12 mods" -- the mods were in the other file.
# A verifier reading the wrong input does not fail loudly; it fails at the
# owner, who is told his pack is incomplete when his pack is fine.
PACK = ROOT / "bench/lineup/modpack/CUANTIC-FULL.json"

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

    # Two manifests, two shapes. CUANTIC-1.7.7.json keeps the loader under
    # `_source` (it is a file header); CUANTIC-FULL.json keeps it under
    # `_loader`. Reading one key from both crashed this verifier instead of
    # answering it -- and a crash in a check reads as a failure of the thing
    # being checked, which it is not.
    loader = pack.get("_loader")
    if not isinstance(loader, dict):
        src = pack.get("_source")
        loader = src if isinstance(src, dict) else {}
    mc, forge = loader.get("minecraft"), loader.get("forge")
    check("pack is 1.16.5", mc == "1.16.5", str(mc))
    check("pack forge is 36.2.x", str(forge or "").startswith("36.2."), str(forge))
    # Not a hardcoded nine. The number that matters is "the server list is not
    # empty and every entry is in the pack", and the count is printed so a
    # change is visible without being a failure on its own.
    check("server mod list is non-empty", len(owner_pack.SERVER_MODS) >= 9,
          f"{len(owner_pack.SERVER_MODS)} entries")
    check("server mod list has no duplicates",
          len(set(owner_pack.SERVER_MODS)) == len(owner_pack.SERVER_MODS))
    check("no file is both server and client only",
          not set(owner_pack.SERVER_MODS) & set(owner_pack.CLIENT_ONLY))

    # A mod is installable if it has a hash and EITHER a download URL OR a size
    # for a local jar. The old check demanded a URL from all of them and
    # reported 26 failures on a pack that is complete: the owner's 14 local
    # jars do not have URLs because they are his files, not downloads. That is
    # the difference between "incomplete" and "not hosted", and the verifier
    # was asserting the wrong one -- against the owner, whose pack was fine.
    for name in owner_pack.SERVER_MODS:
        f = files.get(name)
        check(f"in the pack: {name}", f is not None)
        if not f:
            continue
        check(f"  has a sha1: {name}", bool(f.get("sha1")))
        local = f.get("kind") == "local"
        check(f"  is installable (url or local size): {name}",
              bool(f.get("download")) or (local and (f.get("size") or 0) > 0),
              f"kind={f.get('kind')}")

    # The manifest trap, asserted rather than remembered: these are the entries
    # the pack wrongly calls server-required, and they must stay out.
    # In the FULL manifest these entries carry no "server" field at all; the
    # assertion that matters is that a renderer stays off the server list.
    for trap in ("rubidium-mc1.16.5-0.2.13.jar", "oculus-mc1.16.5-1.4.7.jar"):
        check(f"renderer kept off the server: {trap}",
              trap in files and trap not in owner_pack.SERVER_MODS)
        check(f"  ...and named in CLIENT_ONLY: {trap}", trap in owner_pack.CLIENT_ONLY)

    # Two mods use custom packets and the owner said their bytes must not change.
    check("player-animation-lib is on the server", "player-animation-lib-forge-0.4.0+1.16.5.jar" in owner_pack.SERVER_MODS)
    check("emotecraft is on the server", "emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar" in owner_pack.SERVER_MODS)

    # The tool must run its own consistency check without a network.
    r = subprocess.run([sys.executable, str(ROOT / "tools/ci/owner_pack.py"), "check"],
                       capture_output=True, text=True, timeout=60)
    check("owner_pack.py check exits 0", r.returncode == 0, r.stderr[-300:])
    # The tool prints its own count; assert it printed one, not that it is nine.
    # Nine was a number from a SERVER_MODS that has since been replaced by the
    # owner's 29-jar list, and a check pinned to an old constant fails on
    # progress -- which reads exactly like a regression.
    import re as _re
    m = _re.search(r"(\d+) server mods", r.stdout)
    check("owner_pack.py check reports a server mod count", bool(m), r.stdout[-300:])

    print(f"\n{'all' if not failures else str(len(failures)) + ' failed of'} {checks} checks"
          + ("" if not failures else ": " + ", ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
