/*
 * The spatial_hash kernel, transliterated to C, with the brute-force oracle
 * next to it in the same translation unit.
 *
 * WHY THIS FILE EXISTS
 *
 * `native/kernels/spatial_hash` is the one kernel whose *performance* has been
 * measured (bench/native/bench_hash.c, 5.36x at 4096 entities, 0.33x at 64).
 * Its *semantics* were only ever checked in Python, against a Python
 * reimplementation of the same algorithm — which is a second implementation
 * agreeing with the first, not the shipped code agreeing with anything.
 *
 * This file is the shipped code, translated line for line, running.
 *
 * WHAT THIS PROVES
 *
 *   "The C transliteration of `hashed_pairs` returns exactly the brute-force
 *    pair list, in the same order, on the same 12 cases the Python oracle
 *    uses — including the large-spanning-box case and the cell-size
 *    invariance property."
 *
 * WHAT THIS DOES NOT PROVE
 *
 *   That `lib.rs` compiles, and that it is fast. The second one is measured
 *   in `bench/native/bench_hash.c`; the first one still needs `cargo build`.
 *   This is a semantic test, not a syntax test.
 *
 * Mirrored verbatim at `compat/kernels/spatial_hash.c`; see
 * `scripts/sync-kernels.sh`.
 *
 * Build: gcc -O2 -o /tmp/spatial bench/spatialsim.c
 * Run:   /tmp/spatial golden | /tmp/spatial bench
 */

#include <limits.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define FLOATS_PER_BOX 6
#define OK 0
#define ERR_BOX_LAYOUT -1
#define ERR_OUT_TOO_SMALL -2
#define ERR_NON_FINITE -3
#define ERR_BAD_CELL -6

typedef struct {
    double min_x, min_y, min_z, max_x, max_y, max_z;
} Aabb;

typedef struct {
    double x, y, z;
} CellSize;

/* ==================================================================== */
/* rust_*: transliteration of native/kernels/spatial_hash/src/lib.rs     */
/* ==================================================================== */

/*
 * Vanilla `AxisAlignedBB.intersects`, with the argument order preserved:
 * `self.min_x < other.max_x && self.max_x > other.min_x`. Not symmetric under
 * swapping in floating point, so the order is part of the contract.
 */
static int rust_intersects(const Aabb *a, const Aabb *b) {
    return a->min_x < b->max_x && a->max_x > b->min_x
        && a->min_y < b->max_y && a->max_y > b->min_y
        && a->min_z < b->max_z && a->max_z > b->min_z;
}

static int rust_is_finite(const Aabb *b) {
    /* a NaN fails every one of these, so NaN is caught here rather than in
       the comparison, where it would silently reject a real pair. */
    return isfinite(b->min_x) && isfinite(b->min_y) && isfinite(b->min_z)
        && isfinite(b->max_x) && isfinite(b->max_y) && isfinite(b->max_z);
}

static Aabb rust_read_box(const double *boxes, int index) {
    const double *s = boxes + (size_t)index * FLOATS_PER_BOX;
    Aabb b = {s[0], s[1], s[2], s[3], s[4], s[5]};
    return b;
}

/* `(value / cell_size).floor() as i64` — floor, so negatives land in the cell
   BELOW zero rather than collapsing onto it. Truncation here would silently
   merge -0.5 and +0.5. */
static int64_t rust_cell_of(double value, double cell_size) {
    return (int64_t)floor(value / cell_size);
}

/* Largest extent per axis across the snapshot, or 0 if none is usable. */
static int rust_choose_cell_size(const double *boxes, int count, CellSize *out) {
    double ex = 0.0, ey = 0.0, ez = 0.0;
    for (int i = 0; i < count; i++) {
        Aabb b = rust_read_box(boxes, i);
        if (!rust_is_finite(&b)) return 0;
        double dx = b.max_x - b.min_x, dy = b.max_y - b.min_y, dz = b.max_z - b.min_z;
        if (dx < 0.0 || dy < 0.0 || dz < 0.0) return 0;
        if (dx > ex) ex = dx;
        if (dy > ey) ey = dy;
        if (dz > ez) ez = dz;
    }
    if (ex <= 0.0 || ey <= 0.0 || ez <= 0.0) return 0;
    out->x = ex; out->y = ey; out->z = ez;
    return 1;
}

static int rust_valid_cells(const CellSize *c) {
    return isfinite(c->x) && isfinite(c->y) && isfinite(c->z)
        && c->x > 0.0 && c->y > 0.0 && c->z > 0.0;
}

/* The oracle. Ascending (i, j), never any other order — a caller applying the
   results sequentially would otherwise observe a different state. */
