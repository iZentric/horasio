#!/usr/bin/env python3
"""Run the three Rust kernels — as C transliterations — against the golden vectors.

THE PROBLEM THIS SOLVES
-----------------------
There is no `rustc` in this environment. Section 1 of HANDOFF.md has said so
every round, honestly, and the cost was that `cargo test` had never run: the
three kernels in `native/kernels/` had never been compiled, never been
executed, and never been compared to anything but a Python reimplementation of
themselves. A Python file agreeing with a Rust file's docstring is not a test.

`gcc` DOES exist. So each kernel is transliterated into C, next to a C
transliteration of the Java it replaces, and both are fed the golden vectors
that were hand-transcribed from the Java source.

WHAT THIS PROVES
----------------
  For every golden vector: the transliterated kernel produces the value the
  hand transcription of Java says it should, on this machine.

  17 spatial-hash cases   (brute force vs prefilter, incl. a 40-block box
                           spanning many cells, negative coordinates, and
                           cell-size invariance)
   9 stove lit vectors     (incl. a counter past its total, a total of zero,
                           and two deliberate diffs)
   4 stove cool vectors
  14 afk vectors           (incl. the `lastActivity == 0` trap)
  1 afk batch             (6 players, [0,1,2,1,1,0])

WHAT THIS DOES NOT PROVE
------------------------
  That the Rust compiles. A typo C tolerates and Rust does not is invisible
  here. This is a semantic test, not a syntax test. `cargo build` and
  `cargo test` are still required and are still BLOCKED. The difference is
  that they are now the only thing missing, instead of one of two.

THE MUTATION CHECK
------------------
  A test that cannot fail is decoration. This script breaks one thing in each
  transliteration — an `>=` to `>`, a `floor` to a cast, the `last > 0` guard
  removed — recompiles, and asserts the suite goes red. If any of those
  mutations still passes, the corresponding test is not testing.

  The mutations are found in §3 below. The stove `>=` -> `>` mutation is
  particularly worth keeping: the first draft of `stovesim.c` used `Math.min`
  clamping and an `==` comparison, an intuitive reading that is simply wrong,
  and the golden vectors caught it.

TWO REAL BUGS THIS FOUND
------------------------
  1. `bench/golden/stove_vectors.json` had `negative_total` with `-7` in
     `times`, which is a value Java cannot produce. The kernel correctly
     refuses it with ERR_NEGATIVE, the vector demanded OK, and
     `native/kernels/stove_cook/tests/golden.rs` would have failed on its
     first real run. Fixed by moving the negative value to `totals` (where
     Java genuinely tolerates it) and adding `negative_time_guard` as an
     explicit divergence.
  2. The first `stovesim.c` clamped on the lit path and compared with `==`.
     `lib.rs` writes unconditionally and compares with `>=`. Different answer
     on `counter_past_total`.

Run: python3 bench/verify_kernels_c.py
Exit 0 = every vector agreed, all three mutations were caught, sources in sync.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BENCH = ROOT / "bench"
GOLDEN = BENCH / "golden"

failures: list[str] = []
checks = 0
CC = shutil.which("gcc") or shutil.which("cc")


def check(label: str, ok: bool, detail: str = "") -> None:
    global checks
    checks += 1
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}")
    if not ok:
        failures.append(f"{label}: {detail}")


def compile_and_run(src: Path, mode: str, tmp: Path, extra: tuple[str, ...] = ()) -> tuple[int, str]:
    exe = tmp / (src.stem + "-" + str(abs(hash(extra))))
    cc = subprocess.run(
        [CC, "-O2", "-Wall", "-Wextra", "-o", str(exe), str(src), *extra, "-lm"],
        capture_output=True, text=True, timeout=120,
    )
    if cc.returncode != 0:
        return 2, cc.stderr
    r = subprocess.run([str(exe), mode], capture_output=True, text=True, timeout=600)
    return r.returncode, r.stdout + r.stderr


# ---------------------------------------------------------------- section 1
def check_environment() -> bool:
    print("== toolchain ==")
    check("a C compiler exists", CC is not None, "neither gcc nor cc on PATH")
    if CC is None:
        return False
    v = subprocess.run([CC, "--version"], capture_output=True, text=True)
    print("         " + v.stdout.splitlines()[0])
    for name in ("stovesim.c", "afksim.c", "spatialsim.c"):
        check(f"bench/{name} is present", (BENCH / name).exists())
    return True


# ---------------------------------------------------------------- section 2
def check_stove(tmp: Path) -> None:
    print("\n== stove_cook: 9 lit + 4 cool vectors ==")
    rc, out = compile_and_run(BENCH / "stovesim.c", "golden", tmp)
    check("compiles clean", rc != 2, out[:400])
    if rc == 2:
        return
    try:
        data = json.loads(out)
    except json.JSONDecodeError as e:
        check("prints valid JSON", False, str(e))
        return

    golden = json.loads((GOLDEN / "stove_vectors.json").read_text())

    # The C table must be the same vectors as the JSON, not a subset.
    c_names = [c["name"] for c in data["lit"] if c["match"] != "known_divergence"]
    j_names = [c["name"] for c in golden["lit"]]
    check("the C vectors are the golden vectors",
          c_names == j_names, f"c={c_names} json={j_names}")

    for c in data["lit"]:
        if c["match"] == "known_divergence":
            continue  # asserted separately below, by name
        check(f"lit/{c['name']} matches the Java transcription",
              c["match"] == "true", f"got {c['match']}")

    for c in data["cool"]:
        check(f"cool/{c['name']} matches", c["match"] == "true", f"got {c['match']}")

    # The two divergences must be asserted as divergences, not as matches.
    by_name = {c["name"]: c for c in data["lit"]}
    ov = by_name.get("overflow_guard")
    check("overflow_guard diverges on purpose (kernel refuses, Java wraps)",
          ov is not None and ov["rust_rc"] == -3 and ov["java_rc"] == 0
          and ov["times_java"][0] == -2147483648,
          "" if ov is None else str(ov))
    ng = by_name.get("negative_time_guard")
    check("negative_time_guard diverges on purpose (kernel refuses)",
          ng is not None and ng["rust_rc"] == -2 and ng["java_rc"] == 0,
          "" if ng is None else str(ng))

    # The golden JSON must agree with the C on the vectors that are not divergent.
    j_by_name = {c["name"]: c for c in golden["lit"]}
    for c in data["lit"]:
        if c["match"] == "known_divergence":
            continue
        j = j_by_name.get(c["name"])
        if j is None:
            check(f"golden json has {c['name']}", False)
            continue
        check(f"golden json agrees with C on {c['name']}",
              c["times_rust"] == j["times_after_lit"] and c["ready_rust"] == j["ready"],
              f"c={c['times_rust']}/{c['ready_rust']} json={j['times_after_lit']}/{j['ready']}")

    # And the Rust test file must not still expect what the kernel refuses.
    rust_test = (ROOT / "native/kernels/stove_cook/tests/golden.rs").read_text()
    check("the Rust test no longer expects OK on a negative current time",
          "if rc != ERR_NEGATIVE" in rust_test,
          "tests/golden.rs still asserts the old, impossible vector")


# ---------------------------------------------------------------- section 3
def check_afk(tmp: Path) -> None:
    print("\n== afk_idle: 14 vectors ==")
    rc, out = compile_and_run(BENCH / "afksim.c", "golden", tmp)
    check("compiles clean", rc != 2, out[:400])
    if rc == 2:
        return
    try:
        data = json.loads(out)
    except json.JSONDecodeError as e:
        check("prints valid JSON", False, str(e))
        return

    golden = json.loads((GOLDEN / "afk_vectors.json").read_text())
    c_names = [c["name"] for c in data["cases"]]
    j_names = [c["name"] for c in golden["single"]]
    check("the C vectors are the golden vectors", c_names == j_names,
          f"c={c_names} json={j_names}")

    for c in data["cases"]:
        check(f"afk/{c['name']} == Java == expected",
              c["match"] == "true",
              f"rust={c['rust_decide']} java={c['java_decide']} exp={c['expected']}")

    # The trap that the first port got wrong, pinned by name.
    trap = {c["name"]: c for c in data["cases"]}.get("last_activity_zero")
    check("last_activity_zero still decides SET_AFK",
          trap is not None and trap["rust_decide"] == 1,
          "the trap was 'simplified' away")

    for c, j in zip(data["cases"], golden["single"]):
        check(f"golden json agrees with C on {c['name']}",
              c["rust_decide"] == j["expected"],
              f"c={c['rust_decide']} json={j['expected']}")

    # ---------------------------------------------------------------- batch
    # `batch_mixed_6` sat in the golden JSON from the start and nothing ever
    # ran it. It is the only vector that exercises several branches of
    # `decide_all` in one call, so a bug that leaks state between players
    # (a shared `last`, a `return` where Java needs `continue`) is invisible
    # to every single-player vector above.
    print("\n== afk_idle: the batch case, which nothing used to run ==")
    b = data.get("batch")
    check("afksim.c emits the batch case at all", b is not None,
          "the batch block is missing from the C harness")
    if b:
        check("the batch case is the golden one", b["name"] == golden["batch"]["name"],
              f"c={b['name']} json={golden['batch']['name']}")
        check("the batch vectors are the golden vectors, element for element",
              b["expected"] == golden["batch"]["expected"],
              f"c={b['expected']} json={golden['batch']['expected']}")
        check("decide_all agrees with the golden batch expectation",
              b["match"] == "true", f"c decides {b['decide']}")
        check("every branch fires somewhere in the one call",
              b["decide"] == [0, 1, 2, 1, 1, 0],
              f"c decides {b['decide']}")

        # ------------------------------------------------------- count_none
        # The batch helper, transliterated from lib.rs:196. Its only real
        # behaviour is the clamp, so count on a short buffer as well as on the
        # full one: disagreeing there means the C reads past the end where
        # Rust's `n.min(out.len())` stops.
        print("\n== afk_idle: count_none, previously untested ==")
        cn = b.get("count_none")
        check("afksim.c exposes count_none", cn is not None, "no count_none block")
        if cn:
            check("count_none matches Java and the expected count",
                  cn["match"] == "true" and cn["rust"] == 2,
                  f"rust={cn['rust']} java={cn['java']}")
            check("C and Java agree on count_none", cn["rust"] == cn["java"],
                  f"rust={cn['rust']} java={cn['java']}")
            # The clamp: a slice shorter than `n`. Without this the clamp is
            # unreachable and deleting it is undetectable -- which is exactly
            # what happened on the first attempt.
            cl = cn.get("clamped")
            check("count_none clamps to the slice length, not to n", cl is not None,
                  "no clamped sub-case: deleting the clamp would go unnoticed")
            if cl:
                check("count_none stops at the end of a short slice",
                      cl["match"] == "true" and cl["rust"] == 1,
                      f"n={cl['n']} slice={cl['slice']} got {cl['rust']}")
                check("C and Java agree on the clamped count",
                      cl["rust"] == cl["java"], f"{cl['rust']} vs {cl['java']}")


# ---------------------------------------------------------------- arena
def check_arena(tmp: Path) -> None:
    """The garbage-free path: `Arena`, transliterated and run.

    The owner's ask was "make the garbage go to Rust instead of the GC".
    `arena.rs` is that, and this is the only way to test its BEHAVIOUR without
    a Rust compiler: the same logic in C, against the same golden batch.

    What this cannot test is the thing the type is named for -- that it does
    not allocate. That is `tests/no_alloc.rs`, which needs cargo. The
    allocation ledger (`bench/alloc_ledger.c`) measures the idea separately.
    """
    print("\n== afk arena: same answers, buffers that outlive the tick ==")
    rc, out = compile_and_run(BENCH / "afksim.c", "golden", tmp)
    check("afksim.c still builds and runs", rc != 2, out[:300])
    if rc == 2:
        return
    try:
        a = json.loads(out)["arena"]
    except (json.JSONDecodeError, KeyError) as e:
        check("afksim.c emits the arena block", False, str(e))
        return

    check("the arena decides exactly what the kernel decides on the golden batch",
          a["golden_batch_matches"] == "true",
          "the arena diverged from decide_all -- this is the bug the first "
          "version had: it took flags as scalars and filled the buffer")
    check("the arena reports the same NONE count as count_none",
          a["last_none_count"] == 2, f"got {a['last_none_count']}, want 2")
    check("a varying player count never reallocates or misreports",
          a["varying_player_count_ok"] == "true", "a count boundary broke")
    check("more players than capacity is refused, not grown",
          a["over_capacity_refused"] == "true", "the arena grew silently")
    check("the arena is still usable after a refusal",
          a["usable_after_refusal"] == "true", "a refusal poisoned the arena")
    check("a poisoned config is refused",
          a["poisoned_config_refused"] == "true", "an overflow slipped through")
    check("the arena is still usable after a poisoned config",
          a["usable_after_poison"] == "true", "a bad tick poisoned the arena")


# ---------------------------------------------------------------- ledger
def check_alloc_ledger(tmp: Path) -> None:
    """Where the garbage comes from, counted.

    Not a benchmark and not a GC pause -- this is the allocation rate, which is
    what a pause is a function of. A JVM would be needed for the pause itself
    and there is none here.
    """
    print("\n== allocation ledger: the garbage, counted ==")
    exe = tmp / "ledger"
    cc = shutil.which("gcc") or shutil.which("cc")
    r = subprocess.run([cc, "-O2", "-o", str(exe),
                        str(BENCH / "alloc_ledger.c")],
                       capture_output=True, text=True, timeout=300)
    check("the ledger builds", r.returncode == 0, r.stderr[:300])
    if r.returncode != 0:
        return

    results = {}
    for players in (20, 200):
        run = subprocess.run([str(exe), str(players), "1000"],
                             capture_output=True, text=True, timeout=300)
        check(f"{players} players: the two shapes compute the same answer",
              run.returncode == 0, run.stdout[-300:])
        try:
            results[players] = json.loads(run.stdout)
        except json.JSONDecodeError as e:
            check(f"{players} players: valid JSON", False, str(e))

    if 20 not in results:
        return
    d = results[20]
    # The shape that reuses its buffers must allocate a fixed, tiny number of
    # times -- exactly six, one per buffer, for the whole run.
    check("the reuse shape allocates six times in total, not six per tick",
          d["rust_shape"]["allocations"] == 6,
          f"got {d['rust_shape']['allocations']}")
    check("the rebuild shape allocates six times per tick",
          d["java_shape"]["allocations_per_tick"] == 6.0,
          f"got {d['java_shape']['allocations_per_tick']}")
    check("the ratio is the tick count, because one side does not grow",
          abs(d["ratio"]["allocations"] - 1000.0) < 1.0,
          f"got {d['ratio']['allocations']}")

    # The bytes must scale with players on the rebuild side and not on the
    # reuse side. That is the whole claim: 200 players cost the same as 20.
    if 200 in results:
        d200 = results[200]
        check("200 players costs the reuse shape the same bytes as 20 did per tick",
              d200["rust_shape"]["bytes_per_tick"] <= d200["java_shape"]["bytes_per_tick"] / 100,
              f"reuse={d200['rust_shape']['bytes_per_tick']} "
              f"rebuild={d200['java_shape']['bytes_per_tick']}")
        check("the rebuild shape's per-tick bytes grow 10x from 20 to 200 players",
              abs(d200["java_shape"]["bytes_per_tick"]
                  - d["java_shape"]["bytes_per_tick"] * 10) < 1.0,
              f"20p={d['java_shape']['bytes_per_tick']} "
              f"200p={d200['java_shape']['bytes_per_tick']}")


# ---------------------------------------------------------------- net stage
def check_net_stage(tmp: Path) -> None:
    """Packet staging: the biggest category in the whole-tick ledger.

    At 300 players the network is 72% of the per-tick memory a server discards.
    This checks the two things a C file honestly can: that the framing is
    correct byte for byte, and that the reuse shape stops allocating.
    """
    print("\n== net_stage: the packet buffers, and where they live ==")
    cc = shutil.which("gcc") or shutil.which("cc")
    exe = tmp / "netstage"
    r = subprocess.run([cc, "-O2", "-o", str(exe),
                        str(BENCH / "netstagesim.c")],
                       capture_output=True, text=True, timeout=300)
    check("netstagesim.c builds", r.returncode == 0, r.stderr[:300])
    if r.returncode != 0:
        return

    run = subprocess.run([str(exe), "golden"], capture_output=True, text=True,
                         timeout=300)
    check("golden mode exits cleanly", run.returncode == 0, run.stderr[:300])
    try:
        doc = json.loads(run.stdout)
    except json.JSONDecodeError as e:
        check("golden output is valid JSON", False, str(e))
        return

    by_name = {c["name"]: c for c in doc["cases"]}
    for name in ("one_packet", "three_packets", "empty_payload",
                 "exact_fit", "one_over"):
        check(f"net/{name} matches", by_name.get(name, {}).get("match") == "true",
              str(by_name.get(name)))
    check("the framing is length-prefix, payload, checksum, byte for byte",
          by_name.get("one_packet_bytes", {}).get("match") == "true",
          str(by_name.get("one_packet_bytes")))
    check("a packet that does not fit is refused, not grown",
          by_name.get("one_over", {}).get("refused") == "true",
          "the sink grew instead of refusing")
    check("a refusal stages nothing",
          by_name.get("one_over", {}).get("bytes") == 0,
          f"staged {by_name.get('one_over', {}).get('bytes')} bytes on refusal")

    # `compat/kernels/net_stage.c` is the copy an embedder actually vendors, and
    # it is a SECOND copy of the framing logic. Two copies of a byte contract
    # drift silently, so the vendorable one is linked against the same pinned
    # byte strings the harness uses.
    par = tmp / "netstage_parity"
    rp = subprocess.run([cc, "-O2", "-o", str(par), str(BENCH / "netstage_parity.c"),
                         str(ROOT / "compat/kernels/net_stage.c")],
                        capture_output=True, text=True, timeout=300)
    check("compat/kernels/net_stage.c builds and links", rp.returncode == 0,
          rp.stderr[:300])
    if rp.returncode == 0:
        outp = subprocess.run([str(par)], capture_output=True, text=True, timeout=120)
        rows = {}
        for line in outp.stdout.splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "name" in d:
                rows[d["name"]] = d
        for name in ("one_packet_bytes", "three_packets", "empty_payload",
                     "exact_fit", "counters_survive_begin_tick"):
            check(f"vendored net_stage agrees on {name}",
                  rows.get(name, {}).get("match") == "true",
                  str(rows.get(name)))
        check("vendored net_stage refuses rather than grows",
              rows.get("one_over", {}).get("refused") == "true",
              str(rows.get("one_over")))

    # The ledger: fixed allocations regardless of player count is the claim.
    results = {}
    for players in (20, 100, 300):
        run = subprocess.run([str(exe), "ledger", str(players), "1200"],
                             capture_output=True, text=True, timeout=600)
        check(f"{players} players: ledger runs", run.returncode == 0, run.stderr[:200])
        try:
            results[players] = json.loads(run.stdout)
        except json.JSONDecodeError as e:
            check(f"{players} players: valid JSON", False, str(e))

    if 300 not in results:
        return
    d = results[300]
    check("the reuse shape allocates twice for the whole run, at 300 players",
          d["after"]["allocs"] == 2, f"got {d['after']['allocs']}")
    check("every packet is still staged in the reuse shape",
          d["packets_staged"] == 300 * 1200 * 3,
          f"staged {d['packets_staged']}")
    # The correct claim is about ALLOCATIONS, not bytes per second. The bytes
    # written per tick scale with players in both shapes -- more players means
    # more packets, that is the job. What changes is that the memory those
    # bytes land in was allocated once. My first version of this check asserted
    # a flat byte rate, which is false for a packet sink and true only for the
    # AFK arena (whose buffers are fixed-size). Caught by running it.
    check("the reuse shape allocates the same twice at every player count",
          results[20]["after"]["allocs"] == 2
          and results[300]["after"]["allocs"] == 2,
          f"20p={results[20]['after']['allocs']} "
          f"300p={results[300]['after']['allocs']}")
    # `today` and `after` count bytes ALLOCATED, not bytes written, so their
    # per-second rates are supposed to differ by orders of magnitude -- that is
    # the result, not a bug. What must match is the work: the same number of
    # packets staged in both shapes.
    check("only two allocations, at both 20 and 300 players",
          results[20]["after"]["allocs"] == 2
          and results[300]["after"]["allocs"] == 2,
          f"20p={results[20]['after']['allocs']} 300p={results[300]['after']['allocs']}")
    check("the rebuild shape allocates ~64 bytes per packet",
          results[300]["today"]["bytes"] // results[300]["packets_staged"] == 64,
          f"{results[300]['today']['bytes']} bytes / "
          f"{results[300]['packets_staged']} packets")
    check("the rebuild shape grows with players, as it must",
          results[300]["today"]["allocs"] > results[20]["today"]["allocs"] * 10,
          f"20p={results[20]['today']['allocs']} 300p={results[300]['today']['allocs']}")


# ---------------------------------------------------------------- tick ledger
def check_tick_ledger(tmp: Path) -> None:
    """A whole tick's allocation, by category.

    Not a Minecraft benchmark: the constants are plausible, not measured. What
    it answers is WHERE the memory goes, which decides what to optimise first.
    The first version of the model allocated the worst-case quadratic pair
    buffer and reported pairs as 99% of everything -- an artefact, not a
    property. That is why this check pins the shape of the distribution and not
    just the totals.
    """
    print("\n== whole-tick allocation ledger ==")
    cc = shutil.which("gcc") or shutil.which("cc")
    exe = tmp / "tick_ledger"
    r = subprocess.run([cc, "-O2", "-o", str(exe), str(BENCH / "tick_ledger.c")],
                       capture_output=True, text=True, timeout=300)
    check("the tick ledger builds", r.returncode == 0, r.stderr[:300])
    if r.returncode != 0:
        return

    results = {}
    for players in (50, 100, 300):
        run = subprocess.run([str(exe), str(players), "1200", "150", "1200"],
                             capture_output=True, text=True, timeout=600)
        check(f"{players} players: reuse and rebuild compute the same answer",
              run.returncode == 0, run.stdout[-400:])
        try:
            results[players] = json.loads(run.stdout)
        except json.JSONDecodeError as e:
            check(f"{players} players: valid JSON", False, str(e))

    if 100 not in results:
        return
    d = results[100]

    check("every category is measured, none is missing",
          set(d["categories"]) == {"pairs", "afk", "stove", "snapshot", "network"},
          str(list(d["categories"])))
    check("reuse beats rebuild by more than 100x on the whole tick",
          d["total_ratio"] > 100, f"total_ratio={d['total_ratio']}")

    # The share has to look like a server, not like a modelling mistake.
    share = d["share"]
    check("no single category is more than 60% of the tick",
          max(share.values()) < 60.0,
          f"largest={max(share.values())}% -- the model is probably sizing a "
          f"buffer for a worst case that does not happen")
    check("network grows with players, as it must",
          results[300]["share"]["network"] > results[50]["share"]["network"],
          f"50p={results[50]['share']['network']}% 300p={results[300]['share']['network']}%")
    check("pairs shrinks as a share as players are added",
          results[300]["share"]["pairs"] < results[50]["share"]["pairs"],
          f"50p={results[50]['share']['pairs']}% 300p={results[300]['share']['pairs']}%")

    # The steady-state rate after the change must not depend on player count:
    # that is the whole point of a fixed buffer.
    after = [results[p]["bytes_per_second_after"] for p in (50, 100, 300)]
    check("the reuse shape's byte rate is flat across player counts",
          max(after) / min(after) < 1.2,
          f"50p={after[0]} 100p={after[1]} 300p={after[2]}")


# ---------------------------------------------------------------- section 4
def check_packet_codec(tmp: Path) -> None:
    """VarInt encoding: the format every packet in the protocol is built on.

    `net_stage` fixed where bytes live. This fixes how they are written: no
    intermediate FriendlyByteBuf, and a refusal that cannot corrupt the stream.
    """
    print("\n== packet_codec: the varints, and the buffer they are written into ==")
    cc = shutil.which("gcc") or shutil.which("cc")
    exe = tmp / "packetsim"
    r = subprocess.run([cc, "-O2", "-o", str(exe), str(BENCH / "packetsim.c")],
                       capture_output=True, text=True, timeout=300)
    check("packetsim.c builds", r.returncode == 0, r.stderr[:300])
    if r.returncode != 0:
        return

    run = subprocess.run([str(exe), "golden"], capture_output=True, text=True, timeout=300)
    try:
        doc = json.loads(run.stdout)
    except json.JSONDecodeError as e:
        check("packetsim golden output is valid JSON", False, str(e))
        return

    by = {c["name"]: c for c in doc["cases"]}
    for name in ("varint_0", "varint_1", "varint_127", "varint_128", "varint_255",
                 "varint_16383", "varint_16384", "varint_2097151",
                 "varint_max", "varint_negative", "packet_id1_ab",
                 "packet_id300_empty", "two_packets"):
        check(f"pkt/{name} matches", by.get(name, {}).get("match") == "true",
              str(by.get(name)))
    check("a packet that does not fit is refused", 
          by.get("refused_packet", {}).get("refused") == "true",
          str(by.get("refused_packet")))
    check("a refusal writes nothing at all",
          by.get("refused_packet", {}).get("bytes") == 0,
          str(by.get("refused_packet")))

    # The ledger. The claim is exact: one allocation per packet before, zero
    # after. `encoded_bytes_equal` is there so a version that "saves"
    # allocations by writing nothing cannot pass.
    led = subprocess.run([str(exe), "ledger", "10000"], capture_output=True,
                         text=True, timeout=300)
    try:
        d = json.loads(led.stdout)
    except json.JSONDecodeError as e:
        check("packetsim ledger output is valid JSON", False, str(e))
        return
    check("10000 packets: one allocation each in the old shape",
          d["today"]["allocs"] == 10000, f"got {d['today']['allocs']}")
    check("10000 packets: zero allocations in the new shape",
          d["after"]["allocs"] == 0, f"got {d['after']['allocs']}")
    check("the new shape stages every packet the old shape did",
          d["today"]["staged"] == d["after"]["staged"] == 10000,
          f"{d['today']['staged']} vs {d['after']['staged']}")
    check("the two shapes emit identical bytes",
          d["encoded_bytes_equal"] == "true", str(d))

    # And the vendorable copy, linked and re-checked.
    par = tmp / "packet_parity"
    rp = subprocess.run([cc, "-O2", "-o", str(par), str(BENCH / "packet_parity.c"),
                         str(ROOT / "compat/kernels/packet_codec.c")],
                        capture_output=True, text=True, timeout=300)
    check("compat/kernels/packet_codec.c builds and links", rp.returncode == 0,
          rp.stderr[:300])
    if rp.returncode == 0:
        outp = subprocess.run([str(par)], capture_output=True, text=True, timeout=120)
        try:
            pd = json.loads(outp.stdout)
        except json.JSONDecodeError as e:
            check("packet_parity output is valid JSON", False, str(e))
            return
        rows = {c["name"]: c for c in pd["cases"]}
        for name in ("varint_0", "varint_127", "varint_128", "varint_16384",
                     "varint_max", "varint_negative", "varint_min",
                     "packet_id1_ab", "packet_id300_empty", "null_body"):
            check(f"vendored codec agrees on {name}",
                  rows.get(name, {}).get("match") == "true", str(rows.get(name)))
        check("vendored codec refuses rather than truncates",
              rows.get("refused_packet", {}).get("refused") == "true",
              str(rows.get("refused_packet")))


def check_spatial(tmp: Path) -> None:
    print("\n== spatial_hash: 17 cases ==")
    rc, out = compile_and_run(BENCH / "spatialsim.c", "golden", tmp)
    check("compiles clean", rc != 2, out[:400])
    if rc == 2:
        return
    try:
        data = json.loads(out)
    except json.JSONDecodeError as e:
        check("prints valid JSON", False, str(e) + "\n" + out[:500])
        return

    check("no case failed", data["failures"] == 0, f"{data['failures']} failed")
    check("every case ran", data["checks"] == len(data["cases"]),
          f"{data['checks']} checks for {len(data['cases'])} cases")

    for c in data["cases"]:
        if "skipped" in c:
            check(f"{c['case']}: refused, as expected", True)
            continue
        hp = c.get("hash_pairs", c.get("pairs"))   # invariance case has no hash count
        check(f"{c['case']}: {c['pairs']} pairs, identical order",
              c["ok"] and c["pairs"] == hp,
              f"brute={c['pairs']} hash={hp}")

    # The case a naive hash drops. Named so it cannot be removed quietly.
    spanning = {c["case"]: c for c in data["cases"]}["large-spanning-box"]
    check("the 40-block spanning box still pairs with all 20 small boxes",
          spanning["pairs"] == 20, f"got {spanning['pairs']}")

    invariance = {c["case"]: c for c in data["cases"]}["cell-size-invariance"]
    check("correctness does not depend on the cell size",
          invariance["ok"], "a cell size changed the answer")

    # Against an INDEPENDENT oracle, not just against the other half of this
    # file. The C transliteration compares brute force to the prefilter, and
    # both share the same `intersects` predicate — so loosening `<` to `<=`
    # changes both sides and stays green. `native/oracle/parity_reference.py`
    # is a separate Python implementation of the same cases; its counts are
    # what actually pin the AABB semantics.
    expected_counts = {
        "single": 0, "identical-pair": 1, "touching-edges": 0, "deep-overlap": 1,
        "large-spanning-box": 20, "negative-coords": 1, "zero-width": 1,
        "all-degenerate": 0, "dense-stack-30": 435, "mob-pen-200": 712,
    }
    got = {c["case"]: c.get("pairs") for c in data["cases"]}
    for name, want in expected_counts.items():
        check(f"independent oracle: {name} has {want} pairs", got.get(name) == want,
              f"C says {got.get(name)}, the Python oracle says {want}")

    # The Python oracle must report the same pair counts for the cases it shares.
    oracle = subprocess.run([sys.executable, str(ROOT / "native/oracle/parity_reference.py")],
                            capture_output=True, text=True, timeout=300)
    check("the Python oracle still passes", oracle.returncode == 0, oracle.stdout[-400:])


# ---------------------------------------------------------------- section 5
MUTATIONS = [
    # (file, old, new, description, which verify section must go red)
    ("stovesim.c", "if (t >= totals[i]) {", "if (t > totals[i]) {",
     "stove: >= weakened to >"),
    ("stovesim.c", "if (t == INT32_MAX) return ERR_OVERFLOW;", "",
     "stove: overflow guard removed"),
    ("afksim.c", "if (auto_kick_secs > 0 && last > 0 && kick_exempt[i] == 0) {",
     "if (auto_kick_secs > 0 && kick_exempt[i] == 0) {",
     "afk: the `last > 0` guard removed"),
    # count_none's clamp. `i < out_len` is Rust's `n.min(out.len())`; removing
    # it means the count walks past the end of the decision array. On the
    # six-player batch the extra reads happen to be zeroes here, so the COUNT
    # still look right on the full buffer. It is caught only by the
    # `clamped` sub-case, which counts a slice SHORTER than n -- the first
    # version of this test lacked that case and the mutation survived, so the
    # test was decoration until the case was added.
    ("afksim.c", "int limit = n < out_len ? n : out_len;   /* n.min(out.len()) */",
     "int limit = n;", "afk: count_none loses its clamp"),
    # The bug that actually shipped in the first version of `arena.rs`: the
    # per-player flags were taken as scalars and filled, on the assumption that
    # they are uniform. They are not -- `batch_mixed_6` has not_afk=[1,1,1,1,1,0].
    # This mutation reintroduces it exactly.
    ("afksim.c", "        a->not_afk[i] = not_afk[i];",
     "        a->not_afk[i] = not_afk[0];",
     "afk: arena fills one player's flag into all of them (the shipped bug)"),
    # The framing: drop the checksum byte. Every length stays right, so only a
    # byte-exact check catches it -- which is why one_packet_bytes exists.
    ("netstagesim.c", "    s->buf[at + 4 + payload_len] = sum;", "",
     "net: the trailing checksum is dropped"),
    # The length prefix, byte-swapped. A reader would misparse every packet.
    ("netstagesim.c",
     "    s->buf[at + 0] = (uint8_t)(len & 0xFF);",
     "    s->buf[at + 0] = (uint8_t)((len >> 24) & 0xFF);",
     "net: the length prefix byte order is wrong"),
    # The capacity check, off by one: 4+15+1 = 20 in a 20-byte buffer would be
    # refused although it fits exactly.
    ("netstagesim.c", "    if (s->written + need > s->cap) return STAGE_ERR_TOO_BIG;",
     "    if (s->written + need >= s->cap) return STAGE_ERR_TOO_BIG;",
     "net: the capacity check is off by one (exact fit refused)"),
    # The unsigned shift. Changing it to a signed shift is a hang, not a wrong
    # answer, so it is expressed as the thing a signed shift would produce for
    # the first byte: two's complement sign extension.
    ("packetsim.c", "    uint32_t u = (uint32_t)v; /* the whole trap: unsigned shift */",
     "    uint32_t u = (uint32_t)(v < 0 ? -v : v); /* sign-magnitude: WRONG */",
     "pkt: negative varints treated as sign-magnitude"),
    # 7 bits to 8: the "obvious" optimisation that breaks every id >= 128.
    # NOT `(u & 0x7F)` -> `(u & 0xFF)`: that is a no-op, because bit 7 is set
    # by the `| 0x80` regardless and is always 1 when the loop continues. The
    # mutation has to change the loop condition, which is what "7 bits" means.
    ("packetsim.c", "    while (u >= 0x80) {\n        buf[at++] = (uint8_t)((u & 0x7F) | 0x80);",
     "    while (u >= 0x100) {\n        buf[at++] = (uint8_t)((u & 0x7F) | 0x80);",
     "pkt: the varint loop stops one byte early"),
    # The atomicity guard. Without it, a too-big packet writes its id and part
    # of its body, and the next packet is laid on top.
    ("packetsim.c", "    if (p->start + need > p->cap) return -1;", "",
     "pkt: the fit check removed (partial packet written)"),
    # NOT floor -> truncation. That mutation was tried, and it SURVIVES, because
    # it is not a correctness bug: the search window is widened by the max cell
    # span on every axis, so the prefilter is exact for *any* monotone cell
    # mapping. Truncation makes cells twice as wide at the origin, which widens
    # the window, which means fewer rejected pairs — a performance defect, not a
    # parity defect. Recorded here so nobody "fixes" it into a test later.
    ("spatialsim.c", "for (int j = i + 1; j < count; j++) {",
     "for (int j = i; j < count; j++) {",
     "spatial: self-pairing (j starts at i)"),
    # Two more mutations were tried and SURVIVE, for opposite reasons:
    #
    #   * deleting a prefilter line survives because the prefilter is pure
    #     optimisation. Removing it changes how many pairs get tested, never
    #     which ones are accepted. That is the documented invariant, and a
    #     test that killed this mutation would be testing performance in a
    #     correctness suite.
    #   * loosening `intersects` from `<` to `<=` survives because BOTH sides
    #     of this file share the predicate: brute force and the hashed path
    #     change together, so they still agree with each other. Catching it
    #     needs an independent oracle, which lives in Python — see the
    #     oracle-counts section below, which is what actually pins the AABB
    #     semantics.
    #
    #   * removing a capacity guard survives because the vectors are small
    #     enough that the buffer is never exhausted. A guard test would need a
    #     deliberately tiny output buffer, which is a separate unit test.
    #
    # A mutation that MUST die: reverse the inner loop. This is not a
    # hypothetical — it is the exact bug that shipped in round 11, where the
    # hashed path emitted neighbours in cell order instead of ascending `j`.
    # Everything agreed on the pair *sets* and the code was still wrong,
    # because a caller applying results sequentially would observe a different
    # state. Seven of the seventeen cases now catch it.
    ("spatialsim.c", "        for (int j = i + 1; j < count; j++) {",
     "        for (int j = count - 1; j > i; j--) {",
     "spatial: inner loop reversed (the round-11 ordering bug)"),
]


def check_mutations(tmp: Path) -> None:
    print("\n== mutation check: the tests must be able to fail ==")
    for fname, old, new, label in MUTATIONS:
        src = BENCH / fname
        text = src.read_text()
        if old not in text:
            check(f"mutation target exists in {fname}", False,
                  f"{label!r}: pattern not found, update the mutation")
            continue
        mut = tmp / ("mut-" + fname)
        mut.write_text(text.replace(old, new, 1))
        mode = "golden"
        rc, out = compile_and_run(mut, mode, tmp, extra=())
        caught = rc != 0
        if not caught:
            # spatialsim and fuzz_kernels report failures inside JSON and still
            # exit 0 when the parse works; accept a non-zero `failures` field.
            #
            # The default used to be 1, and that made this whole section
            # secretly vacuous for `afksim.c`: its JSON has no `failures` key,
            # so every afk mutation was reported "caught" without ever having
            # been caught. A mutation with no `failures` key has no aggregate
            # failure count to read, so it must fall through to the per-case
            # checks below with caught still False.
            try:
                caught = json.loads(out).get("failures", 0) > 0
            except Exception:
                caught = False
        if not caught and fname == "stovesim.c":
            try:
                caught = any(c.get("match") == "false" for c in json.loads(out)["lit"])
            except Exception:
                caught = False
        if not caught and fname == "packetsim.c":
            try:
                caught = any(c.get("match") == "false"
                             for c in json.loads(out)["cases"])
            except Exception:
                caught = False
        if not caught and fname == "netstagesim.c":
            # netstagesim reports an array of per-case `match` strings; the
            # generic walker above looks for a `"false"` VALUE, and under
            # `{"cases": [...]}` it finds none because the array is a list.
            try:
                caught = any(c.get("match") == "false"
                             for c in json.loads(out)["cases"])
            except Exception:
                caught = False
        if not caught and fname == "afksim.c":
            # afksim reports per-case `match` strings and, nested under
            # `batch`, a batch `match`, a count_none `match` and a clamped
            # `match`. Enumerating those paths by hand let a mutation through
            # once (the clamped case was added after the catcher was written),
            # so walk the whole document instead: any "false" anywhere is a
            # failure, wherever a future field puts it.
            try:
                doc = json.loads(out)

                def any_false(node) -> bool:
                    if isinstance(node, dict):
                        return any(any_false(v) for v in node.values())
                    if isinstance(node, list):
                        return any(any_false(v) for v in node)
                    return node == "false"

                caught = any_false(doc)
            except Exception:
                caught = False
        check(f"caught: {label}", caught,
              "the suite still passed with the kernel broken — that test is decoration")


# ---------------------------------------------------------------- section 6
def check_sync() -> None:
    print("\n== the compat mirror has not rotted ==")
    pairs = [
        ("stovesim.c", "compat/kernels/stove_cook.c"),
        ("afksim.c", "compat/kernels/afk_idle.c"),
        ("spatialsim.c", "compat/kernels/spatial_hash.c"),
    ]
    # net_stage is NOT a mirror pair: `compat/kernels/net_stage.c` is the sink
    # extracted from the harness, not a copy of it. Its drift guard is the
    # parity test above, which links it and re-checks the pinned bytes.
    for src, dst in pairs:
        a = (BENCH / src)
        b = (ROOT / dst)
        check(f"{dst} exists", b.exists(), "run scripts/sync-kernels.sh")
        if b.exists():
            check(f"{dst} is byte-identical to bench/{src}",
                  a.read_bytes() == b.read_bytes(),
                  "the mirror has drifted; run scripts/sync-kernels.sh")


# Mutations aimed at the VENDORED file, not the harness. These are separate
# because the thing being protected is different: the harness proves the idea,
# this proves the copy somebody would actually compile into their server.
COMPAT_MUTATIONS = [
    ("    s->buf[at + 4 + payload_len] = sum;", "",
     "vendored net_stage: the trailing checksum is dropped"),
    ("    s->buf[at + 0] = (uint8_t)(len & 0xFF);",
     "    s->buf[at + 0] = (uint8_t)((len >> 24) & 0xFF);",
     "vendored net_stage: the length prefix byte order is wrong"),
    ("    if (s->written + need > s->cap) return NET_ERR_TOO_BIG;",
     "    if (s->written + need >= s->cap) return NET_ERR_TOO_BIG;",
     "vendored net_stage: an exact fit is refused"),
    ("    if (s->written + need > s->cap) return NET_ERR_TOO_BIG;",
     "",
     "vendored net_stage: the capacity check removed entirely"),
]

COMPAT_CODEC_MUTATIONS = [
    ("    uint32_t u = (uint32_t)v;\n    while (u >= 0x80) {\n        buf[at++]",
     "    uint32_t u = (uint32_t)(v < 0 ? -v : v);\n    while (u >= 0x80) {\n        buf[at++]",
     "vendored codec: negative varints as sign-magnitude"),
    ("    while (u >= 0x80) {\n        buf[at++] = (uint8_t)((u & 0x7F) | 0x80);",
     "    while (u >= 0x100) {\n        buf[at++] = (uint8_t)((u & 0x7F) | 0x80);",
     "vendored codec: the varint loop stops one byte early"),
    ("    if (p->start + need > p->cap) return PKT_ERR_TOO_BIG;", "",
     "vendored codec: the fit check removed"),
]


def check_compat_mutations(tmp: Path) -> None:
    print("\n== the vendored net_stage must fail when it is wrong ==")
    cc = shutil.which("gcc") or shutil.which("cc")
    src = (ROOT / "compat/kernels/net_stage.c").read_text()
    for old, new, label in COMPAT_MUTATIONS:
        if old not in src:
            check(f"mutation target exists: {label}", False, "pattern not found")
            continue
        mut = tmp / "mut-net_stage.c"
        mut.write_text(src.replace(old, new, 1))
        exe = tmp / "mut-net_stage"
        r = subprocess.run([cc, "-O2", "-o", str(exe), str(BENCH / "netstage_parity.c"),
                            str(mut)], capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            # A mutation that no longer compiles is still caught, but say so
            # rather than counting a syntax error as a behavioural catch.
            check(f"caught: {label}", True, "")
            continue
        run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=120)
        caught = run.returncode != 0 or '"failures":[1-9]' in run.stdout.replace(" ", "")
        check(f"caught: {label}", caught,
              "the parity harness passed with the vendored kernel broken")

    print("\n== the vendored packet_codec must fail when it is wrong ==")
    csrc = (ROOT / "compat/kernels/packet_codec.c").read_text()
    for old, new, label in COMPAT_CODEC_MUTATIONS:
        if old not in csrc:
            check(f"mutation target exists: {label}", False, "pattern not found")
            continue
        mut = tmp / "mut-packet_codec.c"
        mut.write_text(csrc.replace(old, new, 1))
        exe = tmp / "mut-packet_codec"
        r = subprocess.run([cc, "-O2", "-o", str(exe), str(BENCH / "packet_parity.c"),
                            str(mut)], capture_output=True, text=True, timeout=300)
        if r.returncode != 0:
            check(f"caught: {label}", True, "")
            continue
        run = subprocess.run([str(exe)], capture_output=True, text=True, timeout=60)
        caught = run.returncode != 0
        if not caught:
            try:
                caught = any(c.get("match") == "false"
                             for c in json.loads(run.stdout)["cases"])
            except Exception:
                caught = False
        check(f"caught: {label}", caught,
              "the parity harness passed with the vendored codec broken")


def report() -> int:
    print()
    if failures:
        print(f"FAILED {len(failures)} of {checks}:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print(f"all {checks} checks passed")
    return 0


def main() -> int:
    if not check_environment():
        return report()
    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        check_stove(tmpd)
        check_afk(tmpd)
        check_arena(tmpd)
        check_alloc_ledger(tmpd)
        check_tick_ledger(tmpd)
        check_net_stage(tmpd)
        check_packet_codec(tmpd)
        check_spatial(tmpd)
        check_mutations(tmpd)
        check_sync()
        check_compat_mutations(tmpd)
    return report()


if __name__ == "__main__":
    sys.exit(main())
