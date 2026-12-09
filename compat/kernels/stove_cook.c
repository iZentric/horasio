/*
 * The stove_cook kernel, transliterated to C ON PURPOSE — and the Java it
 * replaces, transliterated next to it.
 *
 * WHY THIS FILE EXISTS
 *
 * There is no `rustc` in this environment. The three Rust kernels in
 * `native/kernels/` have therefore never been compiled, never been run, and
 * never been timed. Twelve rounds of documentation said so honestly, and the
 * cost of that honesty was that the project could not answer the one question
 * that decides whether any of the Rust work is real:
 *
 *     does the Rust code compute what the Java computes?
 *
 * This file answers that question without a Rust compiler — on the same
 * machine, against the same golden vectors — by implementing the kernel and
 * the Java side by side in one translation unit:
 *
 *   rust_*   transliterates `native/kernels/stove_cook/src/lib.rs`
 *   java_*   transliterates `StoveTileEntity` as transcribed in
 *            `bench/golden/gen_stove_vectors.py`
 *
 * Both are fed `bench/golden/stove_vectors.json`, whose expected values come
 * from a hand transcription of the Java source and are asserted never to be
 * regenerated from kernel output.
 *
 * WHAT THIS PROVES
 *
 *   "The C transliteration of the Rust kernel returns, for every vector, what
 *    the hand transcription of the Java says it should."
 *
 * WHAT THIS DOES NOT PROVE
 *
 *   That `lib.rs` compiles. A typo C tolerates and Rust does not would be
 *   invisible here. This is a semantic test, not a syntax test, and it is
 *   labelled that way everywhere it appears. `cargo test` must still run when
 *   a toolchain exists; this closes a twelve-round-old gap, it does not
 *   replace the test.
 *
 * A BUG THIS CAUGHT
 *
 *   The first draft of `rust_cook_step` here used `Math.min` clamping and an
 *   `==` comparison — an intuitive reading of "the counter goes up until it
 *   hits the total". `lib.rs` actually writes the incremented value
 *   unconditionally and compares with `>=`. The two differ on
 *   `counter_past_total` (a counter far past its total) and on
 *   `negative_total`. That is precisely the class of mistake a transliteration
 *   is for, so the corrected version keeps this note instead of a clean
 *   history.
 *
 * Mirrored verbatim at `compat/kernels/stove_cook.c`; `scripts/sync-kernels.sh`
 * fails if the two differ by a byte, so the copy cannot rot.
 *
 * Build:  gcc -O2 -o /tmp/stove bench/stovesim.c
 * Run:    /tmp/stove golden    (JSON report, checked by bench/verify_kernels_c.py)
 *         /tmp/stove bench     (timing)
 */

#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SLOTS 6
#define OK 0
#define ERR_LEN -1
#define ERR_NEGATIVE -2
#define ERR_OVERFLOW -3

/* ==================================================================== */
/* rust_*: transliteration of native/kernels/stove_cook/src/lib.rs       */
/* ==================================================================== */

/*
 * cook_step_in_place, line for line. The three details that matter and that
 * a from-scratch implementation gets wrong:
 *
 *   1. ERR_NEGATIVE is checked on the value BEFORE the occupied gate, so a
 *      negative time in an empty slot still aborts the whole call.
 *   2. `times[i]` is written unconditionally with the incremented value.
 *      There is no clamp on this path.
 *   3. The comparison is `>=`, not `==`. A counter already past its total
 *      therefore finishes on EVERY subsequent tick, which is what Java does
 *      and what the golden vector `counter_past_total` pins down.
 */
int rust_cook_step(int32_t *times, const int32_t *totals, const uint8_t *occupied,
                   uint8_t *ready, int slots) {
    if (slots < 0 || slots > SLOTS) return ERR_LEN;
    for (int i = 0; i < slots; i++) {
        int32_t t = times[i];
        if (t < 0) return ERR_NEGATIVE;
        ready[i] = 0;
        if (occupied[i] != 1) continue;
        /* lib.rs: checked_add, and the release profile sets overflow-checks. */
        if (t == INT32_MAX) return ERR_OVERFLOW;
        t = t + 1;
        times[i] = t;
        if (t >= totals[i]) {
            ready[i] = 1; /* Java clears the slot; the counter stays where it is. */
        }
    }
    return OK;
}

/*
 * cool_step_in_place, line for line. This branch is the part of farming mods
 * nobody profiles: every unlit stove every tick, six slots, one clamp each.
 *
 *   if t < 0            -> ERR_NEGATIVE
 *   if t == 0           -> continue   (Java's `if (cookingTimes[i] > 0)`)
 *   t - 2, then MathHelper.clamp(t-2, 0, totals[i])
 */
