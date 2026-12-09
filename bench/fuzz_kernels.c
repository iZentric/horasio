/*
 * Hostile-input harness for the three kernels.
 *
 * THE QUESTION THIS ANSWERS
 *
 * The owner asked for a stable project and said, correctly, that "the chance
 * it crashes is lower in Rust than in C". That is true, and the reason is
 * specific: in Rust the failure modes that make C crash are either impossible
 * (bounds, use-after-free) or a checked panic (arithmetic overflow, with
 * `overflow-checks = true` in our release profile). In C the same mistakes are
 * undefined behaviour — they may crash, may corrupt memory, may silently
 * return a wrong number for months.
 *
 * What that *does not* mean is that our C transliterations are unsafe. They
 * carry the same guards as the Rust, because they are copied from it. This
 * harness proves the guards fire, under a sanitizer that catches exactly the
 * class of bug Rust prevents.
 *
 * WHAT IT RUNS
 *
 * Every kernel is fed inputs that a real server can actually produce and that
 * a naive implementation mishandles: NaN, +-inf, i32::MIN, i32::MAX,
 * i32::MIN+1, zero-size boxes, negative extents, empty arrays, and output
 * buffers that are one slot too small. The contract is: a documented error
 * code, never a crash and never a partial answer that looks valid.
 *
 * BUILD IT WITH SANITIZERS. That is the point.
 *
 *   gcc -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all \
 *       -o /tmp/fuzz bench/fuzz_kernels.c -lm
 *
 * `-fno-sanitize-recover=all` makes UBSan abort instead of printing and
 * carrying on, so undefined behaviour cannot hide behind exit code 0. ASan
 * catches the out-of-bounds and use-after-free that Rust would refuse at
 * compile time. Together they are the nearest thing to a Rust guarantee that
 * C can be given, and the difference is worth stating plainly: Rust guarantees
 * it for *every* input including the ones no test reaches; sanitizers only
 * catch the inputs a test actually executes.
 *
 * Mirrors the kernel sources in bench/{stove,afk,spatial}sim.c; keep the guard
 * logic in sync if those change.
 */

#include <math.h>
#include <limits.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define SLOTS 6
#define OK 0

/* ---- stove_cook ---- */
#define ST_ERR_LEN -1
#define ST_ERR_NEGATIVE -2
#define ST_ERR_OVERFLOW -3

static int stove_step(int32_t *times, const int32_t *totals, const uint8_t *occupied,
                      uint8_t *ready, int slots) {
    if (slots < 0 || slots > SLOTS) return ST_ERR_LEN;
    for (int i = 0; i < slots; i++) {
        int32_t t = times[i];
        if (t < 0) return ST_ERR_NEGATIVE;
        ready[i] = 0;
        if (occupied[i] != 1) continue;
        if (t == INT32_MAX) return ST_ERR_OVERFLOW;
        t = t + 1;
        times[i] = t;
        if (t >= totals[i]) ready[i] = 1;
    }
    return OK;
}

/* ---- afk_idle ---- */
#define AF_ERR_LEN -1
#define AF_ERR_OVERFLOW -2
#define AF_MAXN 64

static int afk_decide(const int64_t *last, const uint8_t *not_afk,
                      const uint8_t *can, const uint8_t *exempt,
                      int n, int64_t now, int64_t afk_s, int64_t kick_s,
                      uint8_t *out) {
    if (n < 0 || n > AF_MAXN) return AF_ERR_LEN;
    if (afk_s > 0 && afk_s > INT64_MAX / 1000) return AF_ERR_OVERFLOW;
    if (kick_s > 0 && kick_s > INT64_MAX / 1000) return AF_ERR_OVERFLOW;
    int64_t afk_w = afk_s * 1000, kick_w = kick_s * 1000;
    for (int i = 0; i < n; i++) {
        out[i] = 0;
        int64_t l = last[i];
        if (now < l && l > 0 && now < INT64_MIN + l) return AF_ERR_OVERFLOW;
        if (now - l <= 10000) continue;
        if (kick_s > 0 && l > 0 && exempt[i] == 0) {
            if (l > INT64_MAX - kick_w) return AF_ERR_OVERFLOW;
            if (l + kick_w < now) { out[i] = 2; continue; }
        }
        if (not_afk[i] && afk_s > 0 && can[i]) {
            if (l > 0 && l > INT64_MAX - afk_w) return AF_ERR_OVERFLOW;
            if (l + afk_w < now) out[i] = 1;
        }
    }
    return OK;
}

