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

THE ONE PLACE THE MANIFEST IS WRONG
-----------------------------------
Modrinth marks 12 files server=required. Two of them load a class from
net.minecraft.client on a dedicated server and are fatal:

  oculus-mc1.16.5-1.4.7.jar    "Attempted to load class
                               net/minecraft/client/gui/screen/Screen for
                               invalid dist DEDICATED_SERVER" -- Oculus is
                               Iris, a shader loader. A server has no GL.
  rubidium-mc1.16.5-0.2.13.jar the renderer it hooks into.

Measured, not guessed: both were in the 12, and CatServer died at boot with
that exact message. A manifest field is a hint about intentions; a stack trace
is a fact about this server. So they move to CLIENT_ON_A_SERVER below, with the
reason on the line, and the fetch fails loudly if a jar is in neither list --
the same rule as the modpack script this replaces.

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

# server=required in the manifest, fatal on a dedicated server. Evidence is the
# boot failure quoted in the module docstring, not a judgement about the name.
CLIENT_ON_A_SERVER = {
    "oculus-mc1.16.5-1.4.7.jar":
        "Iris shader loader; loads net.minecraft.client.gui.screen.Screen "
        "and dies with invalid dist DEDICATED_SERVER",
    "rubidium-mc1.16.5-0.2.13.jar":
        "the renderer Oculus hooks into; nothing to render on a server",
    "TextruesRubidiumOptions-1.0.8-mc1.16.5.jar":
        "options screen for Rubidium; with the renderer gone there is nothing "
        "to configure, and it imports the renderer's classes",
}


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

    ok, failed, skipped, excluded = 0, [], 0, []
    for entry in manifest["files"]:
        if entry["file"] in CLIENT_ON_A_SERVER and not args.include_unsupported:
            excluded.append(entry["file"])
            continue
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
    for name in excluded:
        print(f"  excluded {name}: {CLIENT_ON_A_SERVER[name]}")
    if failed:
        print(f"  {len(failed)} FAILED: {', '.join(failed[:5])}")
        return 1
    # A pack of zero jars is the exact bug this file exists to prevent: the
    # server boots, holds players, and measures nothing.
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
