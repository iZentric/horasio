#!/usr/bin/env python3
"""The mixin source parses and names the types Minecraft actually has.

WHY THIS EXISTS, AND WHAT IT DOES NOT PROVE
-------------------------------------------
The first real consumer of a kernel is a Mixin on `VoxelShapes`, and no Forge
toolchain exists in this environment. A file that has never been compiled is a
file that is probably wrong in a way that costs a boot cycle to find: a wrong
parameter type, a method name that does not exist in 1.16.5, an annotation that
does not apply to a static method.

So this compiles it against stubs that mirror the real 1.16.5 signatures, taken
from the MCP names the rest of the project already uses. What that proves:

  * the file is syntactically valid Java 8;
  * every Minecraft type it mentions resolves, and with the shape it uses;
  * every annotation it uses accepts the element it is on;
  * the injection method signature is the one the target method has.

What it does NOT prove: that the MCP name `func_241457_a_` is the right method
IN THIS MINECRAFT BUILD, or that the mixin applies at runtime. Stubs are written
by hand from the names the project already trusts, so a stub can be wrong the
same way the source is wrong. The first boot is the test for that, and
`EntityBoxHook.summary()` is how the boot tells you the answer.

The distinction matters here more than usual: this repo spent a week with five
native methods that could not be called while the log said the native path was
active. A checker that prints PASS for a file it merely parsed would repeat that
mistake with a different noun. Hence the explicit list above of what is proven.

  tools/ci/verify_mixin_sources.py            # compile against stubs, report
  tools/ci/verify_mixin_sources.py --keep     # leave the build dir for reading
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
MIXIN_DIR = ROOT / "mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin"
HOOK_DIR = ROOT / "mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/hook"
# The mixin calls into core/net (PacketCompressHook, DeflaterInput) and into
# core (NativeLibrary). build_mod.sh compiles those in its FIRST javac pass and
# puts them on the second one's classpath, which is why this checker has to do
# the same: a compile check that omits a file the real build includes is a
# check of a different program.
NET_DIR = ROOT / "mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/net"
CONFIG = ROOT / "mods/oxihybrid-core/src/main/resources/oxihybrid-core.mixins.json"
MODS_TOML = ROOT / "mods/oxihybrid-core/src/main/resources/META-INF/mods.toml"

# The stubs. Every type the mixin mentions, with the members it uses and no
# more: a stub with extra members would hide a wrong call, a stub with fewer
# would reject a correct one.
STUBS = {
    # The two types ChunkListReuseMixin names. Found by
    # check_every_import_has_a_stub() BEFORE a build failed on them, which is
    # the whole point of adding that check after being surprised twice.
    "net/minecraft/world/server/ChunkHolder.java": """
package net.minecraft.world.server;

/** Stub: the mixin only puts these in a list. */
public class ChunkHolder {
}
""",
    "net/minecraft/world/server/ServerChunkProvider.java": """
package net.minecraft.world.server;

/** Stub: the mixin targets tickChunks on it. */
public class ServerChunkProvider {
}
""",

    # GUAVA, SAME STORY AS FASTUTIL: it ships with Minecraft, and the same
    # build failed on it next. Only the two static methods the mixin calls.
    "com/google/common/collect/Lists.java": """
package com.google.common.collect;
import java.util.ArrayList;
import java.util.List;
/** Stub: only newArrayList(Iterable), which the mixin redirects. */
public final class Lists {
    private Lists() { }
    public static <E> ArrayList<E> newArrayList(Iterable<? extends E> e) {
        return new ArrayList<E>();
    }
}
""",
    "com/google/common/collect/Iterators.java": """
package com.google.common.collect;
import java.util.Collection;
import java.util.Iterator;
/** Stub: only addAll, which the redirect calls instead of allocating. */
public final class Iterators {
    private Iterators() { }
    public static <T> boolean addAll(Collection<T> addTo, Iterator<? extends T> i) {
        boolean changed = false;
        while (i.hasNext()) { changed |= addTo.add(i.next()); }
        return changed;
    }
}
""",

    # The two net.minecraft types PlayerTrackingSetMixin needs, in the same
    # minimal shape as the stubs above: enough to compile, no behaviour.
    #
    # `ServerPlayerEntity` extends Entity because the mixin declares
    # `Set<ServerPlayerEntity>` and the field it shadows is declared the same
    # way upstream; a bare class would compile too, but a wrong hierarchy is the
    # kind of thing a stub should not invent.
    #
    # `ChunkManager.EntityTracker` is a static nested class -- the mixin targets
    # `ChunkManager.EntityTracker.class`, so the stub must nest it, or the
    # @Mixin target does not resolve and the failure looks like a missing import.
    "net/minecraft/entity/player/ServerPlayerEntity.java": """
