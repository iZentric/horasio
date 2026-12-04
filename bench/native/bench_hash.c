/*
 * Does the algorithm actually beat brute force? Measured, not asserted.
 *
 * The repo has claimed since round 3 that a per-axis spatial hash rejects
 * 85.9% of pair tests on a crowded mob pen. That number came from a Python
 * model. This is the same claim, rewritten in C and compiled with -O2, so it
 * can be checked in a language that runs at native speed and compared against a
 * brute-force loop compiled with the *same* flags on the *same* data.
 *
 * Why this comparison is fair and the earlier one was not:
 *
 *   - Both paths are in one translation unit, so one compiler pass, one set of
 *     flags, no build difference to explain away.
 *   - Both produce the identical pair list, compared with memcmp, before any
 *     timing is reported. A fast wrong answer is not a result.
 *   - Inputs are placed deterministically from a fixed seed.
 *
 * What this still does NOT tell you: whether it is faster than Java. There is
 * no JVM here. The number is native-vs-native, and the site says so.
 *
 * Build and run:
 *   gcc -O2 -o /tmp/bench_hash bench_hash.c && /tmp/bench_hash
 */
#define _POSIX_C_SOURCE 199309L
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#define FPB 6
#define MAX_CELLS 65536

static double now_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double) ts.tv_sec * 1e9 + (double) ts.tv_nsec;
}

static int cmp_double(const void *a, const void *b) {
    double x = *(const double *) a, y = *(const double *) b;
    return (x > y) - (x < y);
}

/* Brute force over the flat buffer. */
static long brute(const double *f, long n, int *out, long cap) {
    long w = 0;
    for (long i = 0; i < n; i++) {
        const double *a = f + i * FPB;
        for (long j = i + 1; j < n; j++) {
            const double *b = f + j * FPB;
            if (a[0] < b[3] && a[3] > b[0] &&
                a[1] < b[4] && a[4] > b[1] &&
                a[2] < b[5] && a[5] > b[2]) {
                if (w + 2 > cap) return -2;
                out[w++] = (int) i;
                out[w++] = (int) j;
            }
        }
    }
    return w / 2;
}

/*
 * Per-axis uniform grid. Cell size is the largest extent *per axis* over the
 * snapshot, which is the finding from round 3: one cubic cell sized by the
 * tallest dimension is three times too coarse on the axes where crowding
 * actually is, because a player is 0.6 wide and 1.8 tall.
 *
 * Pairs are emitted in ascending (i, j) order to match brute force exactly,
 * because the caller applies results in order and a reordered list is a
 * different program.
 */