int rust_cool_step(int32_t *times, const int32_t *totals, int slots) {
    if (slots < 0 || slots > SLOTS) return ERR_LEN;
    for (int i = 0; i < slots; i++) {
        int32_t t = times[i];
        if (t < 0) return ERR_NEGATIVE;
        if (t == 0) continue;
        int32_t dec = t - 2; /* t >= 1 here, so no underflow */
        int32_t max = totals[i];
        times[i] = dec < 0 ? 0 : (dec > max ? max : dec);
    }
    return OK;
}

/* ==================================================================== */
/* java_*: transliteration of the Java these replace                     */
/* ==================================================================== */

/*
 * cookAndOutputItems(), integer part only. Java's `++` wraps; the kernel
 * refuses. That single divergence is the documented `overflow_guard` vector
 * and is asserted as a divergence, not as a match.
 */
int java_cook_step(int32_t *times, const int32_t *totals, const uint8_t *occupied,
                   uint8_t *ready, int slots) {
    for (int i = 0; i < slots; i++) {
        ready[i] = 0;
        if (!occupied[i]) continue;
        int32_t t = (int32_t)((uint32_t)times[i] + 1u); /* Java ++ on int wraps */
        times[i] = t;
        if (t >= totals[i]) ready[i] = 1;
    }
    return OK;
}

/* The unlit branch of StoveTileEntity.tick(). */
int java_cool_step(int32_t *times, const int32_t *totals, int slots) {
    for (int i = 0; i < slots; i++) {
        if (times[i] <= 0) continue;
        int32_t dec = times[i] - 2;
        int32_t max = totals[i];
        times[i] = dec < 0 ? 0 : (dec > max ? max : dec);
    }
    return OK;
}

/* ==================================================================== */
/* the golden vectors                                                    */
/* ==================================================================== */

/*
 * Every row below is a byte-identical copy of a row in
 * `bench/golden/stove_vectors.json`. `bench/verify_kernels_c.py` parses that
 * file and compares it against this output, so a change to one without the
 * other fails instead of quietly weakening the suite.
 */
typedef struct {
    const char *name;
    int32_t times[SLOTS];
    int32_t totals[SLOTS];
    uint8_t occupied[SLOTS];
} Vector;

static const Vector LIT[] = {
    {"empty",              {0,0,0,0,0,0},      {200,200,200,200,200,200}, {0,0,0,0,0,0}},
    {"one_cooking",        {5,0,0,0,0,0},      {200,200,200,200,200,200}, {1,0,0,0,0,0}},
    {"one_finishes",       {199,0,0,0,0,0},    {200,200,200,200,200,200}, {1,0,0,0,0,0}},
    {"counter_past_total", {5000,0,0,0,0,0},   {200,200,200,200,200,200}, {1,0,0,0,0,0}},
    {"total_zero",         {0,0,0,0,0,0},      {0,0,0,0,0,0},             {1,1,1,1,1,1}},
    {"negative_total",     {0,0,0,0,0,0},      {-1,200,200,200,200,200},  {1,1,1,1,1,1}},
    {"negative_time_guard",{0,-7,0,0,0,0},     {200,200,200,200,200,200}, {1,1,1,1,1,1}},
    {"full_mixed",         {10,199,0,400,1,0}, {200,200,200,200,200,200}, {1,1,1,1,1,1}},
    {"overflow_guard",     {INT32_MAX,0,0,0,0,0}, {200,200,200,200,200,200}, {1,0,0,0,0,0}},
};
static const int N_LIT = (int)(sizeof LIT / sizeof LIT[0]);

static const Vector COOL[] = {
    {"cool_from_10",        {10,0,1,2,3,5000}, {200,200,200,200,200,200}, {0,0,0,0,0,0}},
    {"cool_to_zero",        {1,2,0,0,3,4},     {200,200,200,200,200,200}, {0,0,0,0,0,0}},
    {"cool_above_total",    {5000,0,0,0,0,0},  {200,200,200,200,200,200}, {0,0,0,0,0,0}},
    {"cool_zero_skipped",   {0,0,0,0,0,0},     {200,200,200,200,200,200}, {0,0,0,0,0,0}},
};
static const int N_COOL = (int)(sizeof COOL / sizeof COOL[0]);

static void print_ints(const int32_t *a) {
    printf("[%d,%d,%d,%d,%d,%d]", a[0], a[1], a[2], a[3], a[4], a[5]);
}
static void print_u8(const uint8_t *a) {
    printf("[%d,%d,%d,%d,%d,%d]", a[0], a[1], a[2], a[3], a[4], a[5]);
}

