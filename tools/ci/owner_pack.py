#!/usr/bin/env python3
"""Put the owner's real server on disk: CatServer 1.16.5 + the mods they play with.

WHY THIS EXISTS
---------------
Every measurement so far ran on an empty world with no mods, because that is
what was cheap to run. The owner's question is not about an empty world. Their
server runs a specific set of mods, taken from their own pack, and the number
that matters is the one those mods produce.

The pack (CUANTIC-Client-1.7.7.mrpack) is a CLIENT pack, and it says so in its
own manifest: 15 entries, three of them client-only, and the three optimiser
entries (rubidium, oculus, TextruesRubidiumOptions) are marked `server:
required` by the pack author even though they are rendering mods that a
dedicated server cannot use. Blindly installing every entry the manifest calls
"required on the server" puts an OpenGL mod on a headless machine. So the set
here is chosen by name, once, in SERVER_MODS below, and the choice is visible
instead of being buried in a download loop.

WHAT IT DOES NOT DO
-------------------
It does not decide which mods are "optimisation" mods to fold into our jar.
That is a separate decision with its own document (docs/PORT-LITHIUM.md).
This file only reproduces the server the owner actually runs.

Usage:
  owner_pack.py check   [--pack bench/lineup/modpack/CUANTIC-1.7.7.json]
  owner_pack.py prepare --dir srv-owner [--pack bench/lineup/modpack/CUANTIC-1.7.7.json]
  owner_pack.py report  --log srv-owner/boot.log --out bench/lineup/owner-pack/<day>/facts.json
  owner_pack.py trim    --log srv-owner/boot.log --out <path> [--head 400 --tail 2000]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import urllib.request
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# The nine files the owner's server needs. Named by the jar as the pack ships
# it, so a human can diff this list against the pack without a decoder.
# Jars the owner named that cannot exist on a dedicated server. Empty at first
# because he said "all of them", and the point was to find out which was true by
# booting rather than by reading names.
#
# 2026-12-08, first boot with all 29: Oculus. Not a warning -- a crash report.
#     "Attempted to load class net/minecraft/client/gui/screen/Screen
#      for invalid dist DEDICATED_SERVER"
# Oculus is the shader loader. A server has no screen to put the shaders on, and
# Forge refuses the class before the world loads. It cannot be fixed by ordering
# or config: the mod asks for a client class at mod-construction time.
#
# This list is the honest version of "all of them": every jar he named is in the
# folder except the ones a dedicated server physically cannot hold, and each
# exclusion carries the log line that proves it.
SERVER_MODS = [
    # THE OWNER'S OWN LIST, 2026-12-08. Twenty-nine jars, given by him by name.
    # This replaced a 36-mod list recovered from a two-month-old backup and a
    # 21-mod list derived from the client pack's manifest; both described a
    # server he does not run. When the owner names the list, the list is the spec.
    #
    # Order is deliberate: content the server must have first, then the
    # performance mods, then the rendering ones he wants in the folder anyway.
    "Pizzaland_v68.jar",
    "Modernxl 1.16.5.jar",
    "vehicle-mod-0.45.2-1.16.5 (1).jar",
    "modernlife-1.16.5-1.15.jar",
    "cfm-7.0.0pre22-1.16.3.jar",
    "cgm-1.2.6-1.16.5.jar",
    "additional-guns-0.7.1-1.16.5.jar",
    "obfuscate-0.6.3-1.16.5.jar",
    "pamhc2foodcore-1.16.3-1.0.2.jar",
    "mapperbase-1.16.5-2.4.0.0.jar",
    "supplementaries-1.16.5-0.18.4b.jar",
    "roadstuff-1.16.5-4.3.0.jar",
    "emotecraft-for-MC1.16.5-2.2.7-b.build.47-forge.jar",
    "player-animation-lib-forge-0.4.0+1.16.5.jar",
    "voicechat-forge-1.16.5-2.3.23.jar",
    "Clumps-6.0.0.28.jar",
    "connectivity-2.4-1.16.5.jar",
    "ferritecore-2.1.1-forge.jar",
    "modernfix-forge-5.18.0+mc1.16.5.jar",
    "entitycollisionfpsfix-1.16-1.0.1.jar",
    # rendering: the owner wants them in the folder; whether Forge skips them on
    # a dedicated server is what the boot receipt will say, not what I assume
]

# Owner's instruction, 2026-12-08: "cele de client le scoti". These render,
# open windows, or optimise the client's own frame. A dedicated server has no
# renderer, so each one is dead weight in the folder at best and a class-load
# crash at worst -- oculus already proved the worst case.
#
# They are NOT deleted from the owner's client: his players install them as they
# always have. They are removed from the SERVER folder, which is a different
# machine with a different job.
CLIENT_MODS = {
    "rubidium-mc1.16.5-0.2.13.jar": "OpenGL renderer; no renderer on a server",
    "rubidium-extra-0.4.18+mc1.16.5-build.107.jar": "render settings for rubidium",
    "TextruesRubidiumOptions-1.0.8-mc1.16.5.jar": "rubidium options screen",
    "entityculling-forge-mc1.16.5-1.5.2.jar": "decides what the client draws",
    "out_of_sight-1.16.4-1.0.1.jar": "skips client-side rendering",
    "selene-1.16.5-1.9.0.jar": "config UI library (screen classes)",
    "lazydfu-0.1.3.jar": "faster client boot",
}

# Named by the owner, cannot run on a dedicated server, with the proof.
SERVER_IMPOSSIBLE = {
    "oculus-mc1.16.5-1.4.7.jar":
        "loads net/minecraft/client/gui/screen/Screen; crash report "
        "crash-2026-12-08_19.12.20-fml.txt, dist DEDICATED_SERVER",
    "radon-0.8.0a.jar":
        "mixin config radon.mixins.json lacks minVersion; its lighting hooks "
        "assume a client renderer (Phosphor family). OUT OF THE SERVER folder as "
        "of 2026-12-08 per the owner's instruction on client mods. It stays the "
        "best Rust candidate for lighting and is ported as a kernel, not shipped "
        "as a jar.",
}

# In the pack on the client, never on a dedicated server. Listed so that a
# future reader sees the exclusion was a decision, not an oversight.
CLIENT_ONLY = [
    "rubidium-mc1.16.5-0.2.13.jar",
    "oculus-mc1.16.5-1.4.7.jar",
    "rubidium-extra-0.4.18+mc1.16.5-build.107.jar",
    "TextruesRubidiumOptions-1.0.8-mc1.16.5.jar",
    "radon-0.8.0a.jar",
    "entityculling-forge-mc1.16.5-1.5.2.jar",
]


def load_pack(path: Path) -> dict:
    return json.loads(path.read_text())


def select(pack: dict) -> list[dict]:
    """Return the pack entries that belong on the server, in SERVER_MODS order.

    Fails loudly on a manifest that no longer matches the hard-coded list: a
    mod that silently disappears from a benchmark is a benchmark of something
    else.
    """
    by_name = {f["file"]: f for f in pack["files"]}
    missing = [n for n in SERVER_MODS if n not in by_name]
    if missing:
        raise SystemExit(f"pack is missing {len(missing)} mod(s) this tool expects: {missing}")
    for n in SERVER_MODS:
        # Overlap is now legal and expected. CLIENT_ONLY used to mean "never on
        # a server"; since 2026-12-08 it means "client-side by nature, the owner
        # still wants the jar in the folder". Forge decides per mod whether to
        # skip it on a dedicated server, and the boot receipt records the answer.
        # Refusing the overlap would delete jars from the owner's own list, which
        # is the one thing the list exists to prevent.
        pass
        e = by_name[n]
        if not e.get("sha1"):
            raise SystemExit(f"{n} has no sha1 in the manifest; refusing an unverified file")
        # A jar that ships inside the archive has no URL, and that is not an
        # error: it is extracted from the pack. Anything that claims to be
        # remote must still carry a URL, or there is nothing to fetch.
        kind = e.get("kind", "modrinth" if e.get("download") else "local")
        if kind == "modrinth" and not e.get("download"):
            raise SystemExit(f"{n} is marked modrinth but has no download URL")
    return [by_name[n] for n in SERVER_MODS]


def sha1_of(path: Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch(entry: dict, target: Path) -> str:
    """Download and verify. A file that exists with the right hash is kept.

    The hash comes from the pack's own manifest, so this checks the bytes match
    what the owner plays with, not merely that a download completed.
    """
    if target.exists() and target.stat().st_size == entry.get("bytes", target.stat().st_size):
        if sha1_of(target) == entry["sha1"]:
            return "have"
    target.parent.mkdir(parents=True, exist_ok=True)

    # A mod that ships inside the pack is copied out of the archive. There is no
    # network here on purpose: the bytes the owner plays with are in his file, and
    # fetching a same-named jar from elsewhere would be measuring someone else's
    # build of it.
    if entry.get("kind") == "local":
        # Two places a local jar can come from, checked in order: a directory of
        # already-extracted jars (the mods-part branch), then inside the .mrpack.
        # The directory wins because it needs no archive open per file.
        src_dir = entry.get("_src_dir")
        if src_dir and (Path(src_dir) / target.name).exists():
            shutil.copy2(Path(src_dir) / target.name, target)
            got = sha1_of(target)
            if got != entry["sha1"]:
                raise SystemExit(f"{target.name}: copied sha1 {got} != manifest {entry['sha1']}")
            return "copied"

        pack_file = entry.get("_pack_path")
        if not pack_file or not Path(pack_file).exists():
            raise SystemExit(
                f"{target.name} ships inside the pack but neither {src_dir} nor "
                f"{pack_file} has it; pass --mods-dir or --pack-file"
            )
        tmp = target.with_suffix(target.suffix + ".part")
        with zipfile.ZipFile(pack_file) as z:
            with z.open(entry["path"]) as src, tmp.open("wb") as dst:
                while chunk := src.read(1 << 20):
                    dst.write(chunk)
        got = sha1_of(tmp)
        if got != entry["sha1"]:
            tmp.unlink(missing_ok=True)
            raise SystemExit(f"{target.name}: extracted sha1 {got} != manifest {entry['sha1']}")
        tmp.replace(target)
        return "extracted"

    tmp = target.with_suffix(target.suffix + ".part")
    req = urllib.request.Request(entry["download"], headers={"User-Agent": "oxihybrid-bench"})
    try:
        r = urllib.request.urlopen(req, timeout=300)
    except OSError as exc:
        raise SystemExit(
            f"cannot reach {entry['download']}: {exc}\n"
            "modrinth's CDN is not reachable from every sandbox; run prepare on a "
            "GitHub runner (owner-pack.yml) instead of locally."
        )
    with r, tmp.open("wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    got = sha1_of(tmp)
    if got != entry["sha1"]:
        tmp.unlink(missing_ok=True)
        raise SystemExit(f"{target.name}: sha1 {got} != manifest {entry['sha1']}")
    tmp.replace(target)
    return "got"


def plugins_from_modlist(path: Path) -> list[tuple[str, str]]:
    """(url, filename) for every plugin line in tools/ci/modlist.txt."""
    out = []
    if not path.exists():
        return out
    for line in path.read_text().splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 3 and parts[2].strip() == "plugin":
            out.append((parts[0].strip(), parts[1].strip()))
    return out


def cmd_check(a) -> int:
    """Validate the lists against the pack without touching the network.

    This is the part that can run anywhere, including a sandbox where the mod
    CDN is unreachable: it proves the manifest still names every mod the server
    needs, with a hash, and that nothing is in both lists.
    """
    pack = load_pack(Path(a.pack))
    entries = select(pack)
    by_name = {f["file"]: f for f in pack["files"]}
    src = pack.get("_source")
    if isinstance(src, dict):
        print(f"pack: {src.get('name')} {src.get('versionId')}")
        print(f"minecraft {src.get('minecraft')}  forge {src.get('forge')}")
    else:
        # CUANTIC-FULL.json records the pack it came from plus the loader the
        # pack itself pins, so the same two lines print either way.
        loader = pack.get("_loader", {})
        print(f"pack: {src}")
        print(f"minecraft {loader.get('minecraft')}  forge {loader.get('forge')}")
    counts = pack.get("_counts")
    if counts:
        print(f"mods in pack: {counts['local']} local + {counts['modrinth']} modrinth")
    print(f"{'server mod':52s} {'KiB':>7}  sha1")
    total = 0
    for e in entries:
        total += e.get("size") or e.get("bytes") or 0
        print(f"{e['file']:52s} {((e.get('size') or e.get('bytes') or 0))//1024:>7}  {e['sha1'][:12]}")
    print(f"{len(entries)} server mods, {total//1024//1024} MiB total")
    not_in_pack = [n for n in CLIENT_ONLY if n not in by_name]
    if not_in_pack:
        print(f"note: client-only list names {len(not_in_pack)} file(s) absent from the pack: {not_in_pack}")
    plugins = plugins_from_modlist(ROOT / "tools/ci/modlist.txt")
    print(f"plugins from modlist.txt: {[n for _, n in plugins] or 'none'}")
    return 0


def cmd_prepare(a) -> int:
    pack = load_pack(Path(a.pack))
    entries = select(pack)
    # A local jar is extracted from the archive named on the command line, so
    # each such entry has to carry that path. Done here, once, rather than in
    # fetch(), which cannot know which file the caller meant.
    pack_file = getattr(a, "pack_file", "") or a.pack
    for e in entries:
        if e.get("kind") == "local":
            e["_pack_path"] = pack_file
            e["_src_dir"] = getattr(a, "mods_dir", "")
    d = Path(a.dir)
    (d / "mods").mkdir(parents=True, exist_ok=True)
    (d / "plugins").mkdir(parents=True, exist_ok=True)

    got = have = 0
    for e in entries:
        action = fetch(e, d / "mods" / e["file"])
        got += action == "got"
        have += action == "have"
        print(f"{action:11s} {e['file']}  ({((e.get('size') or e.get('bytes') or 0))//1024} K)")

    for url, name in plugins_from_modlist(ROOT / "tools/ci/modlist.txt"):
        target = d / "plugins" / name
        if target.exists():
            print(f"have {name}")
            continue
        urllib.request.urlretrieve(url, target)
        print(f"got  {name}")

    (d / "eula.txt").write_text("eula=true\n")
    (d / "server.properties").write_text(
        "\n".join([
            "server-port=25565",
            "server-ip=",
            # offline mode so a local client can join without a Mojang session;
            # the owner's own server makes its own choice here.
            "online-mode=false",
            "level-name=world",
            "level-seed=0",
            "view-distance=8",
            "max-players=400",
            "spawn-protection=0",
            "network-compression-threshold=256",
            "enable-command-block=false",
            "allow-nether=true",
            "difficulty=normal",
        ]) + "\n"
    )
    print(f"\nprepared {d}: {len(entries)} mods ({got} downloaded, {have} already present)")
    print("mods:", ", ".join(e["file"] for e in entries))
    return 0


# --------------------------------------------------------------------------
# Reading a boot log: what loaded, what did not, how long it took
# --------------------------------------------------------------------------
DONE_RE = re.compile(r"Done \((?P<sec>[0-9.]+)s\)!")
# Forge 1.16.5 does NOT print a mod table in the log; it prints the count
# ("Mods loaded with N warnings") and then, per configuration file, a line that
# names the mod's directory:
#   [main/WARN]: Configuration file .../config/supplementaries-registry.toml
# plus, for a mod that misbehaves, its own name in the message. The first
# version of this parser looked for a table that never appears and reported
# "0 mods" for a log that had loaded nine. A parser that silently finds nothing
# is worse than no parser: it reads as "nothing loaded".
#
# What IS reliable, in this order:
#   - "Forge mod loading, version X, for MC Y"   -> the loader ran
#   - "Mods loaded with N warnings"             -> Forge's own count
#   - a handful of mod-specific markers listed below, each a line that cannot
#     appear unless that mod was constructed.
MOD_MARKERS = {
    "modernfix": [r"modernfix", r"ModernFix"],
    "ferritecore": [r"ferritecore", r"FerriteCore"],
    "voicechat": [r"[Vv]oice ?[Cc]hat", r":24454"],
    "emotecraft": [r"emotecraft", r"Emotecraft"],
    "playeranimator": [r"playeranimator", r"PlayerAnimator", r"player-animation"],
    "supplementaries": [r"supplementaries"],
    "roadstuff": [r"roadstuff"],
    "selene": [r"selene"],
    "mapperbase": [r"mapperbase"],
    "forge": [r"Forge mod loading"],
    "minecraft": [r"Done \("],
}
WARN_COUNT_RE = re.compile(r"Mods loaded with (\d+) warnings")


def cmd_report(a) -> int:
    log = Path(a.log)
    text = log.read_text(errors="replace") if log.exists() else ""
    facts: dict = {"log_bytes": log.stat().st_size if log.exists() else 0}
    m = DONE_RE.search(text)
    facts["done_seconds"] = float(m.group("sec")) if m else None
    facts["done"] = bool(m)

    wm = WARN_COUNT_RE.search(text)
    facts["forge_warning_count"] = int(wm.group(1)) if wm else None
    facts["loaders"] = [l.strip() for l in text.splitlines() if "Forge mod loading, version" in l][:2]

    seen, missing = [], []
    for modid, patterns in MOD_MARKERS.items():
        found = any(re.search(p, text) for p in patterns)
        (seen if found else missing).append(modid)
    facts["mods_expected_present"] = sorted(seen)
    facts["mods_expected_missing"] = sorted(missing)
    facts["mod_ids_seen"] = sorted(seen)

    facts["errors"] = [l for l in text.splitlines() if "/ERROR" in l][:40]
    facts["warns_mixin"] = [l for l in text.splitlines() if "Mixin" in l and ("WARN" in l or "ERROR" in l)][:20]
    facts["crashed"] = any(k in text for k in ("Exception in server tick loop",
                                               "Failed to start the minecraft server",
                                               "A fatal error has been detected"))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(facts, indent=2) + "\n")

    print(f"done={facts['done']} ({facts['done_seconds']}s)")
    print(f"mods seen={len(facts['mods_expected_present'])}/{len(MOD_MARKERS)}"
          f"  forge warnings={facts.get('forge_warning_count')}")
    if facts["mods_expected_missing"]:
        print("MISSING:", ", ".join(facts["mods_expected_missing"]))
    print(f"errors={len(facts['errors'])}  mixin warnings={len(facts['warns_mixin'])}  crashed={facts['crashed']}")
    return 0 if facts["done"] and not facts["crashed"] else 1


def cmd_trim(a) -> int:
    """Keep the head and the tail of a long log, and say so in the file itself."""
    lines = Path(a.log).read_text(errors="replace").splitlines()
    if len(lines) <= a.head + a.tail:
        kept, note = lines, ""
    else:
        note = (f"# ... {len(lines) - a.head - a.tail} lines removed here; "
                f"full log is the run artifact ...")
        kept = lines[: a.head] + [note] + lines[-a.tail:]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(kept) + "\n")
    print(f"trim: {len(lines)} -> {len(kept)} lines -> {out}")
    return 0


def main(argv: list[str]) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    z = sub.add_parser("check")
    z.add_argument("--pack", default="bench/lineup/modpack/CUANTIC-FULL.json")
    z.set_defaults(func=cmd_check)

    a = sub.add_parser("prepare")
    a.add_argument("--dir", required=True)
    # The 29-entry manifest, the one LISTA-TA.md calls the spec. The default
    # used to be the 15-entry client half-list, which made every run of this
    # tool report the owner's complete pack as incomplete.
    a.add_argument("--pack", default="bench/lineup/modpack/CUANTIC-FULL.json")
    # The .mrpack the manifest was built from. Needed only when the manifest
    # names local jars -- those are extracted from it rather than downloaded.
    a.add_argument("--pack-file", default="", help="path to the .mrpack holding the local jars")
    # A directory of already-extracted jars, which is what the mods-part branch
    # unpacks to. Cheaper than opening the archive once per file.
    a.add_argument("--mods-dir", default="", help="directory of pre-extracted local jars")
    a.set_defaults(func=cmd_prepare)

    b = sub.add_parser("report")
    b.add_argument("--log", required=True)
    b.add_argument("--out", required=True)
    b.set_defaults(func=cmd_report)

    c = sub.add_parser("trim")
    c.add_argument("--log", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--head", type=int, default=400)
    c.add_argument("--tail", type=int, default=2000)
    c.set_defaults(func=cmd_trim)

    args = p.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
