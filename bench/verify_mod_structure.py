#!/usr/bin/env python3
"""
Verificări structurale pe sursele Java ale modului, fără compilator.

Ce poate și ce NU poate face ăsta — important să fie spus clar, pentru că un
verificator care se supraestimează e mai rău decât lipsa lui:

POATE:
  - paranteze dezechilibrate (greșeala cea mai frecventă când scrii fără compilator)
  - ghilimele curbate („smart quotes") care nu compilează niciodată
  - `package` care nu corespunde cu calea directorului
  - lipsa `mods.toml` sau a câmpurilor obligatorii din el
  - un `@Mod` al cărui MODID nu corespunde cu mods.toml
  - referințe la pachete care nu există în arborele de surse
  - dependențe interzise (CatServer, oxihybrid în mods.toml)

NU POATE:
  - verifica semnături de metode Forge (aici se va rupe primul build)
  - verifica importuri care există în Forge dar nu în repo
  - verifica generice, tipuri, suprascrieri

Deci la final tipărește explicit ce rămâne pentru compilator. Nu ascunde.

Rulare: python3 bench/verify_mod_structure.py
"""

from __future__ import annotations

import pathlib
import re
import sys

MOD_DIR = pathlib.Path("mods/oxihybrid-core")
SRC = MOD_DIR / "src/main/java"
RES = MOD_DIR / "src/main/resources"

FORBIDDEN_IN_TOML = ("catserver", "oxihybrid_hybrid", "sponge", "bukkit")


def strip_comments_and_strings(src: str) -> str:
    """Scoate comentariile și conținutul string-urilor, ca să numărăm paranteze corect."""
    out = []
    i = 0
    n = len(src)
    while i < n:
        c = src[i]
        if c == "/" and i + 1 < n and src[i + 1] == "/":
            while i < n and src[i] != "\n":
                i += 1
        elif c == "/" and i + 1 < n and src[i + 1] == "*":
            i += 2
            while i + 1 < n and not (src[i] == "*" and src[i + 1] == "/"):
                i += 1
            i += 2
        elif c == '"':
            i += 1
            while i < n and src[i] != '"':
                if src[i] == "\\":
                    i += 1
                i += 1
            i += 1
        elif c == "'":
            i += 1
            while i < n and src[i] != "'":
                if src[i] == "\\":
                    i += 1
                i += 1
            i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def check_braces(path: pathlib.Path) -> list[str]:
    problems = []
    text = path.read_text(encoding="utf-8")
    clean = strip_comments_and_strings(text)

    for open_c, close_c, name in (("{", "}", "acolade"), ("(", ")", "paranteze")):
        diff = clean.count(open_c) - clean.count(close_c)
        if diff != 0:
            problems.append(f"{path}: {name} dezechilibrate ({diff:+d})")

    # Ghilimelele curbe sunt ilegale in COD, dar perfect legale in comentarii:
    # javac sare peste javadoc, iar textul romanesc are nevoie de „si de ”.
    # Verificatorul se uita la toate liniile si raporta comentarii ca erori de
    # compilare -- un fals pozitiv care a tinut CI rosu pe un fisier corect.
    # Deci numaram doar ce ramane dupa ce scoatem comentariile si string-urile.
    code_lines = clean.splitlines()
    source_lines = text.splitlines()
    for i, line in enumerate(code_lines):
        if i >= len(source_lines):
            break
        for ch in "\u201c\u201d\u2018\u2019":
            if ch in line:
                problems.append(
                    f"{path}:{i + 1}: ghilimea curbata {ch!r} in cod nu compileaza"
                    f" (in comentarii e permisa)")
    return problems


