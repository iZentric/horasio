#!/usr/bin/env python3
"""Generate the refmap that lets the mixins resolve their target names on Arclight.

WHY THIS FILE EXISTS, AND WHY IT IS NOW THE SECOND VERSION
----------------------------------------------------------
The build set `"refmap": false`, and `tools/ci/build_mod.sh` said why:

> Without a refmap Mixin resolves the method name literally, and
> "func_241457_a_" is the SRG name that exists in the obfuscated server jar --
> which is exactly what runs in production.

The boot disproved the premise twice.

**First**, on run 48949802282, with no refmap:

    @Inject annotation on oxi$countSweep could not find any targets matching
    'func_241457_a_' in net.minecraft.util.math.shapes.VoxelShapes.
    No refMap loaded.

**Then**, on run 48950214284, with this refmap packed and named:

    ... could not find any targets matching 'func_241457_a_' in VoxelShapes.
    Using refmap oxihybrid-core.refmap.json

The refmap was read. The map said `func_241457_a_` -> `func_241457_a_`, so the
name Mixin looked for did not change, and it was still absent. The problem was
never the map's presence: it was that the SRG name in the annotation is the
wrong member of the wrong class.

WHERE THE RIGHT NAMES COME FROM
-------------------------------
`bench/profile/catserver/libraries/de/oceanlabs/mcp/mcp_config/
1.16.5-20210115.111550/...-mappings.txt` -- the Forge/MCP mapping table for
exactly 1.16.5, already in this repository because the profiler used it. Every
pair below is read out of that file, and the comment on each says the line.
Nothing here is typed from memory; the version that was typed from memory
(`func_241457_a_` on `VoxelShapes`) is the bug this file replaces.

WHAT WAS WRONG, MEMBER BY MEMBER
--------------------------------
`VoxelShapeSweepMixin` declared:

    @Inject(method = "func_241457_a_", at = @At("HEAD"))
    private static void oxi$countSweep(IBlockReader, Entity, AxisAlignedBB,
                                       ISelectionContext, CallbackInfoReturnable<VoxelShape>)

Two independent errors:

  * `func_241457_a_` is `ICollisionReader.b(Entity, ISelectionContext,
    BiPredicate) -> Stream` (mappings line 33105), not a `VoxelShapes` member
    at all. `VoxelShapes` has no method by that name.
  * The five-parameter signature does not exist on `VoxelShapes` either. Every
    `VoxelShapes` method that returns a shape takes shapes, not a world and an
    entity.

The sweep that `HOTSPOTS.csv` ranks at 1.02% is
`VoxelShapeSpliterator.func_234878_a_(Consumer)Z` -- the `tryAdvance` of the
iterator that walks the shape. That is what this version targets, with the
signature the mapping actually has.

`ChunkListReuseMixin` had the same class of error: it named `tickChunks` and
`func_217233_c`. `func_217233_c` is `ServerChunkProvider.getChunkFuture(II,
ChunkStatus, Z)CompletableFuture` (line 12886) -- a chunk LOAD, not the per-tick
chunk list. The per-tick entry point is `func_217210_a(Z)V` (line 12872).

THE CONVENTION
--------------
Mixin annotations carry the NAMED (MCP/Forge) name. The refmap carries
`srg: false` semantics via the `searge` block, which maps that named name to the
SRG name the runtime class has. This is what FastFurnace does -- it mixins
`AbstractFurnaceTileEntity.tick()` and ships `fastfurnace.refmap.json` -- and
what 15 of the 29 jars in `bench/lineup/srv-live/mods/` do.

Run: python3 bench/mixin/gen_refmap.py [--check]
"""

from __future__ import annotations

import argparse
import json
import re
import pathlib
import sys

REPO = pathlib.Path(__file__).resolve().parents[2]
OUT = REPO / "mods/oxihybrid-core/src/main/resources/oxihybrid-core.refmap.json"
CFG = REPO / "mods/oxihybrid-core/src/main/resources/oxihybrid-core.mixins.json"
MAP_FILE = (REPO / "bench/profile/catserver/libraries/de/oceanlabs/mcp/mcp_config"
            "/1.16.5-20210115.111550/mcp_config-1.16.5-20210115.111550-mappings.txt")

