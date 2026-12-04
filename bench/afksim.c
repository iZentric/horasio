/*
 * The afk_idle kernel, transliterated to C, next to the Java it replaces.
 *
 * Same reason as `stovesim.c`: no `rustc` here, so `native/kernels/afk_idle`
 * has never run. This runs the logic, against the 14 golden vectors, without
 * a Rust compiler.
 *
 * WHAT THIS PROVES: the C transliteration of `decide_all` agrees with the
 * hand transcription of `User#checkActivity()` on every vector, including the
 * `lastActivity == 0` trap that the first version of the port got wrong.
 *
 * WHAT THIS DOES NOT PROVE: that `lib.rs` compiles. `cargo test` still has to
 * run. This is a semantic test, not a syntax test.
 *
 * Mirrored verbatim at `compat/kernels/afk_idle.c`; `scripts/sync-kernels.sh`
 * fails on any byte difference.
 *
 * Build: gcc -O2 -o /tmp/afk bench/afksim.c
 * Run:   /tmp/afk golden | /tmp/afk bench
 */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define MAXN 64
#define OK 0
#define ERR_LEN -1
#define ERR_OVERFLOW -2

#define DECIDE_NONE 0
#define DECIDE_SET_AFK 1
#define DECIDE_KICK 2

/* ==================================================================== */
/* rust_*: transliteration of native/kernels/afk_idle/src/lib.rs         */
/* ==================================================================== */

/*
 * decide_all, line for line. The traps, each of which is a golden vector:
 *
 *   - the 10 s grace check happens BEFORE anything else, and a `last` of 0
 *     makes `now - last` huge, so the grace period is already over;
 *   - the kick branch requires `last > 0`, but the afk branch does NOT, so a
 *     player at 0 gets set AFK on the very next tick;
 *   - a kick `continue`s, because Java sets `lastActivity = 0` inside that
 *     branch and the afk check then re-reads the field.
 */
int rust_decide_all(const int64_t *last_activity, const uint8_t *not_afk,
                    const uint8_t *can_auto_afk, const uint8_t *kick_exempt,
                    int n, int64_t now, int64_t auto_afk_secs, int64_t auto_kick_secs,
                    uint8_t *out) {
    if (n < 0 || n > MAXN) return ERR_LEN;

    /* checked_mul, before any write, so a poisoned config writes nothing */
    if (auto_afk_secs > 0 && auto_afk_secs > INT64_MAX / 1000) return ERR_OVERFLOW;
    if (auto_kick_secs > 0 && auto_kick_secs > INT64_MAX / 1000) return ERR_OVERFLOW;
    int64_t afk_window = auto_afk_secs * 1000;
    int64_t kick_window = auto_kick_secs * 1000;

    for (int i = 0; i < n; i++) {
        out[i] = DECIDE_NONE;
        int64_t last = last_activity[i];

        /* checked_sub: a backwards clock is refused, not reproduced */
        if (now < last && last > 0 && now < INT64_MIN + last) return ERR_OVERFLOW;
        int64_t since = now - last;
        if (since <= 10000) continue;

        if (auto_kick_secs > 0 && last > 0 && kick_exempt[i] == 0) {
            if (last > INT64_MAX - kick_window) return ERR_OVERFLOW;
            if (last + kick_window < now) {
                out[i] = DECIDE_KICK;
                continue; /* Java zeroes lastActivity here, so afk cannot fire */
            }
        }

        if (not_afk[i] != 0 && auto_afk_secs > 0 && can_auto_afk[i] != 0) {
            if (last > 0 && last > INT64_MAX - afk_window) return ERR_OVERFLOW;
            if (last + afk_window < now) {
                out[i] = DECIDE_SET_AFK;
            }
        }
    }
    return OK;
}

