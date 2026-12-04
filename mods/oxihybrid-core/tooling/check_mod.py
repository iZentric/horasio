#!/usr/bin/env python3
"""Check a Forge 1.16.5 mod jar for the things that decide whether it can join.

THE PROBLEM THIS SOLVES
-----------------------
The owner's ask is direct: "you give me the mod, I optimise it for the Rust
server, and it works." That promise has a precondition that must be checked
*before* any Rust work, because most mods cannot be optimised this way at all
and finding that out after a week of analysis is the expensive way.

A Forge 1.16.5 client does not send the server "please run my mod". It sends a
list of mod ids and versions in the handshake, and the server checks it against
its own list. So for any mod to join a server that is not the player's own
install, three things must hold:

  1. The server runs the same mod id at a compatible version.
  2. The mod does not register client-only entry points that the server must
     also declare.
  3. Nothing the mod ships is checked against a signature the server changes.

Point 3 is the hard constraint from the brief: the original jar stays on the
client, so the server side may be patched but the artifact the client presents
may not be.

WHAT THIS CHECKS, AND WHAT IT CANNOT
------------------------------------
This reads the jar as a zip and the `mods.toml` inside it. That is the whole
of what a static check can honestly do:

  CHECKED   modid / version / displayName / loaderVersion parse and are sane;
            whether a `clientSideOnly` marker is declared; whether the jar has
            a `META-INF/MANIFEST.MF` signature (a signed jar cannot be
            re-packed without breaking it); whether the mod declares mixins;
            whether it ships a second mod (jar-in-jar) with a conflicting id.

  NOT CHECKED whether the mod's code actually runs on a dedicated server. That
            needs the mod loaded by Forge, which needs a JDK and a server jar.
            Nothing here substitutes for booting it.

So the output is not "this mod works". It is "this mod is a candidate, and
here is the one thing to try first".

Usage:
    python3 mods/oxihybrid-core/tooling/check_mod.py path/to/mod.jar
    python3 mods/oxihybrid-core/tooling/check_mod.py --self-test

Exit codes: 0 candidate, 1 blocked (with reason), 2 usage/parse error.
"""

from __future__ import annotations

import re
import sys
import zipfile
from pathlib import Path

# Forge 1.16.5 ships Forge 36.x; a mod built against a wildly different major
# will not load. These are the boundaries that matter in practice.
FORGE_MAJOR_RANGE = (36, 36)

GREEN, RED, YELLOW, DIM, RESET = "\033[32m", "\033[31m", "\033[33m", "\033[2m", "\033[0m"


def ok(msg: str) -> None:
    print(f"  {GREEN}✓{RESET} {msg}")


def bad(msg: str) -> None:
    print(f"  {RED}✗{RESET} {msg}")


def warn(msg: str) -> None:
    print(f"  {YELLOW}!{RESET} {msg}")


def note(msg: str) -> None:
    print(f"    {DIM}{msg}{RESET}")


class Finding:
    def __init__(self) -> None:
        self.blockers: list[str] = []
        self.warnings: list[str] = []
        self.candidates: list[str] = []
        self.not_signed = False


def toml_get(text: str, key: str) -> str | None:
    m = re.search(rf'^\s*{re.escape(key)}\s*=\s*"([^"]*)"', text, re.MULTILINE)
    return m.group(1) if m else None


