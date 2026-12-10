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
    "net/minecraft/util/math/shapes/VoxelShapes.java": """
package net.minecraft.util.math.shapes;

public final class VoxelShapes {
    public static VoxelShape func_241457_a_(
            net.minecraft.world.IBlockReader world,
            net.minecraft.entity.Entity entity,
            net.minecraft.util.math.AxisAlignedBB box,
            ISelectionContext context) {
        return VoxelShapes.empty();
    }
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
        ok(set(named) == present,
           f"mixins.json names exactly the classes on disk ({sorted(present)})")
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
        ok(cfg.get("injectors", {}).get("defaultRequire") == 0,
           "defaultRequire is 0, so a mixin that cannot attach is skipped, not fatal")

        # A refmap is generated by the Mixin annotation processor inside a
        # ForgeGradle build. This project has no such build: the jar is made by
        # a bare javac plus one stub annotation. Naming a refmap file that is
        # never generated makes Mixin unable to resolve the target, and the
        # failure reads like a wrong method name. Absent is the correct state
        # here, so its presence is a failure, not a nicety.
        # Absent and false are different: `"refmap": "x.json"` with a file that
        # was never generated is a mixin that cannot resolve the target, and
        # `"refmap": false` is the documented way to say "resolve names
        # literally". The old check demanded absence, which passed for the day
        # the config had no key at all -- and a config with no key and a config
        # with the wrong value fail the same way.
        ok(cfg.get("refmap", False) is False,
           "mixins.json sets refmap=false (names resolve literally, no processor)")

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
        import tomllib
        toml = tomllib.loads(MODS_TOML.read_text(encoding="utf-8"))
        ok(toml.get("mixins") == "oxihybrid-core.mixins.json",
           "mods.toml declares the mixin config as a top-level key")
        # And the config file must be in the jar's source resources, or the key
        # names a file the build has nothing to copy.
        ok(CONFIG.is_file() and CONFIG.name == toml.get("mixins"),
           f"the named config exists in resources ({CONFIG.name})")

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

    print(f"\n{checks} checks, {len(fails)} failed")
    for f in fails:
        print(f"  FAIL {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
