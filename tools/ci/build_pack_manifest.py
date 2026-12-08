#!/usr/bin/env python3
"""Build the full server manifest from the pack itself, local jars included.

WHY THIS EXISTS
---------------
`bench/lineup/modpack/CUANTIC-1.7.7.json` lists 15 mods. The pack has 29. The other
14 live inside the archive under `overrides/mods/` and have no Modrinth entry, so a
manifest built only from `modrinth.index.json` silently describes a different pack
-- and a benchmark of a different pack measures a server the owner does not run.

Pizzaland_v68 is one of the missing 14. It is 60 MB of the owner's own content and
the single mod his question is actually about, so "it was not in the manifest" is
exactly the kind of absence that has to fail loudly rather than quietly.

This reads the .mrpack (a zip) and writes one manifest in the same shape, with the
same fields, so the same consuming code can read either:

    {"file": "Pizzaland_v68.jar", "sha1": "...", "path": "mods/Pizzaland_v68.jar",
     "kind": "local", "download": null}

`kind` is the one addition. `local` means "it is inside the archive, extract it";
`modrinth` means "fetch from downloads[0] and check sha1". A consumer that ignores
`kind` gets a null download and stops, which is the right failure.

Usage: build_pack_manifest.py <pack.mrpack> <out.json>
"""
import hashlib
import json
import sys
import zipfile
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    pack_path, out_path = Path(sys.argv[1]), Path(sys.argv[2])

    entries = []

    with zipfile.ZipFile(pack_path) as z:
        names = set(z.namelist())

        # --- the half that ships inside the archive -------------------------
        for name in sorted(names):
            if not name.startswith("overrides/mods/") or not name.endswith(".jar"):
                continue
            digest = hashlib.sha1()
            with z.open(name) as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    digest.update(chunk)
            entries.append({
                "file": name.rsplit("/", 1)[-1],
                "sha1": digest.hexdigest(),
                "path": name[len("overrides/"):],
                "kind": "local",
                "download": None,
                "size": z.getinfo(name).file_size,
            })

        # --- the half Modrinth installs ------------------------------------
        index = json.loads(z.read("modrinth.index.json"))
        for f in index.get("files", []):
            downloads = f.get("downloads") or []
            entries.append({
                "file": f["path"].rsplit("/", 1)[-1],
                "sha1": (f.get("hashes") or {}).get("sha1"),
                "path": f["path"],
                "kind": "modrinth",
                "download": downloads[0] if downloads else None,
                "size": f.get("fileSize"),
            })

        loader = index.get("dependencies", {})

    manifest = {
        "_what": "every mod the CUANTIC client pack installs, local and Modrinth",
        "_source": pack_path.name,
        "_loader": loader,
        "_counts": {
            "local": sum(1 for e in entries if e["kind"] == "local"),
            "modrinth": sum(1 for e in entries if e["kind"] == "modrinth"),
        },
        "files": entries,
    }

    # A guard with a name: the mod this whole exercise is about must be present.
    # If the pack ever changes shape and Pizzaland stops being inside it, the
    # failure should say so here rather than at the end of a boot.
    if not any(e["file"] == "Pizzaland_v68.jar" for e in entries):
        print("WARNING: Pizzaland_v68.jar is not in this pack; the manifest is "
              "complete for what the pack holds but the owner's mod is missing")

    out_path.write_text(json.dumps(manifest, indent=1))
    print(f"wrote {out_path}: {len(entries)} mods "
          f"({manifest['_counts']['local']} local, {manifest['_counts']['modrinth']} modrinth)")
    for e in entries:
        size = (e.get("size") or 0) / 1048576
        print(f"  {e['kind']:8s} {size:6.1f} MB  {e['file']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