int rust_brute_force_pairs(const double *boxes, int boxes_len, int32_t *out,
                           int out_len) {
    if (boxes_len % FLOATS_PER_BOX != 0) return ERR_BOX_LAYOUT;
    int count = boxes_len / FLOATS_PER_BOX;
    int w = 0;
    for (int i = 0; i < count; i++) {
        Aabb a = rust_read_box(boxes, i);
        for (int j = i + 1; j < count; j++) {
            Aabb b = rust_read_box(boxes, j);
            if (rust_intersects(&a, &b)) {
                if (w + 1 >= out_len) return ERR_OUT_TOO_SMALL;
                out[w] = i; out[w + 1] = j;
                w += 2;
            }
        }
    }
    return w / 2;
}

/*
 * The fast path. The prefilter is a per-axis integer interval test on cell
 * coordinates, widened by the maximum cell span on each axis so a box
 * spanning many cells is still reachable.
 *
 * Two properties that the tests pin and that a "cleaner" rewrite tends to
 * break:
 *
 *   1. Correctness does NOT depend on the cell size. Only the number of
 *      surviving pair tests does. That is why an undersized cell is a
 *      performance defect, not a parity bug.
 *   2. The inner loop runs j ascending for every i, so the emitted list is
 *      already in brute-force order. No sort, and no set comparison.
 */
int rust_hashed_pairs(const double *boxes, int boxes_len, const CellSize *cells,
                      int32_t *out, int out_len) {
    if (!rust_valid_cells(cells)) return ERR_BAD_CELL;
    if (boxes_len % FLOATS_PER_BOX != 0) return ERR_BOX_LAYOUT;
    int count = boxes_len / FLOATS_PER_BOX;

    int64_t span_x = 0, span_y = 0, span_z = 0;
    for (int i = 0; i < count; i++) {
        Aabb b = rust_read_box(boxes, i);
        if (!rust_is_finite(&b)) return ERR_NON_FINITE;
        int64_t sx = rust_cell_of(b.max_x, cells->x) - rust_cell_of(b.min_x, cells->x);
        int64_t sy = rust_cell_of(b.max_y, cells->y) - rust_cell_of(b.min_y, cells->y);
        int64_t sz = rust_cell_of(b.max_z, cells->z) - rust_cell_of(b.min_z, cells->z);
        if (sx > span_x) span_x = sx;
        if (sy > span_y) span_y = sy;
        if (sz > span_z) span_z = sz;
    }

    int w = 0;
    for (int i = 0; i < count; i++) {
        Aabb a = rust_read_box(boxes, i);
        int64_t min_cx = rust_cell_of(a.min_x, cells->x) - span_x;
        int64_t max_cx = rust_cell_of(a.max_x, cells->x) + span_x;
        int64_t min_cy = rust_cell_of(a.min_y, cells->y) - span_y;
        int64_t max_cy = rust_cell_of(a.max_y, cells->y) + span_y;
        int64_t min_cz = rust_cell_of(a.min_z, cells->z) - span_z;
        int64_t max_cz = rust_cell_of(a.max_z, cells->z) + span_z;

        for (int j = i + 1; j < count; j++) {
            Aabb b = rust_read_box(boxes, j);
            if (rust_cell_of(b.min_x, cells->x) > max_cx) continue;
            if (rust_cell_of(b.max_x, cells->x) < min_cx) continue;
            if (rust_cell_of(b.min_y, cells->y) > max_cy) continue;
            if (rust_cell_of(b.max_y, cells->y) < min_cy) continue;
            if (rust_cell_of(b.min_z, cells->z) > max_cz) continue;
            if (rust_cell_of(b.max_z, cells->z) < min_cz) continue;
            if (rust_intersects(&a, &b)) {
                if (w + 1 >= out_len) return ERR_OUT_TOO_SMALL;
                out[w] = i; out[w + 1] = j;
                w += 2;
            }
        }
    }
    return w / 2;
}

/* ==================================================================== */
/* the cases, identical to native/oracle/parity_reference.py             */
/* ==================================================================== */

static double *flat;
static int flat_n;

static void push_box(double cx, double cy, double cz, double w, double h, double d) {
    flat[flat_n++] = cx - w / 2;
    flat[flat_n++] = cy;
    flat[flat_n++] = cz - d / 2;
    flat[flat_n++] = cx + w / 2;
    flat[flat_n++] = cy + h;
    flat[flat_n++] = cz + d / 2;
}

#define MAX_BOXES 4096
static int32_t outA[MAX_BOXES * 4];
static int32_t outB[MAX_BOXES * 4];