package net.minecraft.entity.player;

import net.minecraft.entity.Entity;

public class ServerPlayerEntity extends Entity {
}
""",
    "net/minecraft/world/server/ChunkManager.java": """
package net.minecraft.world.server;

import net.minecraft.entity.Entity;

public class ChunkManager {
    public static class EntityTracker {
        public EntityTracker(ChunkManager parent, Entity entity, int maxDistance,
                             int tickInterval, boolean alwaysUpdateVelocity) { }
    }
}
""",

    # FASTUTIL IS NOT A MISSING DEPENDENCY -- IT SHIPS WITH MINECRAFT.
    # ------------------------------------------------------------
    # PlayerTrackingSetMixin swaps ChunkManager.EntityTracker's HashSet for an
    # ObjectOpenHashSet, which is exactly the substitution Lithium makes. The
    # type is on every 1.16.5 classpath. What it was NOT on is this file's stub
    # list -- so `build_mod.sh` (which compiles the mixins against these stubs,
    # because there is no Forge toolchain here) failed with
    #
    #   error: package it.unimi.dsi.fastutil.objects does not exist
    #
    # and the jar never got built. build.yml does not run build_mod.sh at all,
    # so a green build said nothing about it. Found on the owner's runner, in
    # bench/live/BUILD-FAILED.md, which is why that file exists now.
    "it/unimi/dsi/fastutil/objects/ObjectOpenHashSet.java": """
package it.unimi.dsi.fastutil.objects;
import java.util.Collection;
import java.util.Set;
/** Stub: only the constructor the mixin calls. */
public class ObjectOpenHashSet<K> implements Set<K> {
    public ObjectOpenHashSet() { }
    public ObjectOpenHashSet(Collection<? extends K> c) { }
    public int size() { return 0; }
    public boolean isEmpty() { return true; }
    public boolean add(K k) { return true; }
    public boolean remove(Object o) { return false; }
    public boolean contains(Object o) { return false; }
    public java.util.Iterator<K> iterator() { return null; }
    public Object[] toArray() { return null; }
    public <T> T[] toArray(T[] a) { return a; }
    public boolean containsAll(Collection<?> c) { return false; }
    public boolean addAll(Collection<? extends K> c) { return false; }
    public boolean retainAll(Collection<?> c) { return false; }
    public boolean removeAll(Collection<?> c) { return false; }
    public void clear() { }
}
""",

    # Added when NetworkCompressMixin was written. Without it javac has no type
    # for the @Mixin target and the build fails with "cannot find symbol:
    # class NetworkManager" -- which is exactly how the level-1 deflater first
    # shipped: red build step, no server boot, no measurement, one more hour
    # spent on an import instead of on performance.
    #
    # The stub carries only what the mixin touches: the class name for @Mixin
    # and nothing else, because the constructor redirect is matched by the
    # string "java/util/zip/Deflater", not by a method on this type.
    "net/minecraft/network/NetworkManager.java": """
package net.minecraft.network;