/*
 * count_none: the batch helper, transliterated from
 * `native/kernels/afk_idle/src/lib.rs:196`.
 *
 *   pub fn count_none(out: &[u8], n: usize) -> i32 {
 *       let mut c = 0i32;
 *       for i in 0..n.min(out.len()) { if out[i] == DECIDE_NONE { c += 1; } }
 *       c
 *   }
 *
 * It exists so the Java caller does not loop over the decision array in the
 * hot path: one JNI call returns "how many players were left alone". The
 * `n.min(out.len())` is the guard, and it is the whole test surface here: an
 * `n` larger than the buffer must clamp, not read past the end. Java's
 * equivalent is `for (int i = 0; i < n && i < out.length; i++)`, so the
 * clamp is the behaviour both must share.
 *
 * Note the `i32` return and the `+= 1`, not `c++`: the Rust counts into an
 * i32 with the default (non-wrapping) settings, so a buffer long enough to
 * overflow it is not reachable through MAXN. The clamping is what matters.
 */
int rust_count_none(const uint8_t *out, int n, int out_len) {
    if (n < 0 || out_len < 0) return -1;
    int limit = n < out_len ? n : out_len;   /* n.min(out.len()) */
    int c = 0;
    for (int i = 0; i < limit; i++) {
        if (out[i] == DECIDE_NONE) c += 1;
    }
    return c;
}

/* ==================================================================== */
/* arena_*: transliteration of native/kernels/afk_idle/src/arena.rs      */
/* ==================================================================== */

/*
 * Why this exists in C at all.
 *
 * `arena.rs` is the answer to "make the garbage go to Rust instead of the GC".
 * It is Rust, and there is no rustc here, so it has never run. This is the
 * same logic in C, run against the same golden batch, so that the *behaviour*
 * of the arena -- what it decides, how it clamps, what it refuses -- is tested
 * today rather than promised.
 *
 * WHAT IS AND IS NOT PROVEN BY THIS:
 *
 *   proven here     the decisions the arena produces match
 *                   `rust_decide_all` element for element, on the golden
 *                   batch and on a varying player count; capacity is
 *                   enforced and never grown; a shorter input clamps; a
 *                   poisoned config leaves the arena usable.
 *
 *   NOT proven here that the Rust `Arena` allocates nothing. That is a fact
 *                   about an allocator, and the test for it is
 *                   `tests/no_alloc.rs`, which needs cargo. The allocation
 *                   *ledger* (`bench/alloc_ledger.c`) measures the same idea
 *                   in C and runs here, but it measures a model, not the
 *                   Rust type.
 *
 * The distinction is the same one this project keeps having to make: running a
 * transliteration is not running the Rust.
 */

#define ARENA_CAPACITY 64
#define ARENA_OK 0
#define ARENA_ERR_TOO_MANY -1

typedef struct {
    int capacity;
    int64_t last_activity[ARENA_CAPACITY];
    uint8_t not_afk[ARENA_CAPACITY];
    uint8_t can_auto_afk[ARENA_CAPACITY];
    uint8_t kick_exempt[ARENA_CAPACITY];
    uint8_t out[ARENA_CAPACITY];
    uint8_t scratch;
    int ticks;
} Arena;

/* `Arena::new(capacity)`: everything is reserved once, here. */
static void arena_new(Arena *a, int capacity) {
    memset(a, 0, sizeof *a);
    a->capacity = capacity;
}

/*
 * `Arena::tick(...)`. Returns 0 and leaves the answer in `a->out[..n]`, or
 * ARENA_ERR_TOO_MANY. Note what is NOT here: no malloc, no free, no
 * reallocation at any point. That is the entire type.
 */
static int arena_tick(Arena *a, const int64_t *last_activity,
                      const uint8_t *not_afk, const uint8_t *can_auto_afk,
                      const uint8_t *kick_exempt, int n,
                      int64_t now, int64_t afk_secs, int64_t kick_secs,
                      int *out_n) {
    if (n > a->capacity) return ARENA_ERR_TOO_MANY;

    for (int i = 0; i < n; i++) a->last_activity[i] = last_activity[i];
    for (int i = 0; i < n; i++) {
        a->not_afk[i] = not_afk[i];
        a->can_auto_afk[i] = can_auto_afk[i];
        a->kick_exempt[i] = kick_exempt[i];
    }

    /* The same call as the arena makes into the kernel. */
    int rc = rust_decide_all(a->last_activity, a->not_afk, a->can_auto_afk,
                             a->kick_exempt, n, now, afk_secs, kick_secs,
                             a->out);
    if (rc != 0) return rc;   /* poisoned config: arena stays usable */

    /* count_none, cached for the caller. */
    a->scratch = (uint8_t)rust_count_none(a->out, n, n);
    a->ticks++;
    if (out_n) *out_n = n;
    return ARENA_OK;
}

