#!/usr/bin/env python3
"""Every conflict entry must be reachable from a real log line, and applied.

The failure this guards against is the one that already happened three times in
this repo: a fix that is written down and never executed. So the check is not
"does the table look right" but:

  1. every CONFLICTS entry names a file under a server dir, a key, and a
     justification that quotes the log -- no justification, no entry;
  2. applying it to an empty directory produces that file with that key set to
     false;
  3. applying it twice does not duplicate the key;
  4. both call sites exist: mf_hold.sh and lineup.sh must invoke the tool.
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools/ci/hybrid_mod_fixes.py"


def main() -> int:
    sys.path.insert(0, str(ROOT / "tools/ci"))
    import hybrid_mod_fixes as hmf  # noqa: E402

    bad = []
    if not hmf.CONFLICTS:
        bad.append("the table is empty: then this file verifies nothing")

    for cell, rel, key, why in hmf.CONFLICTS:
        if len(why) < 40:
            bad.append(f"{cell}/{key}: justification is {len(why)} chars; it must "
                       f"quote the log line that proves the conflict")
        if not re.match(r"^mixin\.[a-z0-9_.]+$", key):
            bad.append(f"{cell}: key {key!r} is not a modernfix mixin option")
        if not rel.startswith("config/"):
            bad.append(f"{cell}: {rel!r} is not under config/; a mixin switch is "
                       f"read at mixin-init, from the config dir")

        with tempfile.TemporaryDirectory() as td:
            d = pathlib.Path(td)
            for _ in range(2):
                r = subprocess.run([sys.executable, str(TOOL), "--dir", td,
                                    "--cell", cell],
                                   capture_output=True, text=True)
                if r.returncode != 0:
                    bad.append(f"{cell}: apply failed: {r.stderr.strip()[:120]}")
                    break
            f = d / rel
            if not f.exists():
                bad.append(f"{cell}: {rel} was not written")
                continue
            text = f.read_text()
            n = len(re.findall(rf"^{re.escape(key)}\s*=", text, re.M))
            if n != 1:
                bad.append(f"{cell}: {key} appears {n} time(s) after two applies "
                           f"(must be exactly 1, or the second boot doubles it)")
            if f"{key}=false" not in text:
                bad.append(f"{cell}: {key} is not set to false")

    for script in ("tools/ci/mf_hold.sh", "tools/ci/lineup.sh"):
        body = (ROOT / script).read_text()
        if "hybrid_mod_fixes.py" not in body:
            bad.append(f"{script} never calls the tool: the table would be dead")

    for b in bad:
        print(f"  [FAIL] {b}")
    print(f"\n{'FAILED' if bad else 'ok:'} {len(bad)} problem(s); "
          f"{len(hmf.CONFLICTS)} conflict entry(ies)")
    print("A conflict entry earns its line by having a log that proves it and a "
          "call site that runs it. Both were missing from the last three kernels.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
