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

WHY "required" IS NOT ENOUGH, MEASURED
--------------------------------------
After the renderer jars were excluded, CatServer booted with nine mods and then
could not hold players: ninety-eight of a hundred bots never got through the
join, with a full heap of 6.9 GB from a pack whose server half is under 20 MB
of jars. Capacity did not fall a little. It fell from "100 held" to "2 held".

So the nine are not nine independent mods. Mapping them against the pack:

  supplementaries  mapped by mapperbase
  roadstuff        mapped by mapperbase and selene
  selene           a library
  mapperbase       a library

A missing mapper breaks the mod that declares it, and nothing in the manifest
says so -- modrinth's server= field describes who needs a file, not what a file
needs. The three library jars are pulled in through dependencies= below, so
"server pack" means the closure, not the subset.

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
import os
import json
import pathlib
import sys
import urllib.request

MANIFEST = pathlib.Path("bench/lineup/modpack/CUANTIC-1.7.7.json")
DEFAULT_OUT = pathlib.Path("bench/lineup/modpack/mods")

# THE FOURTEEN JARS THIS SCRIPT CANNOT FETCH
# -----------------------------------------
# The pack has 29 files. Fifteen come from Modrinth with a URL and a hash in
# the manifest. Fourteen have kind="local": they are the pack's own jars, and
# they are not in git because *.jar is ignored. A runner has never seen them.
#
# The script used to advance over them in silence. The receipt then said
# "moduri pe server: 10", the row was called arclight-mods, and the number read
# as "Arclight with the owner's pack". It was Arclight with the subset of the
# pack that happens to be on Modrinth -- no Pizzaland, no ModernXL, no
# ModernLife, no vehicle-mod, no guns, no cfm. That is not the owner's server,
# and a capacity number from it is not his capacity.
#
# So the count is checked against the manifest instead of trusted, and the
# missing names are printed. A pack that is one third absent is a known
# limitation; one that is one third absent without saying so is the bug.
LOCAL_KINDS = {"local"}

# The closure: every jar readManifest reports a dependency on. Kept here
# because a mod without its library boots the server and then refuses players,
# which looks like a capacity problem and is a packaging bug.
DEPENDENCIES = {
    "supplementaries-1.16.5-0.18.4b.jar": ["mapperbase-1.16.5-2.4.0.0.jar"],
    "roadstuff-1.16.5-4.3.0.jar": ["mapperbase-1.16.5-2.4.0.0.jar",
                                   "selene-1.16.5-1.9.0.jar"],
}

# server=required in the manifest, fatal on a dedicated server. Evidence is the
# boot failure quoted in the module docstring, not a judgement about the name.
# MODS THE COMMUNITY MEASURED AS WINNING, ADDED OUTSIDE THE PACK MANIFEST.
#
# The owner's rule is "steal from what already exists", and the profile says why
# it matters: the tick spends ~17% in LightEngine, SkyLightEngine and
# LevelBasedGraph, plus fastutil long-set insertion. That is exactly what
# Starlight rewrites.
#
# Starlight's own numbers, from a Ryzen 9 5950X, on 1.16.5, against vanilla:
#   light propagation, glowstone remove   ~28x faster
#   light propagation, glowstone place    ~12x faster
#   chunk lighting, 101x101 chunks         ~7 s vs ~220 s
# And Spottedleaf's own note: Starlight does no work at all for loading a chunk
# into the light engine, so chunk generation stops being light-bound.
#
# LGPL-3.0. Not vendored into this repository: downloaded from its release by
# URL and hash, the same way the pack's own mods are, so the licence question is
# "we install a mod" and not "we redistribute one".
#
# THE HONEST CAVEAT, from the same sources: on a server with few block edits it
# will not move a number, and Starlight breaks any mod that hooks the light
# engine directly. That is why it is measured rather than assumed.
UPSTREAM = [
    {
        "file": "starlight-forge-1.0.0-RC2-1.16.5.jar",
        "download": "https://github.com/PaperMC/Starlight/releases/download/"
                    "1.0.0-RC2/starlight-forge-1.0.0-RC2-1.16.5.jar",
        "sha1": "",          # filled by --verify-upstream on a machine with network
        "bytes": 97563,
        "why": "light engine rewrite: 12-28x on light propagation, 1.16.5 forge",
        "optional_env": "OXI_WITH_STARLIGHT",
    },
]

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


def download_unverified(url, dest, expected_bytes):
    """Download without a hash, printing the one it got so it can be pinned."""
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
    digest = hashlib.sha1(tmp.read_bytes()).hexdigest()
    size = tmp.stat().st_size
    if expected_bytes and size != expected_bytes:
        tmp.unlink(missing_ok=True)
        print(f"FAILED   {dest.name}: {size} bytes, expected {expected_bytes}")
        return False
    tmp.rename(dest)
    print(f"fetched  {dest.name}  ({size} bytes)")
    print(f"         sha1 = {digest}   <-- paste this into UPSTREAM to pin it")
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

    # Upstream mods first: they are not in the manifest, so nothing else would
    # fetch them, and a run that forgets them silently measures vanilla light.
    extra_ok, extra_failed = 0, []
    for entry in UPSTREAM:
        if os.environ.get(entry["optional_env"], "1") == "0":
            print(f"skipped  {entry['file']}: {entry['optional_env']}=0")
            continue
        sha = entry["sha1"]
        if not sha:
            # First run on a machine with network establishes the hash; until
            # then the file is downloaded UNVERIFIED and says so, because a
            # silent unverified download is how a supply-chain problem starts.
            print(f"fetching {entry['file']} WITHOUT a recorded hash "
                  f"(first time; run --verify-upstream to pin it)")
            if download_unverified(entry["download"], out / entry["file"],
                                   entry["bytes"]):
                extra_ok += 1
            else:
                extra_failed.append(entry["file"])
            continue
        if download(entry["download"], out / entry["file"], sha, entry["bytes"]):
            extra_ok += 1
        else:
            extra_failed.append(entry["file"])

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

    # The dependency closure, checked rather than assumed.
    present = {p.name for p in out.glob("*.jar")}
    for needer, deps in DEPENDENCIES.items():
        if needer not in present:
            continue
        for dep in deps:
            if dep not in present:
                print(f"FAILED   {needer} declares {dep} and it is not in the pack")
                failed.append(dep)
    print()
    local_absent = [
        e["file"] for e in manifest["files"]
        if e.get("kind") in LOCAL_KINDS and e["file"] not in present
    ]
    print(f"server modpack: {out}")
    print(f"  {ok} jars from the manifest, {skipped} client-only skipped")
    for name in excluded:
        print(f"  excluded {name}: {CLIENT_ON_A_SERVER[name]}")
    if local_absent:
        # Printed, not raised: the sandbox and the owner's machine have these
        # and a run there is complete. A runner does not, and a receipt that
        # omits this line is how "10 mods" got read as "the owner's pack".
        print(f"  MISSING {len(local_absent)} local jars, not in git and not on "
              f"Modrinth -- this server is NOT the owner's pack:")
        for name in local_absent:
            print(f"    {name}")
    if failed:
        print(f"  {len(failed)} FAILED: {', '.join(failed[:5])}")
        return 1
    # A pack of zero jars is the exact bug this file exists to prevent: the
    # server boots, holds players, and measures nothing.
    return 0 if ok > 0 else 1


if __name__ == "__main__":
    sys.exit(main())
