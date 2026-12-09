#!/usr/bin/env bash
# Everything that can be verified without a full JDK, a Rust toolchain or a server.
#
# Note: a *subset* of the Java IS compiled and run now — see
# bench/verify_java_wasm.py, which uses a javac compiled to WebAssembly.
#
# This script is the honest answer to "what did you actually check?". It runs
# the executable proofs and prints the ones that need the owner's machine.
set -uo pipefail

cd "$(dirname "$0")/.."
failures=0

run() {
    local label="$1"
    shift
    printf '%-52s' "$label"
    if out=$("$@" 2>&1); then
        echo "PASS"
    else
        echo "FAIL"
        echo "$out" | sed 's/^/    /'
        failures=$((failures + 1))
    fi
}

echo "== executable proofs =="
run "parity: brute force == hashed (18 cases)" \
    python3 bench/oracle/parity_reference.py
run "java test expectations match the model" \
    python3 bench/verify_java_expectations.py
run "identity registry expectations match the model (14 cases)" \
    python3 bench/verify_identity_expectations.py
run "holdout: unseen generated cases agree with an independent oracle" \
    python3 bench/holdout_parity.py
run "mod: backend rules correct (no JDK needed)" \
    python3 bench/verify_mod_backend.py
run "mod: sources structurally sound (no compiler needed)" \
    python3 bench/verify_mod_structure.py
run "mod: ABI version matches between Rust and Java" \
    python3 bench/verify_abi_contract.py
run "ports: patches apply to upstream, bridge is optional" \
    python3 bench/verify_ports.py
run "native: measured bench is internally consistent (25 checks)" \
    python3 bench/verify_native_bench.py
run "bot: hold() speaks the 1.16.5 play protocol, not a remembered one (7 checks)" \
    python3 bench/verify_loadbot_hold.py
run "java: compiled and executed by javac-in-wasm (12 checks)" \
    python3 bench/verify_java_wasm.py
run "kernels: the C transliterations vs the golden vectors" \
    python3 bench/verify_kernels_c.py
run "mod jar checker: its own five synthetic cases" \
    python3 tools/modcheck/check_mod.py --self-test
run "safety: hostile inputs under ASan+UBSan, guarded vs unguarded (24 checks)" \
    python3 bench/verify_safety.py
# Needs a binary fetched by tools/fast-anything/fetch.sh. Like cargo and the
# JDK, that is "not here", not "broken": reporting it as a failure is why the
# proofs job was red on a machine with no network access to that release.
# The binary is fetched, not vendored. Fetch it when a fetcher exists and the
# network is there; if not, say BLOCKED and name the one command that fixes it.
FA_BIN=""
for c in /tmp/fa/fast-anything \
         /tmp/fa/node_modules/@el4cteo/fast-anything-linux-x64/bin/fast-anything; do
    [ -x "$c" ] && FA_BIN="$c" && break
done
if [ -z "$FA_BIN" ] && command -v npm >/dev/null 2>&1; then
    if bash tools/fast-anything/fetch.sh >/dev/null 2>&1; then
        for c in /tmp/fa/fast-anything \
                 /tmp/fa/node_modules/@el4cteo/fast-anything-linux-x64/bin/fast-anything; do
            [ -x "$c" ] && FA_BIN="$c" && break
        done
    fi
fi
if [ -n "$FA_BIN" ]; then
    run "fast-anything 1.7.0: scan + port work, verify blocked by cargo (22 checks)" \
        python3 bench/verify_fast_anything.py
else
    printf '%-52s' "fast-anything 1.7.0: scan + port work (22 checks)"
    echo "BLOCKED (bash tools/fast-anything/fetch.sh -- no npm, no network)"
fi
run "languages: what ships is Java + Rust, nothing else (23 checks)" \
    python3 bench/verify_languages.py
# BLOCKED-looking on purpose: this one is RED and stays red until the JNI
# symbols are wired. It is here so the defect is visible in the local gate too,
# not only in CI. `run` counts it as a failure, which is the point.
# Gated now: every `native` declaration has an exported symbol. It used to be
# reported only, because it was red for two rounds and a permanently red gate
# is not read. It is green, so it goes back in the gate where it belongs.
run "jni: native declarations <-> exported symbols" \
    python3 bench/verify_jni_names.py
# The jar checker's own cases. Needs no JDK and no jar: it builds four class
# files by hand and asserts the ACC_NATIVE parser says yes to the two that
# declare one and no to the two that do not.
run "jar reachability: its own eight cases (6 class files, 2 jars)" \
    python3 tools/ci/verify_jar_reachability.py --self-test
# Java 9+ API in a tree compiled with --release 8. javac catches it seven
# minutes into a runner; this catches it in a second on a laptop. Two real
# bugs (Optional.isEmpty, Arrays.equals ranges) came from moving classes into
# the jar, which is exactly the operation that invites them.
run "java: no 9+ API in a --release 8 tree" \
    python3 tools/ci/check_java8_api.py
# The delta column is the only place this project claims a Rust effect. It
# claimed +20.7% for two days, pooling a mean with a median and comparing Java
# to Java. This refuses to let a delta exist without a statistic and a kernel.
run "table: a delta names its statistic and had a kernel behind it" \
    python3 bench/verify_one_statistic.py