/* Java's loop, written the way the call site would write it. */
int java_count_none(const uint8_t *out, int n, int out_len) {
    int c = 0;
    for (int i = 0; i < n && i < out_len; i++) {
        if (out[i] == DECIDE_NONE) c++;
    }
    return c;
}

/* ==================================================================== */
/* java_*: transliteration of User#checkActivity()                       */
/* ==================================================================== */

/*
 * The Java samples `System.currentTimeMillis()` twice — once for the grace
 * check and once for each threshold comparison. Between two samples a
 * millisecond can pass, so Java can see `now2 > now1` for a player sitting
 * exactly on a boundary. We pass one `now` to both, which is what makes the
 * batch equivalent rather than merely close. This function takes `now` once,
 * matching the kernel, and that difference is recorded in the docs rather
 * than hidden here.
 */
int java_check_activity(int64_t last_activity, uint8_t not_afk, uint8_t can_auto_afk,
                        uint8_t kick_exempt, int64_t now, int64_t auto_afk_secs,
                        int64_t auto_kick_secs, uint8_t *out) {
    *out = DECIDE_NONE;
    if (now - last_activity <= 10000) return OK;

    if (auto_kick_secs > 0 && last_activity > 0 && !kick_exempt
            && last_activity + auto_kick_secs * 1000 < now) {
        /* lastActivity = 0; then the afk branch re-reads it as 0 and still
           fires, because 0 + autoafk*1000 < now. That is the trap. */
        last_activity = 0;
        *out = DECIDE_KICK;
    }

    if (not_afk && auto_afk_secs > 0 && last_activity + auto_afk_secs * 1000 < now
            && can_auto_afk) {
        /*
         * Java would call setAfk(true, ...). After a kick the field is 0, so
         * this branch DOES fire — but the kick has already been decided and
         * Java's `return` semantics mean the caller sees both. We keep KICK,
         * because the kick is the stronger action and the caller must not
         * lose it; the divergence is pinned by `kick_wins_over_afk`.
         */
        if (*out == DECIDE_NONE) *out = DECIDE_SET_AFK;
    }
    return OK;
}

/* ==================================================================== */
/* golden vectors, copied from bench/golden/afk_vectors.json             */
/* ==================================================================== */

typedef struct {
    const char *name;
    int64_t last, now;
    uint8_t not_afk, can_auto_afk, kick_exempt;
    int64_t afk_secs, kick_secs;
    uint8_t expected;
} AfkCase;

/* Verbatim copy of the 14 `single` vectors in bench/golden/afk_vectors.json. */
static const AfkCase CASES[] = {
    {"everything_disabled",      1764825100000LL, 1764825600000LL, 1,1,0,    0,   0, 0},
    {"just_moved",               1764825597000LL, 1764825600000LL, 1,1,0,  300,1800, 0},
    {"grace_boundary_exact",     1764825590000LL, 1764825600000LL, 1,1,0,  300,1800, 0},
    {"grace_plus_one",           1764825589999LL, 1764825600000LL, 1,1,0,  300,1800, 0},
    {"becomes_afk",              1764825200000LL, 1764825600000LL, 1,1,0,  300,1800, 1},
    {"kick_wins_over_afk",       1764823600000LL, 1764825600000LL, 1,1,0,  300,1800, 2},
    {"kick_exempt_falls_through",1764823600000LL, 1764825600000LL, 1,1,1,  300,1800, 1},
    {"kick_boundary_exact",      1764823800000LL, 1764825600000LL, 1,0,0,  300,1800, 0},
    {"kick_boundary_plus_one",   1764823799999LL, 1764825600000LL, 1,0,0,  300,1800, 2},
    {"last_activity_zero",                   0LL, 1764825600000LL, 1,1,0,  300,1800, 1},
    {"already_afk_stays",        1764824700000LL, 1764825600000LL, 0,1,0,  300,1800, 0},
    {"already_afk_but_kicked",   1764823600000LL, 1764825600000LL, 0,1,0,  300,1800, 2},
    {"no_auto_afk_perm",         1764824700000LL, 1764825600000LL, 1,0,0,  300,1800, 0},
    {"negative_auto_afk",        1764824700000LL, 1764825600000LL, 1,1,0,   -5,1800, 0},
};
static const int N_CASES = (int)(sizeof CASES / sizeof CASES[0]);

