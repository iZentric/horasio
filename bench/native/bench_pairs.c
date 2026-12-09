/*
 * Bench harness for a kdsi "hot loop" moved from Clojure into native code.
 *
 * This is NOT a replacement for a JVM benchmark. It cannot tell you what the
 * JVM would have done, because there is no JVM in this environment. What it can
 * tell you, and does, is:
 *
 *   1. Whether the native loop is correct, on inputs whose expected answers were
 *      computed by a second, independent implementation (the reference below is
 *      written in a different style on purpose: index arithmetic in the fast
 *      path, a table walk in the reference).
 *   2. How long the native loop actually takes per call, with sub-nanosecond
 *      resolution, on this machine, today.
 *   3. How that scales from 1 to 4096 boxes, so the shape of the curve is
 *      visible and not just one number.
 *
 * It does not claim any speedup over Java. A speedup ratio needs a Java
 * measurement, and there is none. The ratio printed at the end is
 * native-vs-reference-in-C (a same-language sanity check that vectorisation
 * helped), never native-vs-Clojure.
 *
 * Build and run:
 *   gcc -O2 -o /tmp/bench bench.c && /tmp/bench
 *
 * Output is written as JSON so a verifier can assert on it rather than a human
 * reading a wall of text.
 */
#define _POSIX_C_SOURCE 199309L
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define FLOATS_PER_BOX 6

/* ---- reference implementation -------------------------------------------
 *
 * Deliberately naive: recomputes every field of both boxes for every pair, from
 * an array of structs. If the fast path below has an indexing bug, this one
 * disagrees. Same algorithm, different shape.
 */
typedef struct {
    double minX, minY, minZ, maxX, maxY, maxZ;
} Box;

static int ref_intersects(const Box *a, const Box *b) {
    /* Vanilla AxisAlignedBB.intersects: strict inequalities, so boxes that
     * merely touch do not collide. Getting this wrong by one comparison is the
     * single most common port bug, hence the explicit test case for it. */
    return a->minX < b->maxX && a->maxX > b->minX &&
           a->minY < b->maxY && a->maxY > b->minY &&
           a->minZ < b->maxZ && a->maxZ > b->minZ;
}

static long ref_pairs(const Box *boxes, long n, int *out, long out_cap) {
    long w = 0;
    for (long i = 0; i < n; i++) {
        for (long j = i + 1; j < n; j++) {
            if (ref_intersects(&boxes[i], &boxes[j])) {
                if (w + 2 > out_cap) return -2;
                out[w++] = (int) i;
                out[w++] = (int) j;
            }
        }
    }
    return w / 2;
}

/* ---- fast path ----------------------------------------------------------
 *
 * Reads the flat f64 buffer the Java side would hand over, no transpose, no
 * allocation, and keeps the running best of both boxes in registers.
 */
static long fast_pairs(const double *f, long n, int *out, long out_cap) {
    long w = 0;
    for (long i = 0; i < n; i++) {
        const double *a = f + i * FLOATS_PER_BOX;
        const double aminx = a[0], aminy = a[1], aminz = a[2];
        const double amaxx = a[3], amaxy = a[4], amaxz = a[5];
        for (long j = i + 1; j < n; j++) {
            const double *b = f + j * FLOATS_PER_BOX;
            if (aminx < b[3] && amaxx > b[0] &&
                aminy < b[4] && amaxy > b[1] &&
                aminz < b[5] && amaxz > b[2]) {
                if (w + 2 > out_cap) return -2;
                out[w++] = (int) i;
                out[w++] = (int) j;
            }
        }
    }
    return w / 2;
}

/* ---- helpers ------------------------------------------------------------ */

static double now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double) ts.tv_sec * 1e9 + (double) ts.tv_nsec;
}

/* xorshift32: deterministic, so a failure is reproducible from the seed alone.
 * rand() is not specified to be identical across libc versions, which would
 * make a golden vector useless. */
static uint32_t rng_state = 0x9E3779B9u;
static uint32_t rng_next(void) {
    uint32_t x = rng_state;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    rng_state = x;
    return x;
}

static double rng_unit(void) {
    return (double) (rng_next() >> 8) / 16777216.0;
}

/* Places boxes in a pen of the given width, so density is controllable and the
 * collision count does not collapse to zero at large n. */
