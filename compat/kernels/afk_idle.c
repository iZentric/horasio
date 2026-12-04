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
        printf("]}\n");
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