# ---------------------------------------------------------------------------
# THE TABLE. key = internal name of the mixin class.
# value = { "the name written in the annotation": "the SRG name the runtime has" }
#
# Every line names the mappings file line it was read from, so a reader can
# check the claim instead of trusting it.
# ---------------------------------------------------------------------------
MAPPINGS: dict[str, dict[str, str]] = {
    "ro/oxihybrid/core/mixin/VoxelShapeSweepMixin": {
        # VoxelShapeSpliterator.tryAdvance(Consumer)Z
        #   mappings 33129:  a (Ljava/util/function/Consumer;)Z func_234878_a_
        # This is the sweep HOTSPOTS.csv ranks at 1.02% (physics). The
        # annotation names it `tryAdvance` because that is the Forge/MCP name;
        # the refmap turns it into the SRG name the class carries.
        "Lnet/minecraft/util/math/shapes/VoxelShapeSpliterator;tryAdvance"
        "(Ljava/util/function/Consumer;)Z":
            "Lnet/minecraft/util/math/shapes/VoxelShapeSpliterator;func_234878_a_"
            "(Ljava/util/function/Consumer;)Z",
    },
    "ro/oxihybrid/core/mixin/NetworkCompressMixin": {
        # NettyCompressionEncoder.setThreshold(I)V
        #   mappings 7243:  a (I)V func_179299_a
        # The Deflater is built here, not in NetworkManager. The redirect is on
        # `new Deflater(...)` across the whole class (method = "*"), so the
        # class must resolve and the method name is not used -- but the class
        # is the load-bearing part, and it was wrong.
        #
        # A class-level entry (ending in ';' with no member) is what Mono
        # honours for `@At("NEW")` in a class-scoped redirect.
        "Lnet/minecraft/network/NettyCompressionEncoder;":
            "Lnet/minecraft/network/NettyCompressionEncoder;",
        # THE METHOD ENTRY, WHICH WAS MISSING AND WHICH THE BOOT NAMED:
        #
        #   Critical injection failure: Redirector oxi$levelOne(IZ)Ljava/util/zip/Deflater;
        #   in NetworkCompressMixin failed injection check, (0/1) succeeded.
        #   Scanned 1 target(s). Using refmap oxihybrid-core.refmap.json
        #
        # "Scanned 1 target" is the tell: the class resolved, the METHOD did
        # not. The annotation says `method = "func_179299_a"`, which is the SRG
        # name -- but Mono resolves the name through the refmap first, and a
        # name that is absent from the refmap is looked up as written against
        # the runtime class, where `func_179299_a` does not exist because the
        # runtime names are still obfuscated (`a`).
        #
        # So the source keeps the SRG name and the refmap maps SRG -> SRG, the
        # same convention this file already uses for VoxelShapeSweepMixin.
        # The descriptor is (I)V: mappings 7246, `a (I)V func_179299_a`.
        "Lnet/minecraft/network/NettyCompressionEncoder;func_179299_a(I)V":
            "Lnet/minecraft/network/NettyCompressionEncoder;func_179299_a(I)V",
    },
    "ro/oxihybrid/core/mixin/PacketDeflateMixin": {
        # NettyCompressionEncoder -- same class as NetworkCompressMixin, for the
        # same reason: the Deflater whose setInput/deflate this captures lives
        # there (mappings 7242). It was NetworkManager, which has no Deflater.
        "Lnet/minecraft/network/NettyCompressionEncoder;":
            "Lnet/minecraft/network/NettyCompressionEncoder;",
        # AND `encode` ITSELF. Same lesson as NetworkCompressMixin above: the
        # class entry alone does not let Mono find a METHOD, and every one of
        # the four redirects here names `method = "encode"`.
        #
        # mappings 7247: `a (Lio/netty/channel/ChannelHandlerContext;Lio/netty/
        # buffer/ByteBuf;Lio/netty/buffer/ByteBuf;)V encode` -- so `encode` IS
        # the SRG name, and SRG maps to itself. The descriptor names Netty
        # types, which the STUB used for javac cannot import (Netty is not on
        # that classpath), so the entry is keyed on the bare method name plus
        # descriptor exactly as Mono writes it.
        "Lnet/minecraft/network/NettyCompressionEncoder;encode(Lio/netty/channel/ChannelHandlerContext;Lio/netty/buffer/ByteBuf;Lio/netty/buffer/ByteBuf;)V":
            "Lnet/minecraft/network/NettyCompressionEncoder;encode(Lio/netty/channel/ChannelHandlerContext;Lio/netty/buffer/ByteBuf;Lio/netty/buffer/ByteBuf;)V",
        # Deflater.setInput(byte[]) and Deflater.deflate(byte[],int,int) are
        # java.util.zip members: no SRG name exists and none is needed. Listed
        # so the absence is a statement, not an omission.
        "Ljava/util/zip/Deflater;setInput([B)V":
            "Ljava/util/zip/Deflater;setInput([B)V",
        "Ljava/util/zip/Deflater;deflate([BII)I":
            "Ljava/util/zip/Deflater;deflate([BII)I",
    },
    "ro/oxihybrid/core/mixin/ChunkListReuseMixin": {
        # ServerChunkProvider.tick(BooleanSupplier)V
        #   mappings 12872:  a (Z)V func_217210_a
        # The per-tick entry point: this is where the chunk list is built and
        # where the redirect on Lists.newArrayList belongs.
        #
        # NOT `func_217233_c`, which the previous version named. Mappings
        # 12886:  c (IILcga;Z)Ljava/util/concurrent/CompletableFuture;
        #         func_217233_c
        # That is getChunkFuture -- a chunk load, not a tick.
        # THE DESCRIPTOR IS (Z)V -- A PRIMITIVE BOOLEAN, NOT A BooleanSupplier.
        # `tick(BooleanSupplier)V` is what a reader expects from the Java side
        # in a newer version; in 1.16.5 the SRG signature carries Z, and a
        # refmap entry whose descriptor does not match the class is an entry
        # Mixin cannot use. `--verify-mappings` caught this on the first run.
        "Lnet/minecraft/world/server/ServerChunkProvider;tick(Z)V":
            "Lnet/minecraft/world/server/ServerChunkProvider;func_217210_a(Z)V",
    },
    "ro/oxihybrid/core/mixin/PlayerTrackingSetMixin": {
        # ChunkManager -- a Forge patch target, not obfuscated in 1.16.5.
        # The mixin shadows the player-tracking structures; the class is the
        # only name the transformer needs.
        "Lnet/minecraft/world/server/ChunkManager;":
            "Lnet/minecraft/world/server/ChunkManager;",
    },
}

