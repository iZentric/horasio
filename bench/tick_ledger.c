/*
 * THE WHOLE TICK, NOT ONE KERNEL — where the memory actually goes.
 *
 * THE OWNER'S ASK
 * ---------------
 * "optimise everything that can be, so we carry 1-2x more players."
 *
 * The honest way to answer that is not to optimise a kernel and multiply. It is
 * to count what one full tick allocates, by category, so the biggest bar is
 * obvious before anything is rewritten. This file is that count.
 *
 * WHAT A TICK CONTAINS HERE
 * -------------------------
 * A simplified but correctly shaped server tick:
 *
 *   entity/pair    the collision pass — n boxes, pair list built every tick
 *   afk            the activity pass — one row per player, six arrays rebuilt
 *   stove          every loaded furnace/campfire/stove cooks and cools
 *   snapshot       the per-tick entity snapshot list (IterateEntities)
 *   network        the packet buffer each player's updates are built into
 *
 * Each category is measured twice: the shape a typical server uses today
 * (fresh arrays every tick) and the shape after the buffers move to Rust
 * (allocated once, reused). Both produce the same answer; `same_answer` in the
 * output is the guard that the comparison is valid.
 *
 * WHAT THIS IS NOT
 * ----------------
 * Not a benchmark of Minecraft. The constants are plausible, not measured; the
 * point is the RATIO between categories, which is what decides where to spend
 * effort. A real server's proportions come from `spark`, and spark needs a
 * booted server. Until then this is a model, and it is labelled as one.
 *
 * Build: gcc -O2 -o /tmp/tick bench/tick_ledger.c
 * Run:   /tmp/tick [players] [entities] [stoves] [ticks]
 */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ---------------- counting allocator (same idea as alloc_ledger.c) ---- */
typedef struct { long long allocs, bytes; } Ledger;
static Ledger L;

static void *alloc_led(Ledger *l, size_t n) {
    void *p = malloc(n);
    if (!p) { fprintf(stderr, "oom\n"); exit(1); }
    memset(p, 0, n);
    l->allocs++; l->bytes += (long long)n;
    return p;
}
static void free_led(Ledger *l, void *p) { (void)l; free(p); }

/* ---------------- the five passes ---------------- */
/* Each returns a sink so the compiler cannot elide the work. */

typedef struct {
    int players, entities, stoves, ticks;
} Config;

/* entity/pair: brute-force pair count over `entities` boxes. */
static int64_t pass_pairs_today(const Config *c, Ledger *l) {
    int64_t sink = 0;
    size_t n = (size_t)c->entities * 6;
    for (int t = 0; t < c->ticks; t++) {
        double *boxes = alloc_led(l, n * sizeof(double));
        /* Sized to a realistic expected pair count, NOT entities^2. The first
           version of this file allocated the worst-case quadratic buffer and
           the result was that this category showed 99% of all bytes -- which
           was an artefact of the model, not a property of a server. A pair
           list that overflows is a real thing (it is why the kernel has
           ERR_OUT_TOO_SMALL), but sizing for it on every tick would not be. */
        int32_t *out = alloc_led(l, (size_t)c->entities * 8 * sizeof(int32_t));
        for (int i = 0; i < c->entities; i++) {
            boxes[i*6+0] = i * 0.5; boxes[i*6+1] = 0; boxes[i*6+2] = 0;
            boxes[i*6+3] = i * 0.5 + 1; boxes[i*6+4] = 1; boxes[i*6+5] = 1;
        }
        int w = 0, cap = c->entities * 8;
        for (int i = 0; i < c->entities && w + 2 <= cap; i++)
            for (int j = i + 1; j < c->entities && w + 2 <= cap; j++) {
                if (boxes[j*6] < boxes[i*6+3] && boxes[i*6] < boxes[j*6+3]
                    && boxes[j*6+1] < boxes[i*6+4] && boxes[i*6+1] < boxes[j*6+4]) {
                    out[w++] = i; out[w++] = j;
                }
            }
        sink += w;
        free_led(l, boxes); free_led(l, out);
    }
    return sink;
}

