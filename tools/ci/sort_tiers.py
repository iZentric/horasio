#!/usr/bin/env python3
"""Sort the owner's client mods into tiers a dedicated server can survive.

The pack was built for a client. A dedicated server is a different animal: it has
no renderer, no window, and no OpenGL context. A mod that merely optimises
drawing is useless there, and a mod that *references* a client class at load time
takes the whole server down before the first world tick. So the list has to be
split before anything is measured, not after it crashes.

Three outcomes, in order of certainty:

  client-only  renders pixels or opens windows. Never installed on a server.
  perf         changes how the server does its work. Its own tier, because a
               performance mod that crashes should not be blamed on content.
  content      adds items, blocks, entities. Its own tier, because it is the
               tier that is actually being defended.

Usage: sort_tiers.py <src-mods-dir> <out-dir>
Writes <out-dir>/{perf,content}/ and <out-dir>/tiers.json.
"""
import json
import pathlib
import re
import shutil
import sys
import zipfile

# Renders or opens windows. On a server these reference classes that do not
# exist; the failure is at class-load time and takes the boot with them.
CLIENT_ONLY = {
    "rubidium", "oculus", "rubidium-extra", "textruesrubidiumoptions",
    "entityculling", "out_of_sight", "selene", "lazydfu",
}

# Changes how the game does its work rather than what the game contains.
PERF = {
    "clumps", "radon", "ferritecore", "modernfix", "connectivity",
    "entitycollisionfpsfix", "lazydfu", "out_of_sight", "entityculling",
    "rubidium", "oculus", "selene",
}


def mod_ids(jar: pathlib.Path) -> list:
    """The mod ids a jar declares, from mods.toml or fabric.mod.json."""
    ids = []
    with zipfile.ZipFile(jar) as z:
        for name in z.namelist():
            if name.endswith("META-INF/mods.toml"):
                text = z.read(name).decode("utf-8", "replace")
                ids += re.findall(r'^\s*modId\s*=\s*"([^"]+)"', text, re.M)
            elif name.endswith("fabric.mod.json"):
                text = z.read(name).decode("utf-8", "replace")
                ids += re.findall(r'"id"\s*:\s*"([^"]+)"', text)[:2]
    # 'minecraft' and 'forge' are declared as dependencies in the same block and
    # are not this jar's identity.
    return [i for i in dict.fromkeys(ids) if i.lower() not in ("minecraft", "forge")]


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    src = pathlib.Path(sys.argv[1])
    out = pathlib.Path(sys.argv[2])
    for tier in ("perf", "content"):
        (out / tier).mkdir(parents=True, exist_ok=True)

    report = []
    for jar in sorted(src.glob("*.jar")):
        try:
            ids = mod_ids(jar)
        except Exception as exc:                      # noqa: BLE001 - a bad jar is data
            report.append({"jar": jar.name, "tier": "unreadable", "why": str(exc)[:80]})
            continue

        low = {i.lower() for i in ids}
        if low & CLIENT_ONLY:
            report.append({"jar": jar.name, "tier": "client-only", "ids": ids})
            continue

        tier = "perf" if low & PERF else "content"
        shutil.copy2(jar, out / tier / jar.name)
        report.append({"jar": jar.name, "tier": tier, "ids": ids})

    (out / "tiers.json").write_text(json.dumps(report, indent=1))

    counts = {}
    for r in report:
        counts[r["tier"]] = counts.get(r["tier"], 0) + 1
    for r in report:
        print(f"{r['tier']:12s} {r['jar'][:46]:48s} {','.join(r.get('ids', []))[:36]}")
    print()
    for tier, n in sorted(counts.items()):
        print(f"{tier}: {n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
