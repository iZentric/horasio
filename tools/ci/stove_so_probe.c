/* Call the real Rust stove kernel through the real shared object.
 *
 * WHY C AND NOT JAVA
 * ------------------
 * The Java side declares `native` methods, and the JVM binds a native method
 * to the exact symbol `Java_<class>_<method>` -- ours are called `ohi_*`, so
 * they do not bind (see bench/verify_jni_names.py). That gap is real and is
 * named in CI. What it must not do is hide whether the *kernel itself* is
 * correct: the Rust code, compiled by cargo, exports `ohi_stove_cook_step`
 * and `ohi_stove_cool_step`, and those can be called by anything that can
 * dlopen. This program does exactly that, with the same pointer contract the
 * Java side intends to use, and checks the answers against the same golden
 * vectors the Rust tests use.
 *
 * So the deliverable of this file is a clean split:
 *
 *   "the .so, when called with the documented contract, reproduces Java"  -> proven here
 *   "the JVM can reach those symbols from a `native` declaration"        -> NOT proven, RED
 *
 * WHY dlopen AND NOT LINKING
 * --------------------------
 * Linking would prove the symbol exists at link time. dlopen is what the JVM
 * does, and it fails the same way the JVM would (missing symbol, wrong arch,
 * unloadable dependencies). The probe reports which of those it hit.
 *
 * Build+run: python3 tools/ci/run_stove_harness.py --expect native
 */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef int32_t (*cook_fn)(int32_t *, const int32_t *, const uint8_t *, uint8_t *, int32_t);
typedef int32_t (*cool_fn)(int32_t *, const int32_t *, int32_t);
typedef int32_t (*abi_fn)(void);

static int failures = 0;
static int checks = 0;

static void check(const char *what, int ok, const char *detail) {
    checks++;
    if (!ok) {
        failures++;
        printf("  [FAIL] %s%s%s\n", what, detail ? ": " : "", detail ? detail : "");
    } else {
        printf("  [ok  ] %s\n", what);
    }
}

/* A single lit stove, six slots, mirroring the tile entity's arrays. */
static void lit_case(const char *name, const int32_t *before, const int32_t *totals,
                     const uint8_t *occupied, const int32_t *want_times,
                     const uint8_t *want_ready, int32_t want_rc, cook_fn cook) {
    int32_t times[6];
    int32_t t[6];
    uint8_t occ[6], ready[6];
    memcpy(times, before, sizeof(times));
    memcpy(t, totals, sizeof(t));
    memcpy(occ, occupied, 6);
    memset(ready, 0xFF, sizeof(ready));

    int32_t rc = cook(times, t, occ, ready, 6);
    char buf[160];
    if (rc != want_rc) {
        snprintf(buf, sizeof(buf), "rc=%d want=%d", rc, want_rc);
        check(name, 0, buf);
        return;
    }
    /* The contract says: on a non-zero return the arrays are unspecified,
     * because the kernel stops mid-sweep. Asserting their contents would be
     * asserting an implementation detail, and would make the probe fail on
     * a correct kernel. Only the code is checked for a refusal. */
    if (want_rc != 0) {
        check(name, 1, NULL);
        return;
    }
    if (memcmp(times, want_times, sizeof(times)) != 0) {
        snprintf(buf, sizeof(buf), "times %d,%d,%d,%d,%d,%d", times[0], times[1], times[2],
                 times[3], times[4], times[5]);
        check(name, 0, buf);
        return;
    }
    if (memcmp(ready, want_ready, sizeof(ready)) != 0) {
        snprintf(buf, sizeof(buf), "ready %d,%d,%d,%d,%d,%d", ready[0], ready[1], ready[2],
                 ready[3], ready[4], ready[5]);
        check(name, 0, buf);
        return;
    }
    check(name, 1, NULL);
}

/* Run a cooling vector; 1 if rc==0 and every slot matches. */
static int cool_check(cool_fn cool, int32_t *times, const int32_t *totals, const int32_t *want) {
    int32_t rc = cool(times, totals, 6);
    return rc == 0 && memcmp(times, want, 6 * sizeof(int32_t)) == 0;
}