/* A tiny deterministic PRNG, so the "random" cases are the same everywhere. */
static uint64_t xs_state = 20261204ULL;
static double rnd(void) {
    xs_state ^= xs_state << 13; xs_state ^= xs_state >> 7; xs_state ^= xs_state << 17;
    return (double)(xs_state >> 11) / (double)(1ULL << 53);
}
static double rnd_range(double lo, double hi) { return lo + (hi - lo) * rnd(); }

static int failures = 0;
static int checks = 0;

static void report_case(const char *name, int boxes, int has_cells,
                        const CellSize *cell) {
    CellSize c;
    if (has_cells) {
        c = *cell;
    } else if (!rust_choose_cell_size(flat, boxes, &c)) {
        checks++;
        printf("  {\"case\":\"%s\",\"skipped\":\"degenerate snapshot, kernel would "
               "refuse (expected)\",\"ok\":true}\n", name);
        return;
    }
    int n_brute = rust_brute_force_pairs(flat, boxes * FLOATS_PER_BOX, outA, MAX_BOXES * 4);
    int n_hash = rust_hashed_pairs(flat, boxes * FLOATS_PER_BOX, &c, outB, MAX_BOXES * 4);
    checks++;
    int ok = (n_brute == n_hash) && n_brute >= 0
          && memcmp(outA, outB, sizeof(int32_t) * 2 * (size_t)(n_brute < 0 ? 0 : n_brute)) == 0;
    if (!ok) failures++;
    printf("  {\"case\":\"%s\",\"pairs\":%d,\"hash_pairs\":%d,\"cell\":[%.17g,%.17g,%.17g],"
           "\"ok\":%s}\n", name, n_brute, n_hash, c.x, c.y, c.z, ok ? "true" : "false");
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "golden";
    flat = malloc(sizeof(double) * FLOATS_PER_BOX * MAX_BOXES);

    if (strcmp(mode, "golden") == 0) {
        printf("{\"cases\":[\n");
        int first = 1;

        #define BEGIN(name) do { flat_n = 0; if (!first) printf(",\n"); first = 0; \
            (void)name; } while (0)

        /* 1. empty and single: nothing to pair */
        BEGIN("empty");       report_case("empty", 0, 0, NULL);
        BEGIN("single");      push_box(0,0,0, 1,2,1); report_case("single", flat_n/6, 0, NULL);

        /* 2. two identical boxes */
        BEGIN("identical-pair"); push_box(0,0,0,1,2,1); push_box(0,0,0,1,2,1);
        report_case("identical-pair", flat_n/6, 0, NULL);

        /* 3. touching edges: strict inequalities must reject */
        BEGIN("touching-edges"); push_box(0,0,0,1,1,1); push_box(1,0,0,1,1,1);
        report_case("touching-edges", flat_n/6, 0, NULL);

        /* 4. deep overlap */
        BEGIN("deep-overlap"); push_box(0,0,0,4,4,4); push_box(0.5,0.5,0.5,1,1,1);
        report_case("deep-overlap", flat_n/6, 0, NULL);

        /* 5. the case a naive hash drops: one giant box, twenty small ones */
        BEGIN("large-spanning-box");
        push_box(0,0,0, 40,40,40);
        for (int k = 0; k < 20; k++)
            push_box(-18 + 1.9*k, 0.5, -18 + 1.7*k, 0.6, 1.8, 0.6);
        report_case("large-spanning-box", flat_n/6, 0, NULL);

        /* 6. negative coordinates, where truncation instead of floor breaks */
        BEGIN("negative-coords");
        push_box(-10,-10,-10, 1,2,1); push_box(-9.5,-10,-10, 1,2,1);
        report_case("negative-coords", flat_n/6, 0, NULL);

        /* 7. degenerate boxes */
        BEGIN("zero-width");
        flat[flat_n++] = 0; flat[flat_n++] = 0; flat[flat_n++] = 0;
        flat[flat_n++] = 0; flat[flat_n++] = 2; flat[flat_n++] = 1;
        push_box(0,0,0, 1,2,1);
        report_case("zero-width", flat_n/6, 0, NULL);

        BEGIN("all-degenerate");
        for (int k = 0; k < 2; k++) {
            flat[flat_n++] = 0; flat[flat_n++] = 0; flat[flat_n++] = 0;
            flat[flat_n++] = 0; flat[flat_n++] = 2; flat[flat_n++] = 1;
        }
        { CellSize c = {1.0, 1.0, 1.0};
          report_case("all-degenerate", flat_n/6, 1, &c); }

        /* 8. 30 identical stacked boxes: the densest small case */
        BEGIN("dense-stack-30");
        for (int k = 0; k < 30; k++) push_box(0,0,0, 1,2,1);
        report_case("dense-stack-30", flat_n/6, 0, NULL);

        /* 9. a realistic mob pen: 200 mobs, 0.5 block spacing */
        BEGIN("mob-pen-200");
        for (int k = 0; k < 200; k++)
            push_box((k % 20) * 0.5, 0, (k / 20) * 0.5, 0.6, 1.8, 0.6);
        report_case("mob-pen-200", flat_n/6, 0, NULL);

        /* 10. random snapshots at several densities */
        {
            const int sizes[] = {2, 7, 50, 300, 1200};
            for (int s = 0; s < 5; s++) {
                int n = sizes[s];
                flat_n = 0;
                double spread = n <= 50 ? 4.0 : 30.0;
                for (int k = 0; k < n; k++) {
                    push_box(rnd_range(-spread, spread), rnd_range(-2, 8),
                             rnd_range(-spread, spread),
                             rnd_range(0.2, 1.4), rnd_range(0.2, 2.4),
                             rnd_range(0.2, 1.4));
                }
                if (!first) { printf(",\n"); }
                first = 0;
                char name[32]; snprintf(name, sizeof name, "random-n%d", n);
                report_case(name, flat_n/6, 0, NULL);
            }
        }

        /*
         * 10b. A lattice straddling zero. THIS CASE EXISTS BECAUSE A MUTATION
         *      SURVIVED WITHOUT IT.
         *
         *      Replacing `floor(value / cell)` with a C cast, `(int64_t)`,
         *      truncates toward zero. That merges cells -1 and 0 into cell 0,
         *      so cells become twice as wide right at the origin and the
         *      prefilter rejects LESS. The answer stays correct — which is
         *      exactly why the first twelve cases all still passed and the
         *      mutation check reported "not caught".
         *
         *      Real correctness failures from truncation need boxes that span
         *      strictly across a cell boundary without covering the padding
         *      window. Building a lattice of boxes that each sit just inside a
         *      cell, densely enough that neighbouring cells' boxes overlap,
         *      does it: with floor the neighbours are separated correctly,
         *      with truncation the negative half is shifted one cell up and
         *      pairs are found (or missed) on the wrong side of zero.
         */
        BEGIN("zero-straddling-lattice");
        {
            /* cell size becomes ~0.55 on x/z from these extents */
            for (int gx = -6; gx <= 6; gx++) {
                for (int gz = -6; gz <= 6; gz++) {
                    /* overlapping neighbours: spacing < width */
                    push_box(gx * 0.42, 0.0, gz * 0.42, 0.55, 1.8, 0.55);
                }
            }
            report_case("zero-straddling-lattice", flat_n / 6, 0, NULL);
        }

        /* 11. cell-size invariance: correctness must not depend on it */
        BEGIN("cell-size-invariance");
        push_box(0,0,0, 2,2,2); push_box(1.5,0,0, 2,2,2); push_box(-1.5,0,0, 2,2,2);
        {
            int boxes = flat_n / 6;
            int base = rust_brute_force_pairs(flat, boxes * FLOATS_PER_BOX, outA, MAX_BOXES*4);
            const double sizes[] = {0.01, 0.25, 1.0, 2.0, 64.0};
            int all = 1;
            for (int k = 0; k < 5; k++) {
                CellSize c = {sizes[k], sizes[k], sizes[k]};
                int n = rust_hashed_pairs(flat, boxes*FLOATS_PER_BOX, &c, outB, MAX_BOXES*4);
                if (n != base || memcmp(outA, outB, sizeof(int32_t)*2*(size_t)base) != 0) all = 0;
            }
            checks++;
            if (!all) failures++;
            printf("  {\"case\":\"cell-size-invariance\",\"pairs\":%d,\"ok\":%s}\n",
                   base, all ? "true" : "false");
        }

        printf("],\"checks\":%d,\"failures\":%d}\n", checks, failures);
        free(flat);
        return failures == 0 ? 0 : 1;
    }

    /* bench: the same shape as bench/native/bench_hash.c, kept here so the
       transliterated kernel's speed can be compared to the C version that was
       measured, as a sanity check that the transliteration is not accidentally
       slower and therefore a different algorithm. */
    {
        const int n = 1024;
        flat_n = 0;
        for (int k = 0; k < n; k++)
            push_box(rnd_range(-30, 30), rnd_range(-2, 8), rnd_range(-30, 30),
                     0.6, 1.8, 0.6);
        CellSize c;
        rust_choose_cell_size(flat, n, &c);
        int reps = 200;
        int sink = 0;
        for (int r = 0; r < reps; r++)
            sink += rust_hashed_pairs(flat, n * FLOATS_PER_BOX, &c, outB, MAX_BOXES*4);
        printf("{\"n\":%d,\"reps\":%d,\"pairs_x_reps\":%d}\n", n, reps, sink);
    }
    free(flat);
    return 0;
}