static int all_equal_i32(const int32_t *a, const int32_t *b) {
    return memcmp(a, b, sizeof(int32_t) * SLOTS) == 0;
}
static int all_equal_u8(const uint8_t *a, const uint8_t *b) {
    return memcmp(a, b, sizeof(uint8_t) * SLOTS) == 0;
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "golden";

    if (strcmp(mode, "golden") == 0) {
        printf("{\"lit\":[\n");
        for (int v = 0; v < N_LIT; v++) {
            int32_t tr[SLOTS], tj[SLOTS];
            uint8_t rr[SLOTS], rj[SLOTS];
            memcpy(tr, LIT[v].times, sizeof tr);
            memcpy(tj, LIT[v].times, sizeof tj);
            int rcr = rust_cook_step(tr, LIT[v].totals, LIT[v].occupied, rr, SLOTS);
            int rcj = java_cook_step(tj, LIT[v].totals, LIT[v].occupied, rj, SLOTS);

            /*
             * overflow_guard is a KNOWN divergence: Rust refuses so the JVM
             * takes the Java path; Java silently wraps. A test that called
             * this "mismatch" would be red forever or push us to weaken the
             * kernel to match a Java bug. A test that ignored it would hide a
             * real difference. So the expectation is named and asserted.
             */
            int same = (rcr == rcj) && all_equal_i32(tr, tj) && all_equal_u8(rr, rj);
            int overflow_ok = (rcr == ERR_OVERFLOW) && (rcj == OK) && (tj[0] == INT32_MIN);
            int is_overflow = strcmp(LIT[v].name, "overflow_guard") == 0;
            /* negative_time_guard: the kernel refuses what Java cannot produce. */
            int is_neg = strcmp(LIT[v].name, "negative_time_guard") == 0;
            if (is_neg) {
                same = (rcr == ERR_NEGATIVE) && (rcj == OK);
            }

            printf("  {\"name\":\"%s\",\"rust_rc\":%d,\"java_rc\":%d,"
                   "\"times_rust\":", LIT[v].name, rcr, rcj);
            print_ints(tr);
            printf(",\"times_java\":");
            print_ints(tj);
            printf(",\"ready_rust\":");
            print_u8(rr);
            printf(",\"ready_java\":");
            print_u8(rj);
            printf(",\"match\":\"%s\"}%s\n",
                   is_overflow ? (overflow_ok ? "known_divergence" : "false")
                   : is_neg   ? (same ? "known_divergence" : "false")
                              : (same ? "true" : "false"),
                   v + 1 < N_LIT ? "," : "");
        }
        printf("],\"cool\":[\n");
        for (int v = 0; v < N_COOL; v++) {
            int32_t tr[SLOTS], tj[SLOTS];
            memcpy(tr, COOL[v].times, sizeof tr);
            memcpy(tj, COOL[v].times, sizeof tj);
            int rcr = rust_cool_step(tr, COOL[v].totals, SLOTS);
            int rcj = java_cool_step(tj, COOL[v].totals, SLOTS);
            printf("  {\"name\":\"%s\",\"rust_rc\":%d,\"java_rc\":%d,"
                   "\"times_rust\":", COOL[v].name, rcr, rcj);
            print_ints(tr);
            printf(",\"times_java\":");
            print_ints(tj);
            printf(",\"match\":\"%s\"}%s\n",
                   (rcr == rcj && all_equal_i32(tr, tj)) ? "true" : "false",
                   v + 1 < N_COOL ? "," : "");
        }
        printf("]}\n");
        return 0;
    }

    /*
     * bench: one stove, six slots, one call per tick. Deliberately small —
     * a stove is six items, not sixty thousand, so this measures call
     * overhead rather than pretending a stove is a hot loop. It is here so
     * that the per-tick cost of the call exists as a number instead of a
     * guess; the honest use of it is "how much does adding this call cost
     * if a server has 400 stoves", which the report multiplies out.
     */
    {
        const int64_t ticks = 20000000LL;
        int32_t times[SLOTS] = {0, 0, 0, 0, 0, 0};
        const int32_t totals[SLOTS] = {200, 200, 200, 200, 200, 200};
        const uint8_t occupied[SLOTS] = {1, 1, 1, 1, 1, 1};
        uint8_t ready[SLOTS];
        int64_t sink = 0;
        for (int64_t k = 0; k < ticks; k++) {
            rust_cook_step(times, totals, occupied, ready, SLOTS);
            sink += ready[5];
        }
        printf("{\"ticks\":%lld,\"sink\":%lld}\n", (long long)ticks, (long long)sink);
    }
    return 0;
}