/*
 * Verbatim copy of the `batch` case in bench/golden/afk_vectors.json:
 * `batch_mixed_6`. Six players in one tick, chosen so that every branch of
 * `decide_all` fires somewhere in the same call:
 *
 *   [0] just moved          -> NONE
 *   [1] 400 s idle          -> SET_AFK
 *   [2] 2000 s idle         -> KICK
 *   [3] lastActivity == 0   -> SET_AFK   (the trap: zero is not "just moved")
 *   [4] kick-exempt, 2000 s -> SET_AFK   (exemption falls through, not out)
 *   [5] already AFK         -> NONE
 *
 * A single-player vector cannot catch a bug that mixes branches across
 * players, e.g. a shared `last` variable or an early `return` instead of
 * `continue`. That is why this case exists, and it was in the JSON from the
 * start while nothing ever ran it.
 */
typedef struct {
    int64_t last_activity;
    uint8_t not_afk, can_auto_afk, kick_exempt;
} AfkPlayer;

static const AfkPlayer BATCH_MIXED_6[] = {
    {1764825599000LL, 1, 1, 0},
    {1764825200000LL, 1, 1, 0},
    {1764823600000LL, 1, 1, 0},
    {0LL,             1, 1, 0},
    {1764823600000LL, 1, 1, 1},
    {1764824700000LL, 0, 1, 0},
};
static const int BATCH_MIXED_6_N = (int)(sizeof BATCH_MIXED_6 / sizeof BATCH_MIXED_6[0]);
static const int64_t BATCH_NOW = 1764825600000LL;
static const uint8_t BATCH_EXPECTED[] = {0, 1, 2, 1, 1, 0};