static long hashed(const double *f, long n, int *out, long cap,
                   long *pair_tests_out) {
    if (n <= 0) return 0;

    double ex = 1e-9, ey = 1e-9, ez = 1e-9;
    for (long i = 0; i < n; i++) {
        const double *b = f + i * FPB;
        double sx = b[3] - b[0], sy = b[4] - b[1], sz = b[5] - b[2];
        if (sx > ex) ex = sx;
        if (sy > ey) ey = sy;
        if (sz > ez) ez = sz;
    }

    /* Grid dimensions from the bounding box of the snapshot. */
    double mnx = 1e300, mny = 1e300, mnz = 1e300;
    double mxx = -1e300, mxy = -1e300, mxz = -1e300;
    for (long i = 0; i < n; i++) {
        const double *b = f + i * FPB;
        if (b[0] < mnx) mnx = b[0];
        if (b[1] < mny) mny = b[1];
        if (b[2] < mnz) mnz = b[2];
        if (b[3] > mxx) mxx = b[3];
        if (b[4] > mxy) mxy = b[4];
        if (b[5] > mxz) mxz = b[5];
    }
    double gx = (mxx - mnx) / (ex > 0 ? ex : 1.0) + 1.0;
    double gy = (mxy - mny) / (ey > 0 ? ey : 1.0) + 1.0;
    double gz = (mxz - mnz) / (ez > 0 ? ez : 1.0) + 1.0;
    long nx = (long) gx, ny = (long) gy, nz = (long) gz;
    if (nx < 1) nx = 1;
    if (ny < 1) ny = 1;
    if (nz < 1) nz = 1;
    /* Padded so that a box spanning a cell boundary cannot index outside. */
    nx += 2; ny += 2; nz += 2;
    long cells = nx * ny * nz;
    if (cells > MAX_CELLS) {
        /* Fall back rather than allocate gigabytes. Reported, not hidden. */
        *pair_tests_out = n * (n - 1) / 2;
        return brute(f, n, out, cap);
    }

    long *head = malloc(sizeof(long) * (size_t) cells);
    long *next = malloc(sizeof(long) * (size_t) n);
    for (long c = 0; c < cells; c++) head[c] = -1;

    long *cx = malloc(sizeof(long) * (size_t) n);
    long *cy = malloc(sizeof(long) * (size_t) n);
    long *cz = malloc(sizeof(long) * (size_t) n);

    for (long i = 0; i < n; i++) {
        const double *b = f + i * FPB;
        long ix = (long) ((b[0] - mnx) / ex) + 1;
        long iy = (long) ((b[1] - mny) / ey) + 1;
        long iz = (long) ((b[2] - mnz) / ez) + 1;
        cx[i] = ix; cy[i] = iy; cz[i] = iz;
        long c = (iz * ny + iy) * nx + ix;
        next[i] = head[c];
        head[c] = i;
    }

    /*
     * Per-i collector, then an insertion sort.
     *
     * The grid walk visits neighbours in cell order, not in j order, so the j's
     * found for one i come out shuffled. Brute force emits them ascending. That
     * difference is invisible if you compare the pair *set*, and it is exactly
     * the kind of thing a "same results" claim quietly papers over: a caller
     * that applies results in order gets a different program.
     *
     * So the j's for one i are collected into a scratch array and sorted before
     * being written out. Neighbourhood lists are short (single digits in a
     * realistic pen), so insertion sort is the right tool: no allocation, no
     * call, and the cost is dominated by the pair test anyway.
     *
     * The first run of this benchmark reported identical=false on every size
     * for precisely this reason. The pair counts matched; the order did not.
     */
    long w = 0, tests = 0;
    long *hits = malloc(sizeof(long) * (size_t) 64);
    long hits_cap = 64;

    for (long i = 0; i < n; i++) {
        const double *a = f + i * FPB;
        long ix = cx[i], iy = cy[i], iz = cz[i];
        long nh = 0;
        /* Only the 27-cell neighbourhood, and only j > i, so every pair is
         * visited exactly once: the "seen" bitmask problem disappears. */
        for (long dz = -1; dz <= 1; dz++) {
            for (long dy = -1; dy <= 1; dy++) {
                for (long dx = -1; dx <= 1; dx++) {
                    long px = ix + dx, py = iy + dy, pz = iz + dz;
                    if (px < 0 || py < 0 || pz < 0) continue;
                    if (px >= nx || py >= ny || pz >= nz) continue;
                    for (long j = head[(pz * ny + py) * nx + px]; j >= 0; j = next[j]) {
                        if (j <= i) continue;
                        tests++;
                        const double *b = f + j * FPB;
                        if (a[0] < b[3] && a[3] > b[0] &&
                            a[1] < b[4] && a[4] > b[1] &&
                            a[2] < b[5] && a[5] > b[2]) {
                            if (nh == hits_cap) {
                                hits_cap *= 2;
                                hits = realloc(hits, sizeof(long) * (size_t) hits_cap);
                            }
                            hits[nh++] = j;
                        }
                    }
                }
            }
        }
        /* Insertion sort, ascending, so the output matches brute force byte for
         * byte and the ordering claim is a fact rather than a hope. */
        for (long x = 1; x < nh; x++) {
            long key = hits[x];
            long y = x - 1;
            while (y >= 0 && hits[y] > key) {
                hits[y + 1] = hits[y];
                y--;
            }
            hits[y + 1] = key;
        }
        for (long x = 0; x < nh; x++) {
            if (w + 2 > cap) {
                free(hits);
                free(head); free(next); free(cx); free(cy); free(cz);
                return -2;
            }
            out[w++] = (int) i;
            out[w++] = (int) hits[x];
        }
    }
    free(hits);

    free(head); free(next); free(cx); free(cy); free(cz);
    *pair_tests_out = tests;
    return w / 2;
}