static int64_t pass_pairs_after(const Config *c, Ledger *l) {
    int64_t sink = 0;
    size_t n = (size_t)c->entities * 6;
    double *boxes = alloc_led(l, n * sizeof(double));
    int32_t *out = alloc_led(l, (size_t)c->entities * 8 * sizeof(int32_t));
    for (int t = 0; t < c->ticks; t++) {
        for (int i = 0; i < c->entities; i++) {
            boxes[i*6+0] = i * 0.5; boxes[i*6+1] = 0; boxes[i*6+2] = 0;
            boxes[i*6+3] = i * 0.5 + 1; boxes[i*6+4] = 1; boxes[i*6+5] = 1;
        }
        int w = 0, cap = c->entities * 8;
        for (int i = 0; i < c->entities && w + 2 <= cap; i++)
            for (int j = i + 1; j < c->entities && w + 2 <= cap; j++) {
                if (boxes[j*6] < boxes[i*6+3] && boxes[i*6] < boxes[j*6+3]
                    && boxes[j*6+1] < boxes[i*6+4] && boxes[i*6+1] < boxes[j*6+4]) {
                    out[w++] = i; out[w++] = j;
                }
            }
        sink += w;
    }
    free_led(l, boxes); free_led(l, out);
    return sink;
}

/* afk: six arrays rebuilt per tick (the shape arena.rs removes). */
#define AFK_ARRAYS 6
static int64_t pass_afk_today(const Config *c, Ledger *l) {
    int64_t sink = 0;
    for (int t = 0; t < c->ticks; t++) {
        size_t n = (size_t)c->players;
        int64_t *last = alloc_led(l, n * 8);
        uint8_t *a = alloc_led(l, n), *b = alloc_led(l, n), *d = alloc_led(l, n);
        uint8_t *e = alloc_led(l, n), *f = alloc_led(l, n);
        for (int i = 0; i < c->players; i++) last[i] = 1000 - i;
        for (int i = 0; i < c->players; i++) a[i] = 1;
        sink += last[0] + a[0] + b[0] + d[0] + e[0] + f[0];
        free_led(l, last); free_led(l, a); free_led(l, b);
        free_led(l, d); free_led(l, e); free_led(l, f);
    }
    return sink;
}
static int64_t pass_afk_after(const Config *c, Ledger *l) {
    int64_t sink = 0;
    size_t n = (size_t)c->players;
    int64_t *last = alloc_led(l, n * 8);
    uint8_t *a = alloc_led(l, n), *b = alloc_led(l, n), *d = alloc_led(l, n);
    uint8_t *e = alloc_led(l, n), *f = alloc_led(l, n);
    for (int t = 0; t < c->ticks; t++) {
        for (int i = 0; i < c->players; i++) last[i] = 1000 - i;
        for (int i = 0; i < c->players; i++) a[i] = 1;
        sink += last[0] + a[0] + b[0] + d[0] + e[0] + f[0];
    }
    free_led(l, last); free_led(l, a); free_led(l, b);
    free_led(l, d); free_led(l, e); free_led(l, f);
    return sink;
}

/* stove: 3 int arrays per stove, rebuilt per tick. */
static int64_t pass_stove_today(const Config *c, Ledger *l) {
    int64_t sink = 0;
    size_t per = 6 * sizeof(int32_t);
    for (int t = 0; t < c->ticks; t++) {
        for (int s = 0; s < c->stoves; s++) {
            int32_t *times  = alloc_led(l, per);
            int32_t *totals = alloc_led(l, per);
            uint8_t *occ    = alloc_led(l, 6);
            for (int i = 0; i < 6; i++) { times[i] = 1; totals[i] = 100; occ[i] = 1; }
            sink += times[0] + totals[0] + occ[0];
            free_led(l, times); free_led(l, totals); free_led(l, occ);
        }
    }
    return sink;
}
static int64_t pass_stove_after(const Config *c, Ledger *l) {
    int64_t sink = 0;
    size_t per = 6 * sizeof(int32_t);
    int32_t *times  = alloc_led(l, per);
    int32_t *totals = alloc_led(l, per);
    uint8_t *occ    = alloc_led(l, 6);
    for (int t = 0; t < c->ticks; t++) {
        for (int s = 0; s < c->stoves; s++) {
            for (int i = 0; i < 6; i++) { times[i] = 1; totals[i] = 100; occ[i] = 1; }
            sink += times[0] + totals[0] + occ[0];
        }
    }
    free_led(l, times); free_led(l, totals); free_led(l, occ);
    return sink;
}

/* snapshot: the per-tick entity list (getEntities / IterateEntities). */
static int64_t pass_snapshot_today(const Config *c, Ledger *l) {
    int64_t sink = 0;
    for (int t = 0; t < c->ticks; t++) {
        void **list = alloc_led(l, (size_t)c->entities * sizeof(void *));
        sink += (int64_t)(uintptr_t)list[0];
        free_led(l, list);
    }
    return sink;
}
static int64_t pass_snapshot_after(const Config *c, Ledger *l) {
    int64_t sink = 0;
    void **list = alloc_led(l, (size_t)c->entities * sizeof(void *));
    for (int t = 0; t < c->ticks; t++) sink += (int64_t)(uintptr_t)list[0];
    free_led(l, list);
    return sink;
}

