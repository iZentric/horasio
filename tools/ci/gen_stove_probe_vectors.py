#!/usr/bin/env python3
"""Regenerate the golden vectors inside tools/ci/stove_so_probe.c.

WHY A GENERATOR AND ONE CHANGED EXCEPTION
-----------------------------------------
The probe asserts the same vectors as `native/kernels/stove_cook/tests/golden.rs`,
and that file says, in its own header, that regenerating expectations from the
kernel's output makes the test stop testing anything. Hand-copying them into C
has the same disease with more typing: one transcription slip and the probe
agrees with a kernel that is wrong.

So the C literals are produced from the Rust test source, which is itself
generated from a hand transcription of FarmersDelight's `StoveTileEntity`.

Usage: python3 tools/ci/gen_stove_probe_vectors.py [--check]
  --check  exit 1 if the C file's vectors differ from what this would write
"""
from __future__ import annotations

import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[2]
GOLD = ROOT / "native/kernels/stove_cook/tests/golden.rs"
PROBE = ROOT / "tools/ci/stove_so_probe.c"
MARK_LIT = "/* ---- the lit tick: generated"
MARK_COOL = "/* ---- cooling: also generated"


def arr(values: str, ty: str) -> str:
    parts = [v.strip().replace("i32", "").replace("u8", "").strip()
             for v in values.split(",")]
    parts = [p for p in parts if p]
    if len(parts) != 6:
        raise SystemExit(f"expected 6 values, got {len(parts)}: {values!r}")
    return "{" + ", ".join(f"({ty}){p}" for p in parts) + "}"


def lit_block(src: str) -> str:
    out = []
    for chunk in src.split("// ")[1:]:
        m = re.search(
            r"^(\w+)\s*\n\s*\{\s*\n\s*let mut times = \[([^\]]*)\];\s*\n"
            r"\s*let totals = \[([^\]]*)\];\s*\n\s*let occupied = \[([^\]]*)\];\s*\n"
            r"\s*let mut ready = \[0u8; 6\];\s*\n\s*let rc = (\w+)", chunk)
        if not m:
            continue
        wt = re.search(r"if times != \[([^\]]*)\]", chunk)
        wr = re.search(r"if ready != \[([^\]]*)\]", chunk)
        if not wt or not wr:
            continue
        out.append(f"""    {{
        int32_t before[6] = {arr(m.group(2), "int32_t")};
        int32_t totals[6] = {arr(m.group(3), "int32_t")};
        uint8_t occ[6] = {arr(m.group(4), "uint8_t")};
        int32_t want[6] = {arr(wt.group(1), "int32_t")};
        uint8_t wantr[6] = {arr(wr.group(1), "uint8_t")};
        lit_case("{m.group(1)}", before, totals, occ, want, wantr, 0, cook);
    }}""")
    return "\n".join(out)


def cool_block(src: str) -> str:
    body = src[src.index("fn cool_tick_matches_java"):]
    out = []
    for chunk in body.split("// ")[1:]:
        m = re.search(r"^(\w+)\s*\n\s*\{\s*\n\s*let mut times = \[([^\]]*)\];\s*\n"
                      r"\s*let totals = \[([^\]]*)\];", chunk)
        if not m:
            continue
        wt = re.search(r"if times != \[([^\]]*)\]", chunk)
        if not wt:
            continue
        out.append(f"""    {{
        int32_t before[6] = {arr(m.group(2), "int32_t")};
        int32_t totals[6] = {arr(m.group(3), "int32_t")};
        int32_t want[6] = {arr(wt.group(1), "int32_t")};
        cool_case("{m.group(1)}", before, totals, want, 0, cool);
    }}""")
    return "\n".join(out)


def render(probe: str, lit: str, cool: str) -> str:
    a = probe.index(MARK_LIT)
    a_end = probe.index("    {\n        /* length mismatch", a)
    b = probe.index(MARK_COOL)
    b_end = probe.index('    printf("%s: %d checks, %d failed', b)
    head = probe[:a] + MARK_LIT + (" * the same vectors the Rust test asserts.\n"
                                   "     * Regenerate with tools/ci/gen_stove_probe_vectors.py. ---- */\n")
    mid = probe[a_end:b] + MARK_COOL + (" * Regenerate with tools/ci/gen_stove_probe_vectors.py. ---- */\n")
    return head + lit + "\n" + mid + cool + "\n\n" + probe[b_end:]


def main() -> int:
    gold = GOLD.read_text()
    probe = PROBE.read_text()
    # Strip the existing generated bodies back to their markers first, so this is
    # idempotent rather than additive.
    fresh = render(probe, lit_block(gold), cool_block(gold))
    if "--check" in sys.argv:
        if fresh != probe:
            print("FAIL: the probe's vectors differ from the golden test; "
                  "run tools/ci/gen_stove_probe_vectors.py")
            return 1
        print("ok: the probe's vectors match the golden test")
        return 0
    PROBE.write_text(fresh)
    print(f"wrote {PROBE.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