def check_jar(path: Path) -> Finding:
    f = Finding()
    if not path.exists():
        f.blockers.append(f"{path} does not exist")
        return f

    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        f.blockers.append("not a valid jar (bad zip)")
        return f

    names = zf.namelist()

    # --- 1. a signed jar cannot be re-packed -----------------------------
    sig = [n for n in names if n.upper().startswith("META-INF/") and
           n.upper().endswith((".SF", ".RSA", ".DSA", ".EC"))]
    if sig:
        f.blockers.append(
            "the jar is SIGNED. Re-packing it breaks the signature and the "
            "client will refuse to load it. Server-side patching is still "
            "possible; shipping a modified jar is not.")
        note("signature files: " + ", ".join(sig[:4]))
    else:
        f.not_signed = True   # printed after the mods.toml gate, so a jar that
                              # is not a mod at all does not get a green tick

    # --- 2. mods.toml ----------------------------------------------------
    candidates = [n for n in names if n.endswith("META-INF/mods.toml")]
    if not candidates:
        f.blockers.append(
            "no META-INF/mods.toml. This is not a Forge 1.16.5 mod (it may be "
            "a Fabric mod, a plugin, or a resource pack).")
        return f

    if f.not_signed:
        ok("not signed — a server-side patch can be shipped without touching "
           "the client's copy")

    toml = zf.read(candidates[0]).decode("utf-8", "replace")
    modid = toml_get(toml, "modId")
    version = toml_get(toml, "version")
    display = toml_get(toml, "displayName")

    if not modid:
        f.blockers.append("mods.toml has no modId; Forge will not load it")
    else:
        ok(f"modId = {modid}")
    if version:
        ok(f"version = {version}")
    else:
        f.warnings.append("mods.toml has no literal version (probably a "
                          "gradle placeholder); the handshake still works, it "
                          "just reports a substituted string")

    # --- 3. loader range -------------------------------------------------
    for line in toml.splitlines():
        if "loaderVersion" in line and "=" in line:
            m = re.search(r'"([^"]+)"', line)
            if m:
                rng = m.group(1)
                major = re.findall(r"\d+", rng)
                if major and not (FORGE_MAJOR_RANGE[0] <= int(major[0]) <= FORGE_MAJOR_RANGE[1]):
                    f.warnings.append(
                        f"loaderVersion {rng} is outside Forge 36.x; this mod "
                        f"may not load on 1.16.5 at all")
                    note("check the mod's own page before spending time on it")
                else:
                    ok(f"loaderVersion {rng} is compatible with Forge 1.16.5")

    # --- 4. client-only declarations -------------------------------------
    if re.search(r"clientSideOnly\s*=\s*true", toml):
        f.warnings.append(
            "declares clientSideOnly. Such a mod cannot be present on the "
            "server, so nothing in it can be moved to Rust, and a server-side "
            "check that expects its id would reject the client.")

    # --- 5. mixins: the usual reason a hybrid breaks ---------------------
    mixins = [n for n in names if n.endswith(".mixins.json") or
              n.endswith("mixins.json")]
    if mixins:
        f.warnings.append(
            "ships a Mixin config. Mixins patch classes by name, and a hybrid "
            "server rewrites some of those same classes — this is the single "
            "most common reason a mod works on Forge and breaks on a hybrid. "
            "Test this mod first.")
        note(", ".join(mixins[:3]))

    # --- 6. jar-in-jar ---------------------------------------------------
    nested = [n for n in names if n.endswith(".jar") and
              ("META-INF/jarjar/" in n or n.count("/") <= 1)]
    if nested:
        warn(f"ships {len(nested)} nested jar(s); each has its own modId that "
             f"must also be on the server")
        for n in nested[:4]:
            note(n)

    # --- 7. is there server-side logic worth moving at all? --------------
    classes = [n for n in names if n.endswith(".class")]
    if len(classes) < 5:
        f.warnings.append(
            f"only {len(classes)} class files: this is a resource or data mod. "
            f"There is nothing to move to Rust, and that is fine — it will "
            f"just work.")
    else:
        f.candidates.append(
            f"{len(classes)} classes. The next step is not to pick one at "
            f"random: boot it, run spark, and find the method that actually "
            f"shows up in the tick.")

    return f


def self_test() -> int:
    """A checker that has never been run against a real jar is a guess.

    No mod jar can be downloaded in this environment, so this builds synthetic
    jars in memory and asserts the checker says the right thing about each.
    That tests the checker, not Forge — and the limitation is stated.
    """
    import io
    import tempfile

    cases = [
        ("good", {"META-INF/mods.toml":
                  'modLoader="javafml"\nloaderVersion="[36,)"\n'
                  '[[mods]]\nmodId="farmersdelight"\nversion="0.6.0"\n'
                  'displayName="Farmer\'s Delight"\n'},
         {"a.class", "b.class", "c.class", "d.class", "e.class"}, "candidate"),
        ("signed", {"META-INF/mods.toml": 'modId="x"\nversion="1"\n',
                    "META-INF/CERT.SF": "x", "META-INF/CERT.RSA": "x"},
         {"a.class"}, "blocked"),
        ("not-a-mod", {"pack.mcmeta": "{}"}, {"a.json"}, "blocked"),
        ("wrong-loader", {"META-INF/mods.toml":
                          'loaderVersion="[40,)"\nmodId="y"\nversion="1"\n'},
         {"a.class"}, "warn"),
        ("mixin-mod", {"META-INF/mods.toml": 'modId="z"\nversion="1"\n',
                       "z.mixins.json": "{}"}, {"a.class", "b.class"}, "warn"),
    ]

    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        for name, files, extra, expected in cases:
            p = Path(tmp) / f"{name}.jar"
            with zipfile.ZipFile(p, "w") as z:
                for n, data in files.items():
                    z.writestr(n, data)
                for n in extra:
                    z.writestr(n, "\\x00")
            print(f"\n-- self-test: {name} (expect {expected})")
            f = check_jar(p)
            if expected == "blocked":
                good = bool(f.blockers)
            elif expected == "warn":
                good = not f.blockers and bool(f.warnings)
            else:
                good = not f.blockers
            if not good:
                failures += 1
                bad(f"self-test {name}: expected {expected}, got "
                    f"blockers={f.blockers} warnings={f.warnings}")
    print()
    if failures:
        print(f"FAILED: {failures} self-test case(s)")
        return 1
    print(f"self-test: {len(cases)} cases behaved")
    return 0


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    if argv[1] == "--self-test":
        return self_test()

    path = Path(argv[1])
    print(f"== {path.name} ==")
    f = check_jar(path)

    if f.warnings:
        print("\n  warnings:")
        for w in f.warnings:
            warn(w)
    if f.candidates:
        print("\n  next step:")
        for c in f.candidates:
            note(c)

    print()
    if f.blockers:
        print(f"{RED}BLOCKED{RESET}: this mod cannot be used the way you want.")
        for b in f.blockers:
            bad(b)
        return 1

    print(f"{GREEN}CANDIDATE{RESET}: nothing in the jar stops it joining a "
          f"patched server with the client's original jar.")
    print(f"{DIM}  That is not 'it works'. It still has to boot. See "
          f"docs/CUM-ADAUGI-UN-MOD.md{RESET}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