/* ---- spatial_hash ---- */
#define SP_ERR_LAYOUT -1
#define SP_ERR_TOO_SMALL -2
#define SP_ERR_NONFINITE -3
#define SP_ERR_BAD_CELL -6

typedef struct { double min_x, min_y, min_z, max_x, max_y, max_z; } Aabb;

static int sp_intersects(const Aabb *a, const Aabb *b) {
    return a->min_x < b->max_x && a->max_x > b->min_x
        && a->min_y < b->max_y && a->max_y > b->min_y
        && a->min_z < b->max_z && a->max_z > b->min_z;
}
static int sp_finite(const Aabb *b) {
    return isfinite(b->min_x) && isfinite(b->min_y) && isfinite(b->min_z)
        && isfinite(b->max_x) && isfinite(b->max_y) && isfinite(b->max_z);
}
static Aabb sp_read(const double *boxes, int i) {
    const double *s = boxes + (size_t)i * 6;
    Aabb b = {s[0], s[1], s[2], s[3], s[4], s[5]};
    return b;
}
static int64_t sp_cell(double v, double c) { return (int64_t)floor(v / c); }

static int sp_hashed(const double *boxes, int len, double cx, double cy, double cz,
                     int32_t *out, int out_len) {
    if (!(isfinite(cx) && isfinite(cy) && isfinite(cz) && cx > 0 && cy > 0 && cz > 0))
        return SP_ERR_BAD_CELL;
    if (len % 6 != 0) return SP_ERR_LAYOUT;
    int count = len / 6;
    int64_t sx = 0, sy = 0, sz = 0;
    for (int i = 0; i < count; i++) {
        Aabb b = sp_read(boxes, i);
        if (!sp_finite(&b)) return SP_ERR_NONFINITE;
        int64_t a = sp_cell(b.max_x, cx) - sp_cell(b.min_x, cx);
        int64_t c = sp_cell(b.max_y, cy) - sp_cell(b.min_y, cy);
        int64_t d = sp_cell(b.max_z, cz) - sp_cell(b.min_z, cz);
        if (a > sx) sx = a;
        if (c > sy) sy = c;
        if (d > sz) sz = d;
    }
    int w = 0;
    for (int i = 0; i < count; i++) {
        Aabb a = sp_read(boxes, i);
        int64_t min_cx = sp_cell(a.min_x, cx) - sx, max_cx = sp_cell(a.max_x, cx) + sx;
        int64_t min_cy = sp_cell(a.min_y, cy) - sy, max_cy = sp_cell(a.max_y, cy) + sy;
        int64_t min_cz = sp_cell(a.min_z, cz) - sz, max_cz = sp_cell(a.max_z, cz) + sz;
        for (int j = i + 1; j < count; j++) {
            Aabb b = sp_read(boxes, j);
            if (sp_cell(b.min_x, cx) > max_cx) continue;
            if (sp_cell(b.max_x, cx) < min_cx) continue;
            if (sp_cell(b.min_y, cy) > max_cy) continue;
            if (sp_cell(b.max_y, cy) < min_cy) continue;
            if (sp_cell(b.min_z, cz) > max_cz) continue;
            if (sp_cell(b.max_z, cz) < min_cz) continue;
            if (sp_intersects(&a, &b)) {
                if (w + 1 >= out_len) return SP_ERR_TOO_SMALL;
                out[w] = i; out[w + 1] = j;
                w += 2;
            }
        }
    }
    return w / 2;
}

/* ==================================================================== */
/* the cases                                                             */
/* ==================================================================== */

static int checks, failures;

static int emitted = 0;

static void expect(const char *what, int got, int want) {
    checks++;
    int ok = got == want;
    if (!ok) failures++;
    /* one separator, emitted here, so no block can forget or double it */
    if (emitted++) printf(",\n");
    printf("  {\"case\":\"%s\",\"got\":%d,\"want\":%d,\"ok\":\"%s\"}",
           what, got, want, ok ? "true" : "false");
}

