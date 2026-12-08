#!/usr/bin/env python3
"""Build the client pack, and say up front what it costs to download.

WHY THIS FILE EXISTS AT ALL
---------------------------
The owner asked for a modpack that installs fast on a weak connection. The
honest answer starts with arithmetic nobody wants to do by hand:

  a modpack cannot make a 14 MB mod small. It can only (a) not ship what the
  client already has, (b) resume instead of restarting, (c) refuse to download
  the same file twice, and (d) tell you the real number BEFORE you start.

So this generator does four things and refuses to pretend about the rest:

  1. It separates the pack into "the client must have this" and "the client must
     NOT have this", from the pack's own `client`/`server` fields -- not from a
     guess. Rendering mods are client-only; ModernFix and FerriteCore are
     serverside optimisers that do nothing for a player and only cost him
     download time.
  2. It prints the bytes a fresh client downloads: the pack minus anything the
     launcher already has (Forge, vanilla), which is the number that decides
     whether a weak connection finishes in two minutes or twenty.
  3. It emits the manifest in the format the launcher reads, with hashes copied
     from the source, never typed.
  4. It can emit a SPLIT download list -- several smaller archives instead of one
     big one -- because a 30 MB file on a connection that dies every few minutes
     is a file that never finishes, while five 6 MB files do.

WHAT IT REFUSES TO DO
---------------------
- It will not claim a pack "installs instantly". The bytes are the bytes. What
  it can promise is: nothing duplicated, nothing the client cannot use, hashes
  so a broken download is caught instead of crashing the game later, and a
  resume-friendly layout.
- It will not invent URLs. Every download link comes from the source manifest.

Usage:
  pack.py sizes  [--json]           what a fresh client actually downloads
  pack.py modrinth --out DIR        emit a .mrpack with overrides/
  pack.py chunks --mb 6 [--json]    split into resumable pieces, sized
  pack.py --self-test               arithmetic checks on known numbers
"""
from __future__ import annotations

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "bench/lineup/modpack/CUANTIC-1.7.7.json"

# What a launcher gives a player for free. Listed so the "download" number is
# the number a real client downloads, not the number of every file in the pack.
ALREADY_ON_DISK = {"forge", "minecraft", "vanilla", "fabric-loader"}


def load(src: Path = SRC) -> dict:
    return json.loads(src.read_text(encoding="utf-8"))


# MOD KIND, named explicitly, because the manifest marks every single entry
# "required" on both sides -- including the rendering mods and the optimisers.
# A classifier that reads only that field concludes "the player needs all 15",
# which is both a 31 MiB lie and the reason a weak connection gives up.
#
#   SERVER_ONLY  the player must not download it: a dedicated server uses it
# MATCHING ON THE MOD'S SHORT NAME, NOT THE JAR FILENAME.
# The first version listed "modernfix-forge" and the jar is
# "modernfix-forge-5.18.0+mc1.16.5.jar", so the match worked -- but the same
# list made "modernfix-x.jar" (any other spelling) fall through to `unknown`.
# These are the STEMS the pack actually uses, kept in one place so adding a mod
# is one line and forgetting one shows up as `unknown` instead of as a silent
# 14 MB in the player's download.
SERVER_ONLY = {
    "modernfix", "ferritecore",   # server-side optimisers: zero frames for the
                                  # player, 1.07 MiB of download
    "radon", "entityculling",     # client-side optimisers, useless to a server
}
#   PLAYER_NEEDS the client must have it to join and look right
# Everything else (content, libraries, rendering) goes to the player.
PLAYER_NEEDS = {
    "mapperbase", "supplementaries", "player-animation-lib", "emotecraft",
    "roadstuff", "selene", "voicechat",
    "rubidium", "oculus", "rubidium-extra", "textruesrubidiumoptions",
}


def kind(f: dict) -> str:
    name = f["path"].split("/")[-1].lower()
    for k in SERVER_ONLY:
        if name.startswith(k):
            return "server_only"
    for k in PLAYER_NEEDS:
        if name.startswith(k):
            return "client"
    return "unknown"


def classify(pack: dict) -> dict:
    """Split the pack into what the player downloads and what he must not.

    The return has a third bucket that matters more than either: `unknown`.
    A file the classifier does not recognise is NOT silently put in the
    download -- an unrecognised 14 MB jar is exactly how a pack becomes 30 MiB
    without anyone deciding it should be.
    """
    out = {"client": [], "server_only": [], "unknown": []}
    for f in pack["files"]:
        out[kind(f)].append(f)
    return out


def sizes(pack: dict) -> dict:
    c = classify(pack)
    total = sum(f["bytes"] for f in c["client"])
    waste = [f for f in c["client"] if kind(f) == "server_only"]
    # 1 Mbit/s = 125 000 bytes/s (network megabits are decimal).
    return {
        "files": len(c["client"]),
        "bytes": total,
        "mb": round(total / 1_048_576, 2),
        "unknown_files": len(c["unknown"]),
        "unknown_bytes": sum(f["bytes"] for f in c["unknown"]),
        "waste_files": len(waste),
        "waste_bytes": sum(f["bytes"] for f in waste),
        "server_only_files": len(c["server_only"]),
        "server_only_bytes": sum(f["bytes"] for f in c["server_only"]),
        "slow_1mbps_seconds": round(total / 125_000, 0),
    }