public class NetworkManager {
}
""",
    # THE SWEEP ITSELF, NOT THE CLASS THAT SOUNDS LIKE IT.
    # -------------------------------------------------
    # This stub used to declare `VoxelShapes.func_241457_a_(IBlockReader,
    # Entity, AxisAlignedBB, ISelectionContext)`. That method does not exist.
    # The stub was the only reason it compiled, and it is why the mixin failed
    # at runtime with "could not find any targets matching", twice:
    #
    #   run 48949802282: ... 'func_241457_a_' in VoxelShapes. No refMap loaded.
    #   run 48950214284: ... 'func_241457_a_' in VoxelShapes. Using refmap
    #                    oxihybrid-core.refmap.json
    #
    # The refmap being loaded changed nothing, because the name was wrong and
    # the signature was wrong. `func_241457_a_` is
    # ICollisionReader.b(Entity, ISelectionContext, BiPredicate)Stream
    # (mappings 33105). VoxelShapes has no such member at all.
    #
    # The member the profile actually ranks is
    # VoxelShapeSpliterator.func_234878_a_(Consumer)Z (mappings 33129) -- the
    # tryAdvance of the iterator that walks the shape. So the stub is that
    # class, with that method, and a signature a real implementation could
    # have. A stub that mirrors a method nobody wrote is a compile that proves
    # nothing.
    # NO NETTY IN THIS STUB, AND THAT IS THE POINT.
    # -------------------------------------------
    # The first version declared `extends ChannelOutboundHandlerAdapter` and
    # took `ByteBuf`/`ChannelHandlerContext` parameters, and javac failed on it
    # in the build:
    #
    #   NettyCompressionEncoder.java:4: error: package io.netty.buffer does not exist
    #
    # Netty is not on this compile's classpath and does not need to be. The
    # mixins here redirect `new Deflater(...)` and `Deflater.setInput(...)`:
    # both are java.util.zip, both are in the JDK, and neither needs the
    # Netty types to type-check. A stub that carries a dependency the real
    # compile does not have is a stub that breaks the build it was meant to
    # make possible.
    "net/minecraft/network/NettyCompressionEncoder.java": """
package net.minecraft.network;

import java.util.zip.Deflater;

public class NettyCompressionEncoder {
    private final Deflater deflater;
    public NettyCompressionEncoder(int threshold) {
        this.deflater = new Deflater();
    }
    public void setThreshold(int threshold) {
    }
    public void encode(Object ctx, Object in, Object out) {
    }
}
""",
    "net/minecraft/util/math/shapes/VoxelShapeSpliterator.java": """
package net.minecraft.util.math.shapes;

import java.util.function.Consumer;

public class VoxelShapeSpliterator implements java.util.Iterator<VoxelShape> {
    public boolean tryAdvance(Consumer<? super VoxelShape> action) {
        return false;
    }
    @Override public boolean hasNext() { return false; }
    @Override public VoxelShape next() { return null; }
}
""",
    "net/minecraft/util/math/shapes/VoxelShapes.java": """
package net.minecraft.util.math.shapes;

public final class VoxelShapes {
    public static VoxelShape empty() { return null; }
}
""",
    "net/minecraft/util/math/shapes/VoxelShape.java": """
package net.minecraft.util.math.shapes;

public class VoxelShape {
}
""",
    "net/minecraft/util/math/shapes/ISelectionContext.java": """
package net.minecraft.util.math.shapes;

public interface ISelectionContext {
}
""",
    "net/minecraft/util/math/AxisAlignedBB.java": """
package net.minecraft.util.math;

public class AxisAlignedBB {
    public double minX, minY, minZ, maxX, maxY, maxZ;
}
""",
    "net/minecraft/entity/Entity.java": """
package net.minecraft.entity;

public class Entity {
}
""",
    "net/minecraft/world/IBlockReader.java": """
package net.minecraft.world;

public interface IBlockReader {
}
""",
    "org/spongepowered/asm/mixin/Mixin.java": """
package org.spongepowered.asm.mixin;

import java.lang.annotation.*;

@Retention(RetentionPolicy.RUNTIME)
@Target(ElementType.TYPE)
public @interface Mixin {
    Class<?>[] value() default {};
}
""",
    "org/spongepowered/asm/mixin/injection/At.java": """
package org.spongepowered.asm.mixin.injection;

import java.lang.annotation.*;

@Retention(RetentionPolicy.RUNTIME)
@Target({})
public @interface At {
    String value();
}
""",
    "org/spongepowered/asm/mixin/injection/Inject.java": """
package org.spongepowered.asm.mixin.injection;

import java.lang.annotation.*;

@Retention(RetentionPolicy.RUNTIME)
@Target(ElementType.METHOD)
public @interface Inject {
    String[] method();
    At[] at();
}
""",
    "org/spongepowered/asm/mixin/injection/callback/CallbackInfoReturnable.java": """
package org.spongepowered.asm.mixin.injection.callback;