int main(void) {
    printf("{\"cases\":[\n");

    /* ---------- stove: hostile integers ---------- */
    {
        int32_t times[SLOTS] = {0, 0, 0, 0, 0, 0};
        int32_t totals[SLOTS] = {200, 200, 200, 200, 200, 200};
        uint8_t occ[SLOTS] = {1, 1, 1, 1, 1, 1};
        uint8_t ready[SLOTS];

        /* separator handled by expect() */
        expect("stove/negative_current_time", stove_step(times, totals, occ, ready, -1),
               ST_ERR_LEN);
        expect("stove/slots_too_many", stove_step(times, totals, occ, ready, 7),
               ST_ERR_LEN);

        int32_t neg[SLOTS] = {0, -1, 0, 0, 0, 0};
        expect("stove/negative_time_refused", stove_step(neg, totals, occ, ready, SLOTS),
               ST_ERR_NEGATIVE);

        int32_t imax[SLOTS] = {INT32_MAX, 0, 0, 0, 0, 0};
        expect("stove/int_max_refused", stove_step(imax, totals, occ, ready, SLOTS),
               ST_ERR_OVERFLOW);

        int32_t imin[SLOTS] = {INT32_MIN, 0, 0, 0, 0, 0};
        expect("stove/int_min_refused", stove_step(imin, totals, occ, ready, SLOTS),
               ST_ERR_NEGATIVE);

        /* A negative total is legal in Java and MUST NOT be refused. This is
           the case that a "helpful" validation layer breaks. */
        int32_t zero_t[SLOTS] = {0, 0, 0, 0, 0, 0};
        int32_t negtot[SLOTS] = {-1, -1, -1, -1, -1, -1};
        expect("stove/negative_total_accepted_not_sanitised",
               stove_step(zero_t, negtot, occ, ready, SLOTS), OK);
    }

    /* ---------- afk: overflow and backwards clocks ---------- */
    {
        int64_t last[AF_MAXN];
        uint8_t nafk[AF_MAXN], can[AF_MAXN], ex[AF_MAXN], out[AF_MAXN];
        for (int i = 0; i < AF_MAXN; i++) { last[i] = 0; nafk[i] = can[i] = 1; ex[i] = 0; }

        /* separator handled by expect() */
        expect("afk/negative_n", afk_decide(last, nafk, can, ex, -1, 0, 300, 1800, out),
               AF_ERR_LEN);
        expect("afk/n_too_large", afk_decide(last, nafk, can, ex, AF_MAXN + 1, 0, 300, 1800, out),
               AF_ERR_LEN);

        /* a config value that would overflow the multiply must be refused
           BEFORE any write, so a poisoned config cannot half-decide the list */
        expect("afk/afk_secs_overflow_refused",
               afk_decide(last, nafk, can, ex, 1, 0, INT64_MAX, 1800, out),
               AF_ERR_OVERFLOW);
        expect("afk/kick_secs_overflow_refused",
               afk_decide(last, nafk, can, ex, 1, 0, 300, INT64_MAX, out),
               AF_ERR_OVERFLOW);

        /*
         * A last_activity so large that `last + window` overflows.
         *
         * The first version of this case used INT64_MAX - 10 and got OK,
         * which is CORRECT: `now - last` is then 10 ms, the grace guard
         * returns early, and the deadline is never computed. So the overflow
         * guards are only reachable in a narrow band — `last` must be more
         * than 10 s below `now` AND close enough to INT64_MAX to overflow the
         * window. That band still exists, which is why the guards stay:
         *   last = INT64_MAX - 200000  (0.2 s before now, > 10 s? no)
         * waiting 200 s of wall clock is not required, only that
         * `now - last > 10000` and `last + 1800000` overflow.
         * 200000 ms > 10000 ms, and INT64_MAX - 200000 + 1800000 overflows.
         */
        last[0] = INT64_MAX - 200000;
        expect("afk/deadline_overflow_refused",
               afk_decide(last, nafk, can, ex, 1, INT64_MAX, 300, 1800, out),
               AF_ERR_OVERFLOW);
        /* and the near-miss: 10 ms before now is inside the grace period, so
           no overflow is attempted and the answer is "do nothing" */
        last[0] = INT64_MAX - 10000;
        expect("afk/inside_grace_no_overflow_attempted",
               afk_decide(last, nafk, can, ex, 1, INT64_MAX, 300, 1800, out), OK);

        /* zero players is not an error */
        expect("afk/zero_players_ok",
               afk_decide(last, nafk, can, ex, 0, 1000, 300, 1800, out), OK);
    }

    /* ---------- spatial: NaN, inf, zero cells, tiny buffers ---------- */
    {
        int32_t out[64];

        /* separator handled by expect() */

        double nanbox[12] = {0, 0, 0, NAN, 1, 1, 5, 0, 0, 6, 1, 1};
        expect("spatial/nan_refused",
               sp_hashed(nanbox, 12, 1.0, 1.0, 1.0, out, 64), SP_ERR_NONFINITE);

        double infbox[12] = {0, 0, 0, INFINITY, 1, 1, 5, 0, 0, 6, 1, 1};
        expect("spatial/inf_refused",
               sp_hashed(infbox, 12, 1.0, 1.0, 1.0, out, 64), SP_ERR_NONFINITE);

        double negbox[12] = {-INFINITY, 0, 0, 1, 1, 1, 5, 0, 0, 6, 1, 1};
        expect("spatial/negative_inf_refused",
               sp_hashed(negbox, 12, 1.0, 1.0, 1.0, out, 64), SP_ERR_NONFINITE);

        double ok2[12] = {0, 0, 0, 1, 1, 1, 0.5, 0, 0, 1.5, 1, 1};
        expect("spatial/zero_cell_refused",
               sp_hashed(ok2, 12, 0.0, 1.0, 1.0, out, 64), SP_ERR_BAD_CELL);
        expect("spatial/negative_cell_refused",
               sp_hashed(ok2, 12, -1.0, 1.0, 1.0, out, 64), SP_ERR_BAD_CELL);
        expect("spatial/nan_cell_refused",
               sp_hashed(ok2, 12, NAN, 1.0, 1.0, out, 64), SP_ERR_BAD_CELL);

        /* a length that is not a multiple of six: the layout guard, which is
           the one that stands between a caller's bookkeeping bug and a read
           past the end of the buffer */
        expect("spatial/bad_length_refused",
               sp_hashed(ok2, 11, 1.0, 1.0, 1.0, out, 64), SP_ERR_LAYOUT);
        expect("spatial/empty_accepted",
               sp_hashed(ok2, 0, 1.0, 1.0, 1.0, out, 64), OK);

        /*
         * A buffer sized for EXACTLY n-1 pairs but holding n. This is the case
         * that actually reaches the write: the guard fires only after the
         * buffer is full, so a checker that never fills a buffer can never
         * test it. The verifier plants the bug by deleting the guard, and it
         * must then trip the sanitizer here.
         *
         * 6 identical boxes -> 15 pairs -> 30 ints. Give it 28.
         */
        {
            double stack6[36];
            for (int i = 0; i < 6; i++) {
                double *b = stack6 + i * 6;
                b[0] = 0; b[1] = 0; b[2] = 0; b[3] = 1; b[4] = 1; b[5] = 1;
            }
            int32_t tight[28];
            expect("spatial/output_exhausted_exactly",
                   sp_hashed(stack6, 36, 1.0, 1.0, 1.0, tight, 28), SP_ERR_TOO_SMALL);
        }

        /* an output buffer one slot too small must be refused, not written */
        double stack[36];
        for (int i = 0; i < 6; i++) {
            double *s = stack + i * 6;
            s[0] = 0; s[1] = 0; s[2] = 0; s[3] = 1; s[4] = 1; s[5] = 1;
        }
        /* six identical boxes = 15 pairs = 30 ints; give it 29 */
        expect("spatial/output_too_small_refused",
               sp_hashed(stack, 36, 1.0, 1.0, 1.0, out, 29), SP_ERR_TOO_SMALL);
        /* and with exactly enough it must succeed */
        expect("spatial/output_exactly_enough_ok",
               sp_hashed(stack, 36, 1.0, 1.0, 1.0, out, 30) >= 0 ? OK : -99, OK);

        /* extents that are negative (min > max): Java tolerates them and
           intersects() just returns false. Not sanitised, on purpose. */
        double inverted[12] = {5, 0, 0, 1, 1, 1, 0, 0, 0, 1, 1, 1};
        expect("spatial/inverted_box_not_sanitised",
               sp_hashed(inverted, 12, 1.0, 1.0, 1.0, out, 64) >= 0 ? OK : -99, OK);
    }

    printf("\n],\"checks\":%d,\"failures\":%d}\n", checks, failures);
    return failures == 0 ? 0 : 1;
}