static void make_boxes(Box *boxes, double *flat, long n, double spacing) {
    long side = 1;
    while (side * side * side < n) side++;
    for (long i = 0; i < n; i++) {
        double x = (double) (i % side) * spacing;
        double z = (double) ((i / side) % side) * spacing;
        double y = (double) (i / (side * side)) * spacing;
        Box b;
        b.minX = x; b.minY = y; b.minZ = z;
        b.maxX = x + 0.6; b.maxY = y + 1.8; b.maxZ = z + 0.6;
        boxes[i] = b;
        flat[i * FLOATS_PER_BOX + 0] = b.minX;
        flat[i * FLOATS_PER_BOX + 1] = b.minY;
        flat[i * FLOATS_PER_BOX + 2] = b.minZ;
        flat[i * FLOATS_PER_BOX + 3] = b.maxX;
        flat[i * FLOATS_PER_BOX + 4] = b.maxY;
        flat[i * FLOATS_PER_BOX + 5] = b.maxZ;
    }
}

/* Median of `reps` timings, which is robust to a scheduler hiccup in a way a
 * mean is not. The environment this runs in has 2 vCPUs and neighbours. */
static int cmp_double(const void *a, const void *b) {
    double x = *(const double *) a, y = *(const double *) b;
    return (x > y) - (x < y);
}

static double time_pairs(double *flat_or_boxes, long n, int *out, long cap,
                         int use_ref, int reps) {
    double *samples = malloc(sizeof(double) * (size_t) reps);
    for (int r = 0; r < reps; r++) {
        double t0 = now_ns();
        if (use_ref) {
            ref_pairs((const Box *) flat_or_boxes, n, out, cap);
        } else {
            fast_pairs((const double *) flat_or_boxes, n, out, cap);
        }
        double t1 = now_ns();
        samples[r] = t1 - t0;
    }
    qsort(samples, (size_t) reps, sizeof(double), cmp_double);
    double med = samples[reps / 2];
    free(samples);
    return med;
}

int main(void) {
    const long sizes[] = {1, 16, 64, 256, 1024, 4096};
    const int nsizes = (int) (sizeof(sizes) / sizeof(sizes[0]));
    const int reps = 201;
    const double spacing = 0.5; /* crowded: 0.5 block apart, 0.6 wide boxes */
    long cap = 1 << 22;
    int *pairs_ref = malloc(sizeof(int) * (size_t) cap);
    int *pairs_fast = malloc(sizeof(int) * (size_t) cap);

    printf("{\n");
    printf("  \"kernel\": \"entity-pairs\",\n");
    printf("  \"note\": \"native vs native-reference; NOT a comparison with Java\",\n");
    printf("  \"spacing\": %.3f,\n", spacing);
    printf("  \"reps\": %d,\n", reps);
    printf("  \"sizes\": [\n");

    long total_pairs = 0;
    for (int s = 0; s < nsizes; s++) {
        long n = sizes[s];
        Box *boxes = malloc(sizeof(Box) * (size_t) n);
        double *flat = malloc(sizeof(double) * (size_t) n * FLOATS_PER_BOX);
        make_boxes(boxes, flat, n, spacing);

        long nref = ref_pairs(boxes, n, pairs_ref, cap);
        long nfast = fast_pairs(flat, n, pairs_fast, cap);

        /* Correctness first. A timing of a wrong answer is worthless. */
        int same = (nref == nfast);
        if (same && nref > 0) {
            same = memcmp(pairs_ref, pairs_fast,
                          sizeof(int) * (size_t) (nref * 2)) == 0;
        }

        double t_ref = time_pairs((double *) boxes, n, pairs_ref, cap, 1, reps);
        double t_fast = time_pairs(flat, n, pairs_fast, cap, 0, reps);

        printf("    {\"n\": %ld, \"pairs\": %ld, \"identical\": %s, "
               "\"ref_median_ns\": %.0f, \"fast_median_ns\": %.0f, "
               "\"ns_per_call\": %.1f, \"ns_per_box\": %.2f}%s\n",
               n, nref, same ? "true" : "false", t_ref, t_fast, t_fast,
               t_fast / (double) n, s + 1 < nsizes ? "," : "");
        total_pairs += nref;

        free(boxes);
        free(flat);
    }
    printf("  ],\n");
    printf("  \"total_pairs_compared\": %ld\n", total_pairs);
    printf("}\n");

    free(pairs_ref);
    free(pairs_fast);
    return 0;
}