public class CallbackInfoReturnable<T> {
    public void setReturnValue(T value) { }
}
""",
}

checks = 0
fails: list[str] = []


def ok(cond: bool, what: str) -> None:
    global checks
    checks += 1
    if not cond:
        fails.append(what)
    print(f"  {'ok  ' if cond else 'FAIL'} {what}")



def check_every_import_has_a_stub() -> list[str]:
    """Fiecare import dintr-un mixin are de unde sa vina.

    Descoperit pe runnerul ownerului, pe bucati: primul build a picat pe
    fastutil, al doilea pe guava, si fiecare runda a costat un dispatch
    complet. build_mod.sh compileaza mixin-urile impotriva stub-urilor din
    fisierul asta, deci un import fara stub nu e o eroare de compilare care
    apare local -- apare doar pe masina care chiar construieste jar-ul.

    Verificarea asta intreaba intrebarea o data, pentru toate importurile,
    inainte de orice build.
    """
    problems: list[str] = []
    stubbed = set(STUBS.keys())
    jdk_prefixes = ("java.", "javax.")
    for path in MIXIN_DIR.glob("*.java"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;",
                             text, re.MULTILINE):
            imp = m.group(1)
            if imp.startswith(jdk_prefixes):
                continue
            # SpongePowered Mixin comes from the REAL jar (fetch_mixin_jar.sh),
            # not from STUBS -- build_mod.sh skips those keys on purpose. An
            # annotation is not a stub candidate: a hand-written @interface would
            # compile and then mean something different to Mixin.
            if imp.startswith("org.spongepowered.asm."):
                continue
            # Our own classes: compiled in the first javac pass, on the classpath
            # for the mixin pass. They are not Minecraft types and nothing stubs
            # them.
            if imp.startswith("ro.oxihybrid."):
                continue
            rel = imp.replace(".", "/") + ".java"
            if rel in stubbed:
                continue
            # org.spongepowered.asm.mixin.* are stubbed under their own names too
            problems.append(f"{path.name}: import fara stub de compilare: {imp} "
                            f"(lipseste {rel})")
    return problems


def check_compress_counters() -> list[str]:
    """The counters that make `native=0` a statement instead of an absence.

    The boot line said `native=0 refusals=0` for a whole session, and that had
    two possible meanings: the redirect never fired, or it fired and declined
    every time. Different bugs, different fixes, identical output.

    PacketCompressHook now counts entries and records the first refusal reason.
    This check exists so those cannot be quietly removed again -- a counter
    nobody asserts on is a comment.
    """
    out = []
    hook = ROOT / "mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/net/PacketCompressHook.java"
    if not hook.is_file():
        return ["PacketCompressHook.java is missing"]
    h = hook.read_text(encoding="utf-8", errors="replace")
    if "ENTERED.incrementAndGet()" not in h:
        out.append("PacketCompressHook does not count entries (ENTERED)")
    if "firstRefusal" not in h:
        out.append("PacketCompressHook does not record why it declined")
    if "entered=" not in h:
        out.append("PacketCompressHook.stats() does not publish entered=")
    # AND THE STAGE BEFORE IT. `entered=0` was true and still wrong: the mixin
    # was reached and stopped at its own size gate before calling the kernel, so
    # the counter in the callee said "never fired" about a redirect firing on
    # every packet. `seen=` is the caller's testimony and must exist.
    if "sawPacket" not in h:
        out.append("PacketCompressHook has no sawPacket(): the mixin cannot report"
                   " that it was reached before its own gates")
    if "seen=" not in h:
        out.append("PacketCompressHook.stats() does not publish seen=")
    mixin = ROOT / "mods/oxihybrid-core/src/main/java/ro/oxihybrid/core/mixin/PacketDeflateMixin.java"
    if mixin.is_file():
        m = mixin.read_text(encoding="utf-8", errors="replace")
        if "sawPacket(inputLen)" not in m:
            out.append("PacketDeflateMixin does not call sawPacket(inputLen)")
        # EVERY HANDLER COUNTS ITSELF, ON ITS FIRST LINE.
        # This is the fourth version of this instrument. The first three all
        # counted somewhere other than the entry point and all three reported
        # zero for a mixin that was firing: once inside the callee, once after
        # the inputLen==0 gate, once only on the decode side. A counter that is
        # not on an entry point does not measure entries.
        for handler in ("setInput", "setInputSlice", "deflate", "deflateWhole"):
            needle = 'PacketCompressHook.hit("' + handler + '")'
            if needle not in m:
                out.append("PacketDeflateMixin handler " + handler
                           + " does not count itself (" + needle + " missing)")
        if "hits[setInput=" not in h:
            out.append("PacketCompressHook.stats() does not publish per-handler hits")
        # The call must come BEFORE the size gate. A sawPacket after the gate
        # would report exactly the packets that already passed and reproduce
        # the bug it was added to catch.
        before = m.find("sawPacket(inputLen)")
        gate = m.find("inputLen < PacketCompressHook.NATIVE_MIN")
        if before > 0 and gate > 0 and before > gate:
            out.append("sawPacket() is called AFTER the NATIVE_MIN gate, so it"
                       " cannot see the packets that gate discards")
    # Every refusal must go through decline(), so no path can be silent. A bare
    # FALLBACKS.incrementAndGet() outside decline() is the pattern this
    # prevents; exactly one is expected, inside decline itself.
    bare = h.count("FALLBACKS.incrementAndGet()")
    if bare != 1:
        out.append(f"PacketCompressHook has {bare} bare FALLBACKS increments;"
                   f" every refusal must go through decline() (expected 1)")
    return out


def check_soak_has_two_arms():
    """Soak-ul trebuie sa poata raspunde 'mai usor ca vanilla', nu doar 'o cifra'.

    Un soak cu un brat raporteaza "18 ms la ora 20". Nu e nici bine nici rau
    pana nu stii ce face vanilla la ora 20. Regula proiectului e ca modul sa nu
    fie mai greu decat vanilla fara el, deci instrumentul care verifica regula
    peste o zi trebuie sa aiba doua brate. Verificarea exista pentru ca versiunea
    cu un brat statea in repo aratand completa.
    """
    root = pathlib.Path(__file__).resolve().parents[2]
    sh = root / "tools" / "ci" / "soak.sh"
    cmp_ = root / "tools" / "ci" / "soak_compare.py"
    wf = root / ".github" / "workflows" / "soak.yml"
    for f in (sh, cmp_, wf):
        if not f.exists():
            return "soak harness incomplete: %s is missing" % f.name
    s = sh.read_text()
    if "SOAK_ARM" not in s:
        return "soak.sh has no SOAK_ARM -- one arm cannot compare against vanilla"
    if 'SOAK-$ARM.txt' not in s:
        return ("soak.sh does not name outputs per arm -- the vanilla run would "
                "overwrite the mod run and the comparison would be with itself")
    if "nu a gasit jarul nostru" not in s:
        return ("soak.sh vanilla arm does not verify it removed our jar -- a "
                "vanilla arm that removes nothing measures the same thing twice")
    w = wf.read_text()
    if w.count("SOAK_ARM=") < 2:
        return ("soak workflow runs fewer than two arms -- the comparison would "
                "print LIPSA on every run")
    if "NU SE STIE" not in cmp_.read_text():
        return ("soak_compare.py does not say that one arm proves nothing; it "
                "must refuse to produce a verdict")
    # A WORKFLOW THAT CANNOT BE STARTED IS NOT A HARNESS.
    # soak.yml had workflow_dispatch as its only trigger while living off the
    # default branch, so `gh workflow run soak.yml` answered 404 forever and
    # the project had zero 24h runs while the script looked finished. GitHub
    # registers the dispatch entry only for workflows it has seen run, and it
    # sees runs on the default branch. A push trigger is what creates that run.
    if "  push:" not in w:
        return ("soak workflow has no push trigger -- with workflow_dispatch "
                "alone, and the file not on the default branch, gh workflow run "
                "answers 404 and the soak can never start (hold.yml documents "
                "this at length)")
    if "inputs.runner" not in w:
        return ("soak workflow has no runner input -- the default must be a "
                "runner this repo has proven works (ubuntu-latest boots real "
                "servers in mod-jar.yml), with self-hosted opt-in, otherwise "
                "the workflow only schedules where the runner may not exist")
    if "SOAK_SECONDS" not in s:
        return ("soak.sh cannot express a short run -- SOAK_HOURS is "
                "integer-only in bash, so a smoke test needs SOAK_SECONDS")
    return None


def main() -> int:
    sources = (sorted(MIXIN_DIR.glob("*.java"))
               + sorted(HOOK_DIR.glob("*.java"))
               + sorted(NET_DIR.glob("*.java")))
    ok(bool(sources), f"{len(sources)} source file(s) to compile")

    work = pathlib.Path(tempfile.mkdtemp(prefix="mixincheck-"))
    try:
        stub_src = work / "stubs"
        for rel, body in STUBS.items():
            f = stub_src / rel
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(body, encoding="utf-8")

        # The hook imports the real NativeLibrary, which needs no Minecraft.
        mod_src = ROOT / "mods/oxihybrid-core/src/main/java"
        classpath = []

        # The config must name every class that exists and nothing that does not.
        cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
        named = cfg.get("mixins", []) + cfg.get("client", []) + cfg.get("server", [])
        present = {p.stem for p in MIXIN_DIR.glob("*.java")}
        # A CLASS ON DISK THAT THE CONFIG DOES NOT NAME IS ALLOWED ONLY IF IT
        # SAYS WHY, IN ITS OWN SOURCE.
        # -----------------------------------------------------------------
        # The old rule was exact equality, which meant a mixin could be either
        # loaded or deleted -- no way to keep a file for its compile-time check
        # while leaving it out of the transformer. PlayerTrackingSetMixin is
        # exactly that: it never applied, no row in HOTSPOTS.csv names its
        # class, and a third guess at a field name would be the third guess.
        #
        # So the exception is a written one. A mixin absent from the config must
        # have NOT IN THE CONFIG in its first sixty lines, or this fails. That is
        # the same shape as unwired-native.txt: a debt register, not a slip.
        excluded = {}
        for stem in present - set(named):
            src = MIXIN_DIR / f"{stem}.java"
            head = src.read_text(encoding="utf-8")[:4000]
            if "NOT IN THE CONFIG" not in head:
                excluded[stem] = "no reason in the source"
        ok(not excluded,
           f"every mixin off the config says why ({sorted(excluded)})" if excluded
           else f"mixins.json names every class on disk, or the class says why not "
                f"(excluded: {sorted(present - set(named))})")
        missing = sorted(set(named) - present)
        ok(not missing, f"every mixin the config names exists on disk ({missing})")
        ok(cfg.get("package") == "ro.oxihybrid.core.mixin",
           "mixins.json package is ro.oxihybrid.core.mixin")
        # defaultRequire 0 ON PURPOSE, AND THIS CHECK LEARNED IT LATE.
        # ---------------------------------------------------------
        # It asserted == 1 for a week. The config was changed to 0 with the
        # reason written in it -- an injection point that does not match must be
        # skipped, not fatal, because a server that boots without the hook is
        # the requirement and a server that refuses to boot is not. The checker
        # kept failing the correct file, which makes a checker that people learn
        # to ignore.
        # 1, NOT 0 -- AND THE CHECK HAD IT BACKWARDS.
        # ----------------------------------------
        # It asserted `== 0` with a comment saying a hook that cannot attach
        # should be skipped rather than fatal. That reasoning is right about
        # the INDIVIDUAL injectors and wrong about the DEFAULT.
        #
        # `defaultRequire` is the floor for every injector that does not state
        # its own. At 0, a mixin whose method name silently stopped matching
        # would be skipped and the server would log nothing -- which is exactly
        # the failure this project spent a week on (`reached=0` while the log
        # said the native path was active). At 1, a rename is a load-time error
        # that names itself.
        #
        # The three injectors that must tolerate a mapping difference -- the
        # Lithium ports -- declare `require = 0` on themselves, where the
        # tolerance is a decision with a reason next to it. The default is 1.
        ok(cfg.get("injectors", {}).get("defaultRequire") == 1,
           "defaultRequire is 1: an injector that stops matching fails loudly; "
           "the three with require=0 opt out individually")

        # THE CONFIG MUST NAME A REFMAP, AND THIS CHECK USED TO DEMAND THE
        # OPPOSITE.
        # --------------------------------------------------------------
        # The old reasoning was: a refmap comes from the Mixin annotation
        # processor inside a ForgeGradle build, this project has a bare javac,
        # so `"refmap": false` is the honest setting and names resolve
        # literally against the obfuscated server jar.
        #
        # Two boots disproved the last clause. Arclight is a Forge hybrid: the
        # class Mixin transforms does not answer to every SRG name the way an
        # obfuscated vanilla jar would, and on run 48950214284 the map that WAS
        # loaded changed nothing because the name never existed in the class to
        # begin with.
        #
        # So the check inverts. A config that names no refmap now fails, because
        # a mixin that cannot resolve its target is a hook that silently does
        # nothing, and that failure mode has already cost this project two
        # weeks. `bench/mixin/gen_refmap.py` generates the file and switches the
        # config in one step; `--check` keeps them from drifting.
        refmap = cfg.get("refmap")
        named = isinstance(refmap, str) and refmap.endswith(".json")
        present = named and (CONFIG.parent / refmap).is_file()
        ok(named,
           "mixins.json names a refmap (names cannot resolve literally on Arclight)")
        ok(present,
           f"the refmap it names exists in resources ({refmap!r})")

        # mods.toml must point at the config, at TOP LEVEL. This was wrong once:
        # the key was appended at the end of the file, which put it inside the
        # last [[dependencies]] table, where Forge never reads it.
        #
        # Parsed, not string-matched. The first version of this check split the
        # text on "[[" and searched the part before it -- and a COMMENT two
        # lines above the key contains "[[dependencies.oxihybridcore]]", so the
        # split cut the file in a place that hid the key and the check failed on
        # a correct file. A parser cannot be fooled by a comment; a substring
        # search can, in both directions.
        # THE CONFIG IS NAMED IN THE MANIFEST, NOT IN mods.toml.
        # ------------------------------------------------
        # On Forge 1.16.5 the ModLauncher mixin service reads the jar
        # manifest's `MixinConfigs` attribute. A `mixins=` key in mods.toml is
        # read by a different loader generation and does nothing here -- it sat
        # in this repo for a week while two of five mixins never existed as far
        # as the launcher was concerned.
        #
        # This check required that key and therefore demanded the thing that
        # does not work. It now requires what the loader actually reads, and it
        # reads it from the build script that writes it -- the same source
        # bench/verify_mod_structure.py uses, so the two cannot disagree.
        import re as _re
        build_script = (pathlib.Path(__file__).resolve().parent.parent.parent
                        / "tools" / "ci" / "build_mod.sh")
        named = []
        if build_script.is_file():
            named = _re.findall(
                r'echo "MixinConfigs:\s*([^"]+)"',
                build_script.read_text(encoding="utf-8"))
        ok(bool(named),
           "build_mod.sh writes a MixinConfigs manifest attribute")
        if named:
            ok(CONFIG.is_file() and CONFIG.name == named[0].strip(),
               f"the config the manifest names exists in resources ({CONFIG.name})")

        # File questions first, so the BLOCKED branch below cannot swallow them.
        soak = check_soak_has_two_arms()
        ok(soak is None,
           "soak-ul are doua brate si poate zice 'mai usor ca vanilla'" if soak is None
           else soak)

        counters = check_compress_counters()
        ok(not counters,
           "PacketCompressHook counts entries (" + ", ".join(counters) + ")"
           if counters else
           "PacketCompressHook counts entries and names its first refusal")

        # Only compilation needs a compiler. Everything above answers a
        # question about files, and the BLOCKED branch below must not take
        # those answers down with it.
        javac = shutil.which("javac")
        if not javac:
            # No JDK here. That is BLOCKED, not PASS, and the message says which
            # check is missing rather than pretending the source is fine.
            print("  BLOCKED javac is not in PATH; source not compiled")
            print(f"\n{checks} checks, {len(fails)} failed, 1 blocked")
            return 2

        out = work / "classes"
        out.mkdir()
        stub_files = [str(p) for p in stub_src.rglob("*.java")]
        r = subprocess.run(
            [javac, "--release", "8", "-nowarn", "-d", str(out)]
            + stub_files + [str(s) for s in sources],
            capture_output=True, text=True,
        )
        ok(r.returncode == 0, "mixin and hook compile against the 1.16.5 stubs")
        if r.returncode != 0:
            print("    " + (r.stderr or r.stdout).strip().replace("\n", "\n    ")[:2000])

    finally:
        if "--keep" in sys.argv:
            print(f"  kept {work}")
        else:
            shutil.rmtree(work, ignore_errors=True)


    for f in fails:
        print(f"  FAIL {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