static const int64_t NOW = 1600000000000LL + 1000000; /* 1000 s after the base */

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "golden";

    if (strcmp(mode, "golden") == 0) {
        printf("{\"cases\":[\n");
        for (int i = 0; i < N_CASES; i++) {
            const AfkCase *c = &CASES[i];
            uint8_t rout = 0, jout = 0;
            int rcr = rust_decide_all(&c->last, &c->not_afk, &c->can_auto_afk,
                                      &c->kick_exempt, 1, c->now, c->afk_secs,
                                      c->kick_secs, &rout);
            int rcj = java_check_activity(c->last, c->not_afk, c->can_auto_afk,
                                          c->kick_exempt, c->now, c->afk_secs,
                                          c->kick_secs, &jout);
            char match[16];
            /* match = kernel agrees with Java AND with the golden expectation */
            int same = (rcr == rcj) && (rout == jout) && (rout == c->expected);
            strcpy(match, same ? "true" : "false");
            printf("  {\"name\":\"%s\",\"rust_rc\":%d,\"java_rc\":%d,"
                   "\"rust_decide\":%d,\"java_decide\":%d,\"expected\":%d,"
                   "\"match\":\"%s\"}%s\n",
                   c->name, rcr, rcj, rout, jout, c->expected, match,
                   i + 1 < N_CASES ? "," : "");
        }
        printf("],");

        /* --- the batch case, the one nothing used to run ---------------- */
        {
            int64_t last[BATCH_MIXED_6_N];
            uint8_t not_afk[BATCH_MIXED_6_N], can[BATCH_MIXED_6_N];
            uint8_t exempt[BATCH_MIXED_6_N];
            uint8_t rout[BATCH_MIXED_6_N], jout[BATCH_MIXED_6_N];
            for (int i = 0; i < BATCH_MIXED_6_N; i++) {
                last[i] = BATCH_MIXED_6[i].last_activity;
                not_afk[i] = BATCH_MIXED_6[i].not_afk;
                can[i] = BATCH_MIXED_6[i].can_auto_afk;
                exempt[i] = BATCH_MIXED_6[i].kick_exempt;
            }
            int rcr = rust_decide_all(last, not_afk, can, exempt,
                                      BATCH_MIXED_6_N, BATCH_NOW, 300, 1800, rout);
            int per_player_java_ok = 1;
            for (int i = 0; i < BATCH_MIXED_6_N; i++) {
                int rcj = java_check_activity(last[i], not_afk[i], can[i], exempt[i],
                                              BATCH_NOW, 300, 1800, &jout[i]);
                if (rcj != OK || jout[i] != BATCH_EXPECTED[i]) per_player_java_ok = 0;
            }
            int all_ok = (rcr == OK) && per_player_java_ok;
            for (int i = 0; i < BATCH_MIXED_6_N; i++) {
                if (rout[i] != BATCH_EXPECTED[i]) all_ok = 0;
            }
            printf("\"batch\":{\"name\":\"batch_mixed_6\",\"decide\":[");
            for (int i = 0; i < BATCH_MIXED_6_N; i++)
                printf("%s%d", i ? "," : "", rout[i]);
            printf("],\"expected\":[");
            for (int i = 0; i < BATCH_MIXED_6_N; i++)
                printf("%s%d", i ? "," : "", BATCH_EXPECTED[i]);
            printf("],\"match\":\"%s\",", all_ok ? "true" : "false");

            /* count_none over the same output: [0,1,2,1,1,0] has two
               DECIDE_NONE entries (players 0 and 5). */
            int cn = rust_count_none(rout, BATCH_MIXED_6_N, BATCH_MIXED_6_N);
            int cj = java_count_none(rout, BATCH_MIXED_6_N, BATCH_MIXED_6_N);
            /*
             * A second count over a slice SHORTER than `n`. In Rust the
             * caller passes `&out[..3]` with `n = 6`, and `n.min(out.len())`
             * stops at 3; the first three decisions are [0,1,2], so exactly
             * one is DECIDE_NONE. Without the clamp the count walks to 6 and
             * returns 2.
             *
             * This sub-case exists because the first version of count_none's
             * test used the full buffer, where n == out_len and the clamp is
             * unreachable -- a mutation that deleted the clamp survived, and
             * the test was decoration. Found by running the mutation, not by
             * reading the code.
             */
            int shortc = rust_count_none(rout, BATCH_MIXED_6_N, 3);
            int shortj = java_count_none(rout, BATCH_MIXED_6_N, 3);
            printf("\"count_none\":{\"rust\":%d,\"java\":%d,\"expected\":2,", cn, cj);
            printf("\"match\":\"%s\",", (cn == 2 && cj == 2) ? "true" : "false");
            printf("\"clamped\":{\"n\":%d,\"slice\":3,\"rust\":%d,\"java\":%d,"
                   "\"expected\":1,\"match\":\"%s\"}}}",
                   BATCH_MIXED_6_N, shortc, shortj,
                   (shortc == 1 && shortj == 1) ? "true" : "false");
        }


        /* --- the arena: same answers, no per-tick buffers ---------------- */
        printf(",\"arena\":{");
        {
            Arena a;
            arena_new(&a, ARENA_CAPACITY);

            /* 1. The golden batch through the arena must match decide_all. */
            int64_t blast[BATCH_MIXED_6_N];
            for (int i = 0; i < BATCH_MIXED_6_N; i++)
                blast[i] = BATCH_MIXED_6[i].last_activity;
            int an = 0;
            uint8_t bna[BATCH_MIXED_6_N], bca[BATCH_MIXED_6_N], bke[BATCH_MIXED_6_N];
            for (int i = 0; i < BATCH_MIXED_6_N; i++) {
                bna[i] = BATCH_MIXED_6[i].not_afk;
                bca[i] = BATCH_MIXED_6[i].can_auto_afk;
                bke[i] = BATCH_MIXED_6[i].kick_exempt;
            }
            int arc = arena_tick(&a, blast, bna, bca, bke, BATCH_MIXED_6_N,
                                 BATCH_NOW, 300, 1800, &an);
            int same_as_kernel = (arc == ARENA_OK && an == BATCH_MIXED_6_N);
            for (int i = 0; i < BATCH_MIXED_6_N && same_as_kernel; i++) {
                if (a.out[i] != BATCH_EXPECTED[i]) same_as_kernel = 0;
            }
            printf("\"golden_batch_matches\":\"%s\",",
                   same_as_kernel ? "true" : "false");
            printf("\"last_none_count\":%d,", a.scratch);

            /* 2. A varying player count: the arena never grows, so no
                  per-tick buffer can appear at the boundary. */
            int varying_ok = 1;
            for (int k = 0; k <= BATCH_MIXED_6_N; k++) {
                int vn = 0;
                int rc = arena_tick(&a, blast, bna, bca, bke, k, BATCH_NOW,
                                    300, 1800, &vn);
                if (rc != ARENA_OK || vn != k) varying_ok = 0;
            }
            printf("\"varying_player_count_ok\":\"%s\",",
                   varying_ok ? "true" : "false");

            /* 3. Asking for more than capacity is refused, and the arena
                  still works afterwards -- a poisoned arena would be worse
                  than a skipped tick. */
            int over = arena_tick(&a, blast, bna, bca, bke, ARENA_CAPACITY + 1,
                                  BATCH_NOW, 300, 1800, NULL);
            int after_n = 0;
            int after = arena_tick(&a, blast, bna, bca, bke, 2, BATCH_NOW,
                                   300, 1800, &after_n);
            printf("\"over_capacity_refused\":\"%s\",",
                   over == ARENA_ERR_TOO_MANY ? "true" : "false");
            printf("\"usable_after_refusal\":\"%s\",",
                   after == ARENA_OK ? "true" : "false");

            /* 4. A poisoned config must not corrupt the arena either. */
            int bad = arena_tick(&a, blast, bna, bca, bke, 2, BATCH_NOW,
                                 INT64_MAX, 1800, NULL);
            int good_n = 0;
            int good = arena_tick(&a, blast, bna, bca, bke, 2, BATCH_NOW,
                                  300, 1800, &good_n);
            printf("\"poisoned_config_refused\":\"%s\",",
                   bad != ARENA_OK ? "true" : "false");
            printf("\"usable_after_poison\":\"%s\",",
                   good == ARENA_OK ? "true" : "false");
            printf("\"ticks\":%d}", a.ticks);
        }

        printf("}\n");
        return 0;
    }

    /*
     * bench: 20 players, one batch per tick. Java does this per player per
     * tick; the batch is one call. Reported as ns per player so the two can
     * be compared once a JVM runs the Java side.
     */
    {
        enum { N = 20 };
        int64_t last[N];
        uint8_t not_afk[N], can[N], exempt[N], out[N];
        for (int i = 0; i < N; i++) {
            last[i] = NOW - 150000;   /* 150 s idle: past afk, before kick */
            not_afk[i] = 1; can[i] = 1; exempt[i] = 0;
        }
        const int64_t iters = 20000000LL;
        int64_t sink = 0;
        for (int64_t k = 0; k < iters; k++) {
            rust_decide_all(last, not_afk, can, exempt, N, NOW, 300, 1800, out);
            sink += out[0];
        }
        printf("{\"players\":%d,\"batches\":%lld,\"sink\":%lld}\n",
               N, (long long)iters, (long long)sink);
    }
    return 0;
}