int main(int argc, char **argv) {
    if (argc < 2) {
        printf("usage: %s /path/to/liboxihybrid_stove_cook.so\n", argv[0]);
        return 2;
    }
    void *h = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!h) {
        printf("FAIL: dlopen: %s\n", dlerror());
        return 1;
    }
    printf("dlopen %s: ok\n", argv[1]);

    cook_fn cook = (cook_fn)dlsym(h, "ohi_stove_cook_step");
    cool_fn cool = (cool_fn)dlsym(h, "ohi_stove_cool_step");
    abi_fn abi = (abi_fn)dlsym(h, "ohi_stove_abi_version");

    check("symbol ohi_stove_cook_step", cook != NULL, dlerror());
    check("symbol ohi_stove_cool_step", cool != NULL, dlerror());
    check("symbol ohi_stove_abi_version", abi != NULL, dlerror());
    if (!cook || !cool || !abi) {
        printf("FAIL: %d/%d\n", failures, checks);
        return 1;
    }

    check("ABI version is 1", abi() == 1, "not 1");

    /* ---- the lit tick: same vectors as native/kernels/stove_cook/tests/golden.rs ---- */
    {
        int32_t before[6] = {0, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {0, 0, 0, 0, 0, 0};
        int32_t want[6]   = {0, 0, 0, 0, 0, 0};
        uint8_t wantr[6]  = {0, 0, 0, 0, 0, 0};
        lit_case("lit/empty", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {5, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {1, 0, 0, 0, 0, 0};
        int32_t want[6]   = {6, 0, 0, 0, 0, 0};
        uint8_t wantr[6]  = {0, 0, 0, 0, 0, 0};
        lit_case("lit/one_cooking", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {199, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {1, 0, 0, 0, 0, 0};
        int32_t want[6]   = {200, 0, 0, 0, 0, 0};
        uint8_t wantr[6]  = {1, 0, 0, 0, 0, 0};
        lit_case("lit/one_finishes", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {5000, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {1, 0, 0, 0, 0, 0};
        int32_t want[6]   = {5001, 0, 0, 0, 0, 0};
        uint8_t wantr[6]  = {1, 0, 0, 0, 0, 0};
        lit_case("lit/counter_past_total", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {0, 0, 0, 0, 0, 0};
        int32_t totals[6] = {0, 0, 0, 0, 0, 0};
        uint8_t occ[6]    = {1, 1, 1, 1, 1, 1};
        int32_t want[6]   = {1, 1, 1, 1, 1, 1};
        uint8_t wantr[6]  = {1, 1, 1, 1, 1, 1};
        lit_case("lit/total_zero", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {0, 0, 0, 0, 0, 0};
        int32_t totals[6] = {-1, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {1, 1, 1, 1, 1, 1};
        int32_t want[6]   = {1, 1, 1, 1, 1, 1};
        uint8_t wantr[6]  = {1, 0, 0, 0, 0, 0};
        lit_case("lit/negative_total", before, totals, occ, want, wantr, 0, cook);
    }
    {
        int32_t before[6] = {10, 199, 0, 400, 1, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {1, 1, 1, 1, 1, 1};
        int32_t want[6]   = {11, 200, 1, 401, 2, 1};
        uint8_t wantr[6]  = {0, 1, 0, 1, 0, 0};
        lit_case("lit/full_mixed", before, totals, occ, want, wantr, 0, cook);
    }
    /* The two deliberate divergences from Java, asserted as divergences. */
    {
        int32_t before[6] = {0, -7, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {1, 1, 1, 1, 1, 1};
        int32_t want[6]   = {0, -7, 0, 0, 0, 0};
        uint8_t wantr[6]  = {0, 0, 0, 0, 0, 0};
        lit_case("lit/negative_time is refused (-2), not wrapped", before, totals, occ, want, wantr, -2, cook);
    }
    {
        int32_t before[6] = {2147483647, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[6]    = {1, 1, 1, 1, 1, 1};
        int32_t want[6]   = {2147483647, 0, 0, 0, 0, 0};
        uint8_t wantr[6]  = {0, 0, 0, 0, 0, 0};
        lit_case("lit/overflow is refused (-3), not wrapped", before, totals, occ, want, wantr, -3, cook);
    }

    /* null / length refusals must be codes, not crashes */
    check("null pointer is refused (-5)", cook(NULL, NULL, NULL, NULL, 6) == -5, "not -5");
    {
        int32_t t[6] = {0};
        uint8_t b[6] = {0};
        check("n <= 0 is refused (-1)", cook(t, t, b, b, 0) == -1, "not -1");
    }

    /* ---- the cooling tick: same vectors as golden.rs ---- */
    {
        int32_t times[6] = {10, 0, 1, 2, 3, 5000};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        int32_t want[6] = {8, 0, 0, 0, 1, 200};
        check("cool/from_10", cool_check(cool, times, totals, want), NULL);
    }
    {
        int32_t times[6] = {1, 2, 0, 0, 3, 4};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        int32_t want[6] = {0, 0, 0, 0, 1, 2};
        check("cool/to_zero", cool_check(cool, times, totals, want), NULL);
    }
    {
        int32_t times[6] = {5000, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        int32_t want[6] = {200, 0, 0, 0, 0, 0};
        check("cool/above_total is clamped down", cool_check(cool, times, totals, want), NULL);
    }
    {
        int32_t times[6] = {0, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        int32_t want[6] = {0, 0, 0, 0, 0, 0};
        check("cool/zero_skipped", cool_check(cool, times, totals, want), NULL);
    }
    {
        int32_t times[6] = {-1, 0, 0, 0, 0, 0};
        int32_t totals[6] = {200, 200, 200, 200, 200, 200};
        check("cool/a negative counter is refused (-2)", cool(times, totals, 6) == -2, "not -2");
    }

    dlclose(h);
    printf("\n%s %d of %d\n", failures ? "FAILED" : "all", failures ? failures : checks, checks);
    return failures ? 1 : 0;
}
