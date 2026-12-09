#!/usr/bin/env python3
"""Rebuild the server modpack from the manifest, on a machine with network.

WHY THIS IS NOT A COPY
----------------------
bench/lineup/modpack/client/mods holds fourteen jars that .gitignore keeps out
of the repository (*.jar), so a runner has never seen a single one of them.
That is why the first attempt to fix "the server was empty" failed in CI while
passing in the sandbox: the sandbox had the jars and the runner had none.

CUANTIC-1.7.7.json is the pack's own modrinth index, copied out of the .mrpack,
with a URL and a SHA-1 per file. So the pack can be rebuilt anywhere from a
manifest that is in git -- and every jar that lands is checked against the hash
it was meant to have, which a copy can never do.

THE server= FIELD IS THE POINT
------------------------------
Modrinth says, per file, whether a dedicated server needs it:
  required     -> the world content: blocks, entities, items, voice
  unsupported  -> client-only: Radon, EntityCulling, Rubidium. These are the
                  mods that would crash or spin at boot on a server, and the
                  manifest marks them, so the classification is evidence rather
                  than my opinion about what a filename means.

WHAT THIS MEASURES, AND WHAT IT DOES NOT
----------------------------------------
This is the pack the owner actually runs, built from his own manifest. It is
not "the pack plus the performance mods": FerriteCore (-40-50% RAM) and
ModernFix are already server=required in it. So the answer this produces is
"his real server, with and without the Rust kernels", which is the comparison
he asked for -- not a synthetic mod list.
"""
import argparse
import hashlib
import json
import pathlib
import sys
import urllib.request

MANIFEST = pathlib.Path("bench/lineup/modpack/CUANTIC-1.7.7.json")
DEFAULT_OUT = pathlib.Path("bench/lineup/modpack/mods")


def download(url, dest, sha1, expected_bytes):
    if dest.is_file() and dest.stat().st_size == expected_bytes:
        digest = hashlib.sha1(dest.read_bytes()).hexdigest()
        if digest == sha1:
            print(f"have     {dest.name}")
            return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "oxihybrid-ci/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=180) as resp, open(tmp, "wb") as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
    except Exception as exc:                                  # noqa: BLE001
        tmp.unlink(missing_ok=True)
        print(f"FAILED   {dest.name}: {type(exc).__name__}: {exc}")
        return False
    got = hashlib.sha1(tmp.read_bytes()).hexdigest()
    if got != sha1:
        tmp.unlink(missing_ok=True)
        print(f"FAILED   {dest.name}: sha1 {got} != {sha1} -- not the file the manifest names")
        return False
    tmp.rename(dest)
    print(f"fetched  {dest.name}  ({dest.stat().st_size} bytes, sha1 ok)")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", default=str(MANIFEST))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    ap.add_argument("--include-unsupported", action="store_true",
                    help="also fetch server=unsupported (client-only) mods; "
                         "on purpose for showing what a server cannot load")
    args = ap.parse_args()

    manifest = json.loads(pathlib.Path(args.manifest).read_text())
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    ok, failed, skipped = 0, [], 0
    for entry in manifest["files"]:
        if entry.get("server") != "required" and not args.include_unsupported:
            skipped += 1
            continue
        if download(entry["download"], out / entry["file"],
                    entry["sha1"], entry["bytes"]):
            ok += 1
        else:
            failed.append(entry["file"])

    print()
    print(f"server modpack: {out}")
    print(f"  {ok} jars from the manifest, {skipped} client-only skipped")
    if failed:
        print(f"  {len(failed)} FAILED: {', '.join(failed[:5])}")
        return 1
    # A pack of zero jars is the exact bug this file exists to prevent: the
    # server boots, holds players, and measures nothing.
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
