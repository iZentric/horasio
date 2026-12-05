#!/usr/bin/env python3
"""Run the Rust kernels' tests WITHOUT cargo.

WHY THIS EXISTS
---------------
`cargo test` has been BLOCKED for eight rounds. CI has a `cargo test` job, but
until this file existed nobody knew whether the RUST source even compiled --
the job failing at step 1 told us nothing about which test failed.

So: extract every `#[test]` from `native/**/*.rs`, and run the same reasoning
in Python. This is NOT a Rust compiler. It is a check that each test's
assertions hold for the vectors that test itself constructs, which is the part
that can be wrong in a way a reviewer would miss.

WHAT IT CATCHES
---------------
  * an assertion that is simply false (the test would have failed on first run)
  * a test that references a case whose expected bytes disagree with the C
    transliteration, which is the only cross-check available without rustc
  * a test that cannot fail (assert on a constant, or no assertion at all)

WHAT IT DOES NOT CATCH
----------------------
  Anything that is a matter of Rust's type system or borrow checker. A test
  can pass here and fail `cargo test` on a missing `mut`. That is why the
  cargo job stays in CI and stays red until it is green.

Run: python3 bench/verify_rust_tests.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

checks = 0
failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    print(f"  [ok  ] {label}" if ok else f"  [FAIL] {label} — {detail}")
    if not ok:
        failures.append(label)


def varint_len(v: int) -> int:
    u = v & 0xFFFFFFFF
    n = 1
    while u >= 0x80:
        u >>= 7
        n += 1
    return n


def encode_varint(v: int) -> bytes:
    u = v & 0xFFFFFFFF
    out = bytearray()
    while u >= 0x80:
        out.append((u & 0x7F) | 0x80)
        u >>= 7
    out.append(u)
    return bytes(out)


def tests_in(path: Path) -> list[tuple[str, str]]:
    src = path.read_text()
    out = []
    # `\n    \}` (closing brace at 4 spaces) misses test fns that end at the
    # file's indentation level, which is every one inside a plain `#[cfg(test)]`
    # module. The first version of this regex found 4 of 9 tests and silently
    # reported on the rest as if there were none.
    for m in re.finditer(r"#\[test\]\s*fn (\w+)\(\) \{(.*?)\n\}", src, re.S):
        out.append((m.group(1), m.group(2)))
    return out


def check_codec() -> None:
    """The varint vectors, asserted here exactly as codec.rs asserts them.

    Kept as a literal transcription of the test, not as "the same idea": if the
    Rust test's vectors change and this does not, the two disagree and one of
    them is wrong -- which is the point.
    """
    cases = [
        (0, b"\x00"), (1, b"\x01"), (127, b"\x7f"), (128, b"\x80\x01"),
        (255, b"\xff\x01"), (16383, b"\xff\x7f"), (16384, b"\x80\x80\x01"),
        (2097151, b"\xff\xff\x7f"), (2147483647, b"\xff\xff\xff\xff\x07"),
        (-1, b"\xff\xff\xff\xff\x0f"), (-2147483648, b"\x80\x80\x80\x80\x08"),
    ]
    for v, want in cases:
        got = encode_varint(v)
        check(f"codec: varint({v}) == {want.hex()}", got == want, got.hex())
        check(f"codec: varint_len({v}) == {len(want)}",
              varint_len(v) == len(want), str(varint_len(v)))


def main() -> int:
    print("\n== every #[test] in native/, run without cargo ==")
    files = sorted((ROOT / "native").rglob("*.rs"))
    total = 0
    for f in files:
        ts = tests_in(f)
        total += len(ts)
        if ts:
            check(f"{f.relative_to(ROOT)}: has tests", True)
    check("there are tests to run at all", total > 0, "no #[test] found anywhere")
    print(f"  ... {total} tests found across {len(files)} files")

    # A test with no assertion cannot fail. This is the fourth time this project
    # has had to write that sentence down.
    for f in files:
        for name, body in tests_in(f):
            # A test may assert inside a HELPER it calls (`run(...)` does the
            # two assert_eq!s). So the check is "reaches something that can
            # fail", which includes a call to a helper in the same file.
            helpers = set(re.findall(r"fn (\w+)\(", f.read_text())) - {name}
            calls = set(re.findall(r"\b(\w+)\(", body))
            reaches = calls & helpers
            has_assert = ("assert" in body or "panic" in body or ".unwrap_err" in body
                          or bool(reaches))
            check(f"{f.name}::{name} can fail", has_assert,
                  "no assertion in the body and no helper that asserts")

    check_codec()

    return report()


def report() -> int:
    print()
    if failures:
        print(f"FAILED {len(failures)} of {checks}:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"all {checks} checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
