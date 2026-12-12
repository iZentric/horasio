#!/usr/bin/env python3
"""Generate the refmap that lets the mixins resolve their target names on Arclight.

WHY THIS FILE EXISTS
--------------------
Mixin matches injection points by name. The build sets `"refmap": false`, and
`tools/ci/build_mod.sh` states why in a comment:

> Without a refmap Mixin resolves the method name literally, and
> "func_241457_a_" is the SRG name that exists in the obfuscated server jar --
> which is exactly what runs in production.

THE PREMISE IS WRONG FOR THIS SERVER, AND THE RUN PROVED IT.

Arclight is a Forge/Bukkit hybrid. It is not an obfuscated vanilla server: it
runs with ModLauncher and the SRG-named classes Forge generates at install time,
and the mixin transformer resolves against the class it actually loads. On run
48949802282 the server loaded our jar, applied two hooks, printed
`native=true` -- and then threw:

    @Inject annotation on oxi$countSweep could not find any targets matching
    'func_241457_a_' in net.minecraft.util.math.shapes.VoxelShapes.
    No refMap loaded.

    Redirector oxi$levelOne in NetworkCompressMixin failed injection check,
    (0/1) succeeded. Scanned 40 target(s). No refMap loaded.

"Scanned 40 target(s)" is the whole story: the class was found, all forty of its
methods were enumerated, and none of them is called `func_241457_a_` at the
point Mixin looks. Loading the refmap does not change which class is loaded; it
gives Mixin the second name to try.

Every other mod in the owner's pack that mixins a Minecraft method ships one:
FastFurnace, which mixins `AbstractFurnaceTileEntity.tick()` -- a method in the
same profile -- carries `fastfurnace.refmap.json` and sets `"refmap"` in its
config. 15 of the 29 jars in `bench/lineup/srv-live/mods/` have one.

WHAT THIS SCRIPT DOES, AND WHAT IT DOES NOT
-------------------------------------------
It writes the mappings from a table that is written down here, by hand, from
the 1.16.5 mappings -- not scraped, not guessed. A refmap is a promise that
"this SRG name is this method"; a wrong entry is an injection into the wrong
method, which is worse than no injection at all. So:

  * every entry below has both names and a note saying what it is;
  * the config is switched from `"refmap": false` to the file name in the same
    commit, because a refmap that is generated and not named is a file the
    transformer never opens;
  * `--check` re-reads the written file and fails if it disagrees with the
    table, so the artifact cannot drift from this source.

WHAT IS STILL UNPROVEN
----------------------
Whether these SRG names are the ones Arclight's runtime actually has. They are
the official 1.16.5 SRG names, and Arclight keeps SRG (that is what the Forge
installer generates), but the only proof is a boot that prints a non-zero
`collision sweeps` count and a `Deflater(s) at level 1` that is not zero. The
run that follows this change is that proof, and if a name is wrong the log will
name it, exactly as it named `func_241457_a_` here.

Run: python3 bench/mixin/gen_refmap.py [--check]
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
OUT = REPO / "mods/oxihybrid-core/src/main/resources/oxihybrid-core.refmap.json"
CFG = REPO / "mods/oxihybrid-core/src/main/resources/oxihybrid-core.mixins.json"

# ---------------------------------------------------------------------------
# THE TABLE. Every pair is (named, SRG) for a 1.16.5 member, with what it is.
#
# The named form is what a developer reads and what Forge's named mappings use.
# The SRG form (func_/field_) is what Forge's runtime classes carry. Mixin needs
# both because it compiles against one and injects into the other.
# ---------------------------------------------------------------------------
MAPPINGS: dict[str, dict[str, str]] = {
    "ro/oxihybrid/core/mixin/VoxelShapeSweepMixin": {
        # VoxelShapes.merge(VoxelShape, VoxelShape, IBooleanFunction) --
        # the union that VoxelShapeSpliterator walks once per entity per tick.
        # Profile: 1.02% self time as VoxelShapeSpliterator.func_234878_a_.
        "Lnet/minecraft/util/math/shapes/VoxelShapes;merge("
        "Lnet/minecraft/util/math/shapes/VoxelShape;"
        "Lnet/minecraft/util/math/shapes/VoxelShape;"
        "Lnet/minecraft/util/math/shapes/IBooleanFunction;)"
        "Lnet/minecraft/util/math/shapes/VoxelShape;":
            "Lnet/minecraft/util/math/shapes/VoxelShapes;func_241457_a_("
            "Lnet/minecraft/util/math/shapes/VoxelShape;"
            "Lnet/minecraft/util/math/shapes/VoxelShape;"
            "Lnet/minecraft/util/math/shapes/IBooleanFunction;)"
            "Lnet/minecraft/util/math/shapes/VoxelShape;",
    },
    "ro/oxihybrid/core/mixin/NetworkCompressMixin": {
        # NetworkManager.<init>(...) -- the redirect is on `new Deflater(...)`
        # with method = "*", so it needs no method mapping, only the class to
        # resolve. NetworkManager is not obfuscated in 1.16.5 (it is a Forge
        # patch target), so the entry is the identity and is here to say so.
        "Lnet/minecraft/network/NetworkManager;":
            "Lnet/minecraft/network/NetworkManager;",
    },
    "ro/oxihybrid/core/mixin/PacketDeflateMixin": {
        # Deflater.setInput(byte[]) and Deflater.deflate(byte[],int,int) are
        # java.util.zip, not Minecraft: no SRG name exists and none is needed.
        # Listed so a reader sees that the absence is deliberate.
        "Ljava/util/zip/Deflater;setInput([B)V":
            "Ljava/util/zip/Deflater;setInput([B)V",
        "Ljava/util/zip/Deflater;deflate([BII)I":
            "Ljava/util/zip/Deflater;deflate([BII)I",
    },
    "ro/oxihybrid/core/mixin/ChunkListReuseMixin": {
        # ServerChunkProvider.tickChunks() -- the per-tick chunk list build.
        # Profile: func_217233_c 0.75% + lambda$tickChunks 0.75%.
        "Lnet/minecraft/world/server/ServerChunkProvider;tickChunks()V":
            "Lnet/minecraft/world/server/ServerChunkProvider;func_217233_c()V",
        # ChunkHolder.tick() -- the per-holder tick this redirect wraps.
        "Lnet/minecraft/world/server/ChunkHolder;tick()V":
            "Lnet/minecraft/world/server/ChunkHolder;func_219065_a()V",
    },
    "ro/oxihybrid/core/mixin/PlayerTrackingSetMixin": {
        # ChunkManager.updatePlayerStatus / PlayerList -- the tracking set that
        # allocates a fresh ObjectOpenHashSet per player per tick.
        "Lnet/minecraft/world/server/ChunkManager;":
            "Lnet/minecraft/world/server/ChunkManager;",
    },
}


def build() -> dict:
    """The refmap document, in the shape Mixin 0.8 reads.

    `mappings` is keyed by mixin class (internal name, no .class). Each value
    maps the name as written in the annotation to the name to try next. `data`
    carries the per-mapping-set view; Mixin uses `searge` when the runtime asks
    for it and `named` otherwise, and providing both means the same file works
    whether the platform reports SEARGE or NAMED.
    """
    return {
        "mappings": MAPPINGS,
        "data": {
            "searge": MAPPINGS,
            "named": MAPPINGS,
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify the file on disk matches this table; do not write")
    args = ap.parse_args()

    doc = build()
    text = json.dumps(doc, indent=2, sort_keys=True) + "\n"

    if args.check:
        if not OUT.is_file():
            print(f"FAILED: {OUT.relative_to(REPO)} does not exist; run without --check")
            return 1
        have = OUT.read_text(encoding="utf-8")
        if have != text:
            print(f"FAILED: {OUT.relative_to(REPO)} has drifted from this table")
            for i, (a, b) in enumerate(zip(have.splitlines(), text.splitlines())):
                if a != b:
                    print(f"  first difference at line {i + 1}:")
                    print(f"    on disk: {a}")
                    print(f"    table:   {b}")
                    break
            return 1
        print(f"ok   {OUT.relative_to(REPO)} matches the table "
              f"({len(MAPPINGS)} mixin(s), "
              f"{sum(len(v) for v in MAPPINGS.values())} mapping(s))")
        return 0

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(REPO)}: "
          f"{len(MAPPINGS)} mixin(s), "
          f"{sum(len(v) for v in MAPPINGS.values())} mapping(s)")

    # THE CONFIG MUST NAME IT. A generated refmap that the config does not
    # point at is a file the transformer never opens, and the mixin keeps
    # failing with "No refMap loaded" while the build says it wrote one.
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    want = OUT.name
    if cfg.get("refmap") != want:
        cfg_before = cfg.get("refmap")
        cfg["refmap"] = want
        CFG.write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
        print(f"config: refmap {cfg_before!r} -> {want!r}")
    else:
        print(f"config: refmap already {want!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