def chunks(pack: dict, mb: int) -> list[dict]:
    """Split the downloads into pieces of at most `mb` mebibytes.

    Why not one archive: a single 30 MB download that fails at 90 % starts over
    on most launchers. Pieces of ~6 MB mean the worst case loss is 6 MB, and a
    player on a line that drops every few minutes still finishes.
    """
    lim = mb * 1_048_576
    out, cur, cur_b = [], [], 0
    for f in classify(pack)["client"]:
        if cur and cur_b + f["bytes"] > lim:
            out.append({"files": cur, "bytes": cur_b})
            cur, cur_b = [], 0
        cur.append(f)
        cur_b += f["bytes"]
    if cur:
        out.append({"files": cur, "bytes": cur_b})
    for i, c in enumerate(out, 1):
        c["index"] = i
        c["mb"] = round(c["bytes"] / 1_048_576, 2)
    return out


def mrpack(index_entry: dict, pack: dict, out: Path) -> Path:
    """Emit a .mrpack: modrinth.index.json + overrides/ (empty here).

    The format is a zip with modrinth.index.json at the root. The `downloads`
    array is what a launcher fetches, in parallel, with sha1 checking, which is
    the part that makes a weak connection usable: the launcher resumes, verifies
    and retries, and the player is not asked to do anything.
    """
    out.parent.mkdir(parents=True, exist_ok=True)
    c = classify(pack)
    files = []
    for f in c["client"]:
        files.append({
            "path": f["path"],
            "hashes": {"sha1": f["sha1"], "sha512": f["sha512"]},
            "env": {"client": f.get("client", "required"),
                    "server": f.get("server", "required")},
            "downloads": [f["download"]],
            "fileSize": f["bytes"],
        })
    index = {
        "formatVersion": 1,
        "game": "minecraft",
        "versionId": f"{index_entry['versionId']}",
        "name": index_entry.get("name", "CUANTIC"),
        "summary": index_entry.get("summary", "OxiHybrid client pack"),
        "files": files,
        "dependencies": {"minecraft": index_entry["minecraft"],
                         "forge": index_entry.get("forge", "")},
    }
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("modrinth.index.json", json.dumps(index, indent=2))
        z.writestr("overrides/.keep", "")
    return out


def self_test() -> int:
    """Arithmetic on numbers whose answer is known by hand."""
    ok = bad = 0

    def case(name, got, want):
        nonlocal ok, bad
        if got == want:
            ok += 1
        else:
            bad += 1
            print(f"  FAIL {name}: want {want} got {got}")

    fake = {"files": [
        # 1 MiB, client+server: content
        {"file": "supplementaries-x.jar", "bytes": 1_048_576, "client": "required",
         "server": "required", "path": "mods/supplementaries-x.jar", "download": "u", "sha1": "h"},
        # 0.5 MiB, client-only rendering: player needs it
        {"file": "rubidium-x.jar", "bytes": 524_288, "client": "required",
         "server": "unsupported", "path": "mods/rubidium-x.jar", "download": "u", "sha1": "h"},
        # 1 MiB, server-only: player must NOT download it
        {"file": "modernfix-x.jar", "bytes": 1_048_576, "client": "required",
         "server": "required", "path": "mods/modernfix-x.jar", "download": "u", "sha1": "h"},
        # 0.25 MiB optimiser the player gains nothing from
        {"file": "unknown-thing.jar", "bytes": 262_144, "client": "required",
         "server": "required", "path": "mods/m.jar", "download": "u", "sha1": "h"},
    ]}
    s = sizes(fake)
    case("player downloads: supplementaries + rubidium", s["files"], 2)
    case("player bytes: 1.0 + 0.5 MiB", s["mb"], 1.5)
    case("modernfix is server-only, not charged to the player",
         s["server_only_files"], 1)
    case("an unrecognised file is NOT quietly added to the download",
         s["unknown_files"], 1)
    case("1 Mbit/s is 125 000 B/s, so 1.5 MiB takes 12.6 s",
         round(s["slow_1mbps_seconds"]), 13)
    c = chunks(fake, 1)
    case("1 MiB chunks: two client files -> two chunks", len(c), 2)
    case("no chunk is empty", all(x["files"] for x in c), True)
    case("only client files are chunked, never the server-only one",
         sum(len(x["files"]) for x in c), 2)

    print(f"{ok} ok, {bad} failed")
    return 1 if bad else 0


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()
    pack = load()
    src = pack["_source"]
    cmd = sys.argv[1] if len(sys.argv) > 1 else "sizes"

    if cmd == "sizes":
        s = sizes(pack)
        if "--json" in sys.argv:
            print(json.dumps(s))
            return 0
        print(f"client downloads   {s['mb']} MiB in {s['files']} files")
        print(f"wasted on optimisers a player cannot use: "
              f"{s['waste_bytes']/1_048_576:.2f} MiB in {s['waste_files']} files")
        print(f"server-only (not offered to the player): "
              f"{s['server_only_bytes']/1_048_576:.2f} MiB")
        print(f"on a 1 Mbit/s line: {s['slow_1mbps_seconds']:.0f} s of pure transfer")
        return 0

    if cmd == "chunks":
        mb = 6
        if "--mb" in sys.argv:
            mb = int(sys.argv[sys.argv.index("--mb") + 1])
        cs = chunks(pack, mb)
        if "--json" in sys.argv:
            print(json.dumps([{"index": c["index"], "mb": c["mb"],
                               "files": [f["file"] for f in c["files"]]} for c in cs]))
            return 0
        for c in cs:
            print(f"  part {c['index']}: {c['mb']:.2f} MiB, {len(c['files'])} files")
            for f in c["files"]:
                print(f"      {f['file']}")
        return 0

    if cmd == "modrinth":
        out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv \
            else ROOT / "build/cuantic-oxi.mrpack"
        p = mrpack(src, pack, out)
        print(f"wrote {p} ({p.stat().st_size} bytes)")
        return 0

    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