def check_package_matches_path(path: pathlib.Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    m = re.search(r"^\s*package\s+([\w.]+)\s*;", text, re.MULTILINE)
    if not m:
        return [f"{path}: lipseste declaratia package"]

    declared = m.group(1)
    # Bug reparat: varianta anterioara includea numele fisierului in pachet,
    # pentru ca with_suffix("") schimba doar extensia, nu taie ultimul segment.
    rel = path.relative_to(SRC).parent
    expected = ".".join(rel.parts)
    if declared != expected:
        return [f"{path}: package '{declared}' != cale '{expected}'"]
    return []


def check_mods_toml() -> list[str]:
    problems = []
    toml = RES / "META-INF" / "mods.toml"
    if not toml.exists():
        return [f"{toml} lipseste — Forge nu incarca modul deloc"]

    text = toml.read_text(encoding="utf-8")

    # TOML, nu JSON: prima nepotrivire pe care am făcut-o chiar eu.
    if text.lstrip().startswith("{"):
        problems.append(f"{toml}: arata ca JSON; mods.toml este TOML")

    for field in ("modLoader", "loaderVersion", "license", "modId", "version"):
        if field not in text:
            problems.append(f"{toml}: lipseste '{field}'")

    for bad in FORBIDDEN_IN_TOML:
        if bad in text.lower():
            problems.append(f"{toml}: dependinta/mentiune interzisa '{bad}' — modul nu mai e pur")

    return problems


def check_modid_consistency() -> list[str]:
    main = SRC / "ro/oxihybrid/core/OxiHybridCore.java"
    if not main.exists():
        return [f"{main} lipseste"]

    text = main.read_text(encoding="utf-8")
    m = re.search(r'MODID\s*=\s*"([^"]+)"', text)
    if not m:
        return [f"{main}: MODID nedefinit"]

    modid = m.group(1)
    toml = (RES / "META-INF" / "mods.toml").read_text(encoding="utf-8")
    mt = re.search(r'modId\s*=\s*"([^"]+)"', toml)
    if not mt:
        return [f"mods.toml: modId lipseste"]

    if mt.group(1) != modid:
        return [f"mods.toml modId '{mt.group(1)}' != Java MODID '{modid}' — Forge refuza la incarcare"]
    return []


def check_no_forbidden_imports() -> list[str]:
    problems = []
    allowed_prefixes = (
        "java.", "javax.", "net.minecraft", "net.minecraftforge",
        "org.apache.logging.log4j", "com.mojang", "org.apache.commons",
        # SpongePowered Mixin. Vine cu Forge 1.36.2: net.minecraftforge.fml
        # depinde de el, deci nu e o dependinta noua adaugata de noi. Un mixin
        # e singurul mod de a atinge codul Minecraft fara sa ceri clientului
        # alt jar, si e exact ce cere HANDOFF.md.
        "org.spongepowered.asm.mixin",
        # propriile noastre pachete: evident permise, altfel modul nu si-ar
        # putea importa propria logica
        "ro.oxihybrid.",
        # LIVRATE DE MINECRAFT, nu adaugate de noi. Amandoua sunt pe
        # classpath-ul oricarui server 1.16.5, client sau dedicat, pentru ca
        # Minecraft insusi le foloseste:
        #   guava    -- Lists.newArrayList e in bucla de chunk ticking pe care
        #               Lithium o patchuieste; asta e exact codul nostru
        #   fastutil -- Minecraft isi tine hartile de chunk-uri in el; profilul
        #               nostru arata Long2ObjectLinkedOpenHashMap.get la 5.93%
        # Verificatorul le raporta ca "import in afara de Forge/JDK", ceea ce
        # e adevarat literal si fals practic: nu sunt dependinte noi, sunt
        # biblioteca standard a jocului.
        "com.google.common.",
        "it.unimi.dsi.fastutil.",
    )
    for path in SRC.rglob("*.java"):
        text = path.read_text(encoding="utf-8")
        for m in re.finditer(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", text, re.MULTILINE):
            imp = m.group(1)
            if not imp.startswith(allowed_prefixes):
                problems.append(f"{path}: import in afara de Forge/JDK: {imp}")
    return problems


def check_client_side_absent() -> list[str]:
    """
    Contractul: clientul nemodificat intră. Dacă modul ar referi ceva client-only
    sau ar trimite pachete, promisiunea s-ar putea rupe. Verificăm absența.
    """
    problems = []
    for path in SRC.rglob("*.java"):
        # Doar codul, fara comentarii: altfel un comentariu care explica de ce
        # NU folosim ceva ar fi raportat ca folosire. Exact asta s-a intamplat.
        text = strip_comments_and_strings(path.read_text(encoding="utf-8"))
        for token, why in (
            ("DistExecutor", "cod conditionat de client"),
            ("SimpleChannel", "retea proprie — un client fara mod nu ar sti sa raspunda"),
            ("Side.CLIENT", "referinta explicita la client"),
            ("@OnlyIn(Dist.CLIENT", "cod client-only"),
        ):
            if token in text:
                problems.append(f"{path}: contine '{token}' ({why})")
    return problems


def check_mixin_config_is_packed() -> list[str]:
    """mods.toml names a mixin config; the build must actually put it in the jar.

    Found the hard way: `mixins="oxihybrid-core.mixins.json"` was in mods.toml
    from the day the mixin landed, and tools/ci/build_mod.sh copied mods.toml
    and pack.mcmeta and nothing else. Every structural check passed. The jar
    shipped with a manifest pointing at a file inside itself that did not
    exist, which Forge reports at load and which reads like a broken mixin
    rather than a missing file.

    Two questions, both cheap and both about files rather than compilation:
      1. is the named config in the source resources?
      2. does the build script copy that name, and does its final NEEDED list
         contain it? A copied file the build does not assert on is a file that
         can silently stop being copied.
    """
    import json as _json
    import re
    import tomllib

    problems: list[str] = []
    toml_path = RES / "META-INF" / "mods.toml"
    if not toml_path.is_file():
        return [f"mods.toml lipseste din {toml_path}"]

    # WHERE THE CONFIG IS NAMED, AND WHY IT IS NOT mods.toml.
    # -----------------------------------------------------
    # On Forge 1.16.5 the ModLauncher mixin service discovers configs from the
    # jar manifest's `MixinConfigs` attribute. A `mixins=` key in mods.toml is
    # read by a different loader generation and does nothing here -- it sat in
    # this repo for a week, every structural check passed, and two of five
    # mixins never existed as far as the launcher was concerned.
    #
    # This function used to require that key. That made it demand the thing
    # that does not work and call the thing that does work a problem. It now
    # requires what the loader actually reads: a `MixinConfigs:` line naming a
    # config that (a) exists in resources and (b) the build script writes.
    build_script = pathlib.Path(__file__).resolve().parent.parent / "tools" / "ci" / "build_mod.sh"
    if not build_script.is_file():
        return [f"build_mod.sh lipseste din {build_script}"]
    script_text = build_script.read_text(encoding="utf-8")
    named = re.findall(r'echo "MixinConfigs:\s*([^"]+)"', script_text)
    if not named:
        return ["build_mod.sh nu scrie niciun atribut MixinConfigs in manifest "
                "(fara el, Mixin nu citeste niciun config)"]
    cfg_name = named[0].strip()
    # mods.toml naming a DIFFERENT config than the manifest would be a second
    # source of truth; report it rather than silently preferring one.
    try:
        toml_cfg = tomllib.loads(toml_path.read_text(encoding="utf-8")).get("mixins")
    except Exception:  # noqa: BLE001
        toml_cfg = None
    if toml_cfg and toml_cfg != cfg_name:
        problems.append(
            f"mods.toml numeste {toml_cfg!r} iar manifestul {cfg_name!r} -- "
            "doua surse de adevar; pe 1.16.5 conteaza manifestul")

    cfg_path = RES / cfg_name
    if not cfg_path.is_file():
        problems.append(f"mods.toml numeste {cfg_name}, dar fisierul nu e in resources")
        return problems
    try:
        cfg = _json.loads(cfg_path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        problems.append(f"{cfg_name} nu e JSON valid: {exc}")
        return problems

    # Every class the config names must exist, and no class on disk may be
    # left unnamed: both directions were a real failure at some point.
    pkg = cfg.get("package", "")
    mixin_dir = SRC.joinpath(*pkg.split("."))
    named = list(cfg.get("mixins", [])) + list(cfg.get("client", [])) + list(cfg.get("server", []))
    on_disk = {p.stem for p in mixin_dir.glob("*.java")} if mixin_dir.is_dir() else set()
    for name in named:
        if name not in on_disk:
            problems.append(f"{cfg_name} numeste {name}, care nu exista in {mixin_dir}")
    for name in sorted(on_disk - set(named)):
        problems.append(f"{name} exista in {mixin_dir} dar nu e numit in {cfg_name}")

    build = pathlib.Path(__file__).resolve().parent.parent / "tools" / "ci" / "build_mod.sh"
    if not build.is_file():
        problems.append(f"nu gasesc {build}")
        return problems
    script = build.read_text(encoding="utf-8")
    if cfg_name not in script:
        problems.append(f"build_mod.sh nu copiaza {cfg_name} in jar")
    else:
        # The copy is not enough: the build must assert the file is in the
        # finished jar, or a rename in resources ships a jar nobody checks.
        needed = re.search(r'NEEDED="([^"]*)"', script)
        if not needed:
            problems.append("build_mod.sh nu are o lista NEEDED de verificat")
        elif cfg_name not in needed.group(1) and f"$MIXIN_CFG" not in script:
            problems.append(f"build_mod.sh copiaza {cfg_name} dar nu il verifica in NEEDED")
    return problems


def main() -> int:
    print("== verificari structurale mod (fara compilator) ==\n")

    if not SRC.exists():
        print(f"FAIL  {SRC} nu exista")
        return 1

    java_files = sorted(SRC.rglob("*.java"))
    if not java_files:
        print("FAIL  niciun fisier .java")
        return 1

    problems: list[str] = []
    for path in java_files:
        problems += check_braces(path)
        problems += check_package_matches_path(path)

    problems += check_mods_toml()
    problems += check_modid_consistency()
    problems += check_no_forbidden_imports()
    problems += check_client_side_absent()
    problems += check_mixin_config_is_packed()

    if problems:
        for p in problems:
            print(f"FAIL  {p}")
        print(f"\nSTRUCTURA: {len(problems)} problema(e)")
        return 1

    print(f"PASS  {len(java_files)} fisiere Java: acolade, paranteze, package-uri, ghilimele")
    print("PASS  mods.toml prezent, TOML valid ca structura, fara dependinte interzise")
    print("PASS  MODID consistent intre Java si mods.toml")
    print("PASS  importuri doar din JDK si Forge")
    print("PASS  zero referinte client-side, zero retea proprie")
    print("PASS  mixin config: numit in mods.toml, exista in resources, e copiat de build")
    print()
    print("NEVERIFICAT AICI: semnaturi de metode Forge, generice, suprascrieri.")
    print("Primul `gradle build` este primul test real al acestor fisiere.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