static uint32_t rng_state = 0x9E3779B9u;
static uint32_t rng_next(void) {
    uint32_t x = rng_state;
    x ^= x << 13; x ^= x >> 17; x ^= x << 5;
    rng_state = x;
    return x;
}

static void make_boxes(double *flat, long n, double spacing) {
    long side = 1;
    while (side * side * side < n) side++;
    for (long i = 0; i < n; i++) {
        double x = (double) (i % side) * spacing;
        double z = (double) ((i / side) % side) * spacing;
        double y = (double) (i / (side * side)) * spacing;
        double *b = flat + i * FPB;
        b[0] = x; b[1] = y; b[2] = z;
        b[3] = x + 0.6; b[4] = y + 1.8; b[5] = z + 0.6;
    }
}

int main(void) {
    const long sizes[] = {64, 256, 1024, 4096};
    const int ns = (int) (sizeof(sizes) / sizeof(sizes[0]));
    const int reps = 101;
    const long cap = 1 << 23;
    double spacing = 0.5;

    int *pb = malloc(sizeof(int) * (size_t) cap);
    int *ph = malloc(sizeof(int) * (size_t) cap);
    double *tb = malloc(sizeof(double) * (size_t) reps);
    double *th = malloc(sizeof(double) * (size_t) reps);

    printf("{\n  \"kernel\": \"entity-pairs: brute force vs per-axis spatial hash\",\n");
    printf("  \"note\": \"native vs native, same compiler, same flags. NOT a Java comparison.\",\n");
    printf("  \"spacing\": %.2f,\n  \"reps\": %d,\n  \"runs\": [\n", spacing, reps);

    for (int s = 0; s < ns; s++) {
        long n = sizes[s];
        double *flat = malloc(sizeof(double) * (size_t) n * FPB);
        make_boxes(flat, n, spacing);

        long nb = brute(flat, n, pb, cap);
        long ph_tests = 0;
        long nh = hashed(flat, n, ph, cap, &ph_tests);
        int identical = (nb == nh) &&
            (nb == 0 || memcmp(pb, ph, sizeof(int) * (size_t) (nb * 2)) == 0);

        for (int r = 0; r < reps; r++) {
            double t0 = now_ns();
            brute(flat, n, pb, cap);
            tb[r] = now_ns() - t0;
        }
        for (int r = 0; r < reps; r++) {
            double t0 = now_ns();
            long dummy;
            hashed(flat, n, ph, cap, &dummy);
            th[r] = now_ns() - t0;
        }
        qsort(tb, (size_t) reps, sizeof(double), cmp_double);
        qsort(th, (size_t) reps, sizeof(double), cmp_double);
        double mb = tb[reps / 2], mh = th[reps / 2];
        long brute_tests = n * (n - 1) / 2;

        printf("    {\"n\": %ld, \"pairs\": %ld, \"identical\": %s, "
               "\"brute_tests\": %ld, \"hash_tests\": %ld, "
               "\"test_reduction_pct\": %.2f, "
               "\"brute_median_ns\": %.0f, \"hash_median_ns\": %.0f, "
               "\"speedup\": %.2f}%s\n",
               n, nb, identical ? "true" : "false",
               brute_tests, ph_tests,
               100.0 * (1.0 - (double) ph_tests / (double) brute_tests),
               mb, mh, mb / mh, s + 1 < ns ? "," : "");

        free(flat);
    }
    printf("  ]\n}\n");

    free(pb); free(ph); free(tb); free(th);
    return 0;
}