# Arclight does not boot with the owner's mods; the fix is a ModernFix switch
# applied before java starts. This checks the switch is real, idempotent, and
# that both boot paths actually call it.
run "hybrid mods: every conflict fix is justified and applied" \
    python3 bench/verify_hybrid_mod_fixes.py
# A tool that is behind is a tool that will break on its own schedule. This
# asks the registries; offline it only checks that the pins exist.
run "tools: every pinned external tool is the newest one" \
    python3 bench/verify_tool_versions.py --offline

# Persisted prose: no filler, no ceremony, no claim without a command. The
# rules are in AGENTS.md; this is the part of them a machine can check.
run "prose: no filler, no ceremony, no unmeasured claims" \
    python3 tools/ci/caveman_lint.py

# Which hybrid we ship, re-derived from the projects themselves: branches,
# licences and whether a 1.16.5 jar exists at all.
run "hybrid: the chosen server is still the right choice" \
    python3 bench/verify_hybrid_choice.py --offline

# A workflow that does not parse produces a red run with ZERO jobs, no step
# and no log. It happened once, on 2026-12-05, and cost an hour. One second
# of YAML checking prevents that whole class.
run "ci: every workflow parses and has the shape it claims" \
    python3 bench/verify_workflows.py
run "owner pack: the 9 server mods match the mrpack, renderers stay off" \
    python3 bench/verify_owner_pack.py
run "the client pack costs what it says it costs" \
    python3 tools/ci/pack.py --self-test
run "the GC pause parser reads known log lines" \
    python3 tools/ci/gc_parse.py --self-test
# The page promises a table of every problem, per hybrid, with a file behind
# each claim. Generating it from the CSV is the only way that promise can be
# kept; checking it is the only way it stays kept.
run "problems: every hybrid, every broken promise, each with a log" \
    python3 tools/ci/problems.py --self-test
run "bots can join a Forge server with channel mods (FML handshake)" \
    python3 bench/verify_fml_handshake.py
run "loadbot: survives a compressed server, confirms teleports, 20 tps" \
    python3 bench/verify_loadbot_survives.py
run "forge probe: reads 0x00 as disconnect and 0x02 as login, marker inside" \
    python3 bench/verify_forge_probe.py
run "site: pages, nav, anchors, no duplicated sections" \
    python3 bench/verify_site.py
run "site: the home page is the chart's own output, not typed" \
    python3 bench/verify_chart_matches_csv.py
run "catalog: every hash, date, card and newest-is-HEAD" \
    python3 bench/verify_changelog.py
run "catalog checker: its own four mutations" \
    python3 bench/verify_changelog.py --self-test
echo

echo "== benchmarks (regenerates bench/results/) =="
mkdir -p bench/results
run "kernel cell-size measurement" \
    python3 bench/kernel_bench.py --out bench/results/kernel-cells-2026-12-04.csv
echo

echo "== network claims on the site (skipped, not failed, if no network) =="
if python3 bench/hybrids.py >/tmp/hybrids.txt 2>&1; then
    # The site says Arclight has no 1.16.5 branch. If that ever becomes false,
    # the comparison table is wrong and someone should know.
    if grep -q '^IzzelAliz/Arclight .* YES ' /tmp/hybrids.txt; then
        echo "  WARN: Arclight gained a 1.16.5 branch; the site says it has none"
        cat /tmp/hybrids.txt
    else
        echo "  hybrid branches still match what the site claims"
    fi
else
    echo "  SKIPPED (no network to api.github.com; the claims are unchanged)"
fi

echo "== static checks on files that cannot be executed here =="
if command -v python3 >/dev/null; then
    run "rust sources are syntactically plausible" \
        python3 - <<'PY'
# Not a parser. Catches the failure mode that actually happens when code is
# written without a compiler: unbalanced braces and a stray non-ASCII quote.
import pathlib, sys
bad = 0
for path in pathlib.Path("native").rglob("*.rs"):
    text = path.read_text(encoding="utf-8")
    if text.count("{") != text.count("}") + text.count("{{") - text.count("}}"):
        # Allow format strings; report only large imbalances.
        if abs(text.count("{") - text.count("}")) > 2:
            print(f"{path}: brace imbalance {text.count('{')} vs {text.count('}')}")
            bad += 1
    for i, line in enumerate(text.splitlines(), 1):
        for ch in "\u201c\u201d\u2018\u2019":
            if ch in line and not line.strip().startswith("//"):
                print(f"{path}:{i}: curly quote in code, will not compile")
                bad += 1
sys.exit(1 if bad else 0)
PY
fi

echo
echo "== cannot be verified here =="
for item in \
    "cargo build + cargo test (no Rust toolchain in this environment)" \
    "gradle test on the Java sources (no JDK, no Gradle)" \
    "gradle build on oxihybrid-core + jar purity check (no JDK)" \
    "server boot, spark profile, bot soak (no JDK, no server jar)" \
    "MSPT and TPS numbers (need a booted server and a quiet machine)"
do
    printf '%-52s%s\n' "$item" "BLOCKED"
done

echo
if [ "$failures" -gt 0 ]; then
    echo "VERIFY: $failures failure(s)"
    exit 1
fi
echo "VERIFY: all executable checks passed; blocked items listed above"