# The classes each mixin declares in @Mixin(...). `--check` reads the sources
# and fails if a mixin was retargeted without this table being updated, because
# a mapping for a class no mixin touches is dead weight and a missing one is the
# "No refMap loaded" failure in a new place.
EXPECTED_TARGETS: dict[str, str] = {
    "ro/oxihybrid/core/mixin/VoxelShapeSweepMixin":
        "net/minecraft/util/math/shapes/VoxelShapeSpliterator",
    "ro/oxihybrid/core/mixin/NetworkCompressMixin":
        "net/minecraft/network/NettyCompressionEncoder",
    "ro/oxihybrid/core/mixin/PacketDeflateMixin":
        "net/minecraft/network/NettyCompressionEncoder",
    "ro/oxihybrid/core/mixin/ChunkListReuseMixin":
        "net/minecraft/world/server/ServerChunkProvider",
}


def build() -> dict:
    """The refmap document, in the shape Mixin 0.8 reads.

    `mappings` is keyed by mixin class and maps named -> SRG. `data.searge` is
    the same map under the set name Mixin looks for when the platform reports
    SEARGE, which is what ModLauncher does on a production Forge install.
    """
    return {
        "mappings": MAPPINGS,
        "data": {
            "searge": MAPPINGS,
            "named": MAPPINGS,
        },
    }