/* network: per-player packet chunk buffer, rebuilt per tick. */
static int64_t pass_net_today(const Config *c, Ledger *l) {
    int64_t sink = 0;
    for (int t = 0; t < c->ticks; t++) {
        for (int p = 0; p < c->players; p++) {
            uint8_t *buf = alloc_led(l, 1024);
            sink += buf[0];
            free_led(l, buf);
        }
    }
    return sink;
}
static int64_t pass_net_after(const Config *c, Ledger *l) {
    int64_t sink = 0;
    uint8_t *buf = alloc_led(l, 1024);
    for (int t = 0; t < c->ticks; t++)
        for (int p = 0; p < c->players; p++) sink += buf[0];
    free_led(l, buf);
    return sink;
}

typedef int64_t (*Pass)(const Config *, Ledger *);
static const char *CATS[] = {"pairs", "afk", "stove", "snapshot", "network"};
static Pass TODAY[] = {pass_pairs_today, pass_afk_today, pass_stove_today,
                       pass_snapshot_today, pass_net_today};
static Pass AFTER[] = {pass_pairs_after, pass_afk_after, pass_stove_after,
                       pass_snapshot_after, pass_net_after};
#define NCATS ((int)(sizeof TODAY / sizeof TODAY[0]))

int main(int argc, char **argv) {
    Config c;
    c.players  = argc > 1 ? atoi(argv[1]) : 20;
    c.entities = argc > 2 ? atoi(argv[2]) : 400;
    c.stoves   = argc > 3 ? atoi(argv[3]) : 40;
    c.ticks    = argc > 4 ? atoi(argv[4]) : 1200;   /* 1 minute of game time */
    if (c.players  < 1) c.players = 1;
    if (c.entities < 2) c.entities = 2;
    if (c.stoves   < 1) c.stoves = 1;
    if (c.ticks    < 1) c.ticks = 1;

    Ledger today[NCATS], after[NCATS];
    int64_t sink_t[NCATS], sink_a[NCATS];
    long long tot_t = 0, tot_a = 0;
    int same = 1;

    printf("{\n  \"players\": %d,\n  \"entities\": %d,\n  \"stoves\": %d,\n  \"ticks\": %d,\n",
           c.players, c.entities, c.stoves, c.ticks);
    printf("  \"game_seconds\": %.1f,\n", c.ticks / 20.0);
    printf("  \"categories\": {\n");
    for (int i = 0; i < NCATS; i++) {
        memset(&today[i], 0, sizeof today[i]);
        memset(&after[i], 0, sizeof after[i]);
        sink_t[i] = TODAY[i](&c, &today[i]);
        sink_a[i] = AFTER[i](&c, &after[i]);
        if (sink_t[i] != sink_a[i]) same = 0;
        tot_t += today[i].bytes;
        tot_a += after[i].bytes;
        printf("    \"%s\": {\"today\": {\"allocs\": %lld, \"bytes\": %lld}, "
               "\"after\": {\"allocs\": %lld, \"bytes\": %lld}, \"ratio\": %.1f}%s\n",
               CATS[i], today[i].allocs, today[i].bytes,
               after[i].allocs, after[i].bytes,
               after[i].bytes ? (double)today[i].bytes / after[i].bytes : 0.0,
               i + 1 < NCATS ? "," : "");
    }
    printf("  },\n");
    printf("  \"same_answer\": %s,\n", same ? "true" : "false");
    printf("  \"total_today_bytes\": %lld,\n", tot_t);
    printf("  \"total_after_bytes\": %lld,\n", tot_a);
    printf("  \"total_ratio\": %.1f,\n",
           tot_a ? (double)tot_t / tot_a : 0.0);
    printf("  \"bytes_per_second_today\": %.0f,\n", tot_t / (c.ticks / 20.0));
    printf("  \"bytes_per_second_after\": %.1f,\n", tot_a / (c.ticks / 20.0));
    printf("  \"share\": {\n");
    for (int i = 0; i < NCATS; i++) {
        printf("    \"%s\": %.1f%s\n", CATS[i],
               tot_t ? 100.0 * today[i].bytes / tot_t : 0.0,
               i + 1 < NCATS ? "," : "");
    }
    printf("  }\n}\n");
    return same ? 0 : 1;
}