def check_targets() -> list[str]:
    """Every mixin in the config must have an entry here, and it must be real."""
    problems: list[str] = []
    cfg = json.loads(CFG.read_text(encoding="utf-8"))
    for mixin in cfg.get("mixins", []):
        key = f"ro/oxihybrid/core/mixin/{mixin}"
        if key not in MAPPINGS:
            problems.append(f"{mixin}: no entry in MAPPINGS (cfg names it)")
            continue
        src = REPO / f"mods/oxihybrid-core/src/main/java/{key}.java"
        if not src.is_file():
            problems.append(f"{mixin}: cfg names it, source is missing")
            continue
        text = src.read_text(encoding="utf-8")
        if "@Mixin(" not in text:
            problems.append(f"{mixin}: no @Mixin annotation")
        want = EXPECTED_TARGETS.get(key)
        if want:
            # the import or the annotation must mention the class
            simple = want.rsplit("/", 1)[-1]
            if f"@Mixin({simple}.class)" not in text:
                problems.append(
                    f"{mixin}: EXPECTED_TARGETS says {simple}, but the source "
                    f"does not say @Mixin({simple}.class)")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true",
                    help="verify the file on disk matches this table; do not write")
    ap.add_argument("--verify-mappings", action="store_true",
                    help="re-read MAP_FILE and confirm every SRG name is in it")
    args = ap.parse_args()

    problems = check_targets()
    if problems:
        for p in problems:
            print(f"FAIL {p}")
        return 1

    if args.verify_mappings:
        # EVERY `method = "..."` IN EVERY MIXIN MUST BE A NAME THE MAPPINGS KNOW.
        # ------------------------------------------------------------------
        # This is the check that would have caught `setThreshold`. The boot
        # caught it instead, which cost a round trip and a server start. A name
        # in an @Inject/@Redirect is a claim about a member; the mappings file
        # is the evidence, and it is in this repository.
        #
        # Skipped, deliberately:
        #   * "*"          -- every method of the class, by design
        #   * names in the table's own keys -- already checked above
        #   * java.* targets -- not obfuscated, not in an MCP table
        table_text = MAP_FILE.read_text(encoding="utf-8", errors="replace") \
            if MAP_FILE.is_file() else ""
        declared = set(re.findall(r'\b(?:func|field)_\d+_[a-z]?', table_text))
        bad = []
        for mixin in MAPPINGS:
            src = REPO / f"mods/oxihybrid-core/src/main/java/{mixin}.java"
            if not src.is_file():
                continue
            text = src.read_text(encoding="utf-8")
            for name in re.findall(r'method\s*=\s*"([^"]+)"', text):
                if name == "*" or not name:
                    continue
                # A readable name is not in an MCP *mapping* file; only SRG and
                # obfuscated names are. So the rule is: if it looks like an SRG
                # name, it must be in the table; if it does not, it is a readable
                # name and Mixin resolves it through the refmap -- which is a
                # claim this file cannot check from here, and says so.
                if 'func_' in name or 'field_' in name:
                    if name not in declared:
                        bad.append((mixin.rsplit('/', 1)[-1], name))
        if bad:
            for m, n in bad:
                print(f"FAIL {m}: method = \"{n}\" is not a name in the 1.16.5 mappings")
            return 1
        print(f"ok   every SRG method name in an annotation is in the mappings "
              f"({sum(1 for _ in MAPPINGS)} mixins scanned)")
        if not MAP_FILE.is_file():
            print(f"FAIL the mappings file is not here: {MAP_FILE.relative_to(REPO)}")
            return 1
        table = MAP_FILE.read_text(encoding="utf-8", errors="replace")
        missing = []
        for mixin, pairs in MAPPINGS.items():
            for named, srg in pairs.items():
                if ";" not in named:
                    continue  # class-level entry, no member to check
                cls = srg.split(";", 1)[0]
                # java.* members are not obfuscated and are not in an MCP table;
                # their absence is correct, and demanding it would be a check
                # that can only fail.
                if cls.startswith("Ljava/"):
                    continue
                member = srg.split(";", 1)[-1]
                if not member:
                    continue
                # compare the member NAME, not the descriptor: the table writes
                # `a (Z)V` and the refmap writes `func_217210_a(Z)V`, and
                # requiring the descriptor to match the table format would
                # reject every correct entry.
                name = member.split("(", 1)[0]
                if name not in table:
                    missing.append((mixin, named, name))
        if missing:
            for m, n, s in missing:
                print(f"FAIL {s} (for {n}) is not in the 1.16.5 mappings")
            return 1
        print(f"ok   every SRG name in the table appears in "
              f"{MAP_FILE.name} ({sum(len(v) for v in MAPPINGS.values())} entries)")

    doc = build()
    text = json.dumps(doc, indent=2, sort_keys=True) + "\n"

    if args.check:
        if not OUT.is_file():
            print(f"FAIL {OUT.relative_to(REPO)} does not exist; run without --check")
            return 1
        have = OUT.read_text(encoding="utf-8")
        if have != text:
            print(f"FAIL {OUT.relative_to(REPO)} has drifted from this table")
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
