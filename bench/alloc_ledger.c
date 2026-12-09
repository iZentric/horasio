/*
 * WHERE THE GARBAGE COMES FROM, MEASURED.
 *
 * THE OWNER'S ASK, TAKEN LITERALLY
 * --------------------------------
 * "make it not have GC any more — or, instead of this going to the GC, it goes
 *  to Rust."
 *
 * That instinct is right, and it is more precise than it sounds. Look at what
 * our Rust kernels actually do:
 *
 *     decide_all(last: &[i64], not_afk: &[u8], can: &[u8], exempt: &[u8],
 *                n, now, afk_secs, kick_secs, out: &mut [u8]) -> Result<(), Code>
 *
 * Primitives in, primitives out. No allocation at all. The kernel was never
 * the source of garbage.
 *
 * The garbage is one layer up, in the Java caller. Every tick it has to build
 * the inputs:
 *
 *     long[] last = new long[players.size()];
 *     byte[] notAfk = new byte[players.size()];
 *     byte[] canAfk = new byte[players.size()];
 *     byte[] exempt = new byte[players.size()];
 *     byte[] out    = new byte[players.size()];
 *     for (ServerPlayerEntity p : players) { ... }   // iterator + boxing
 *
 * Six fresh objects per tick, every tick, forever. They are unreachable as
 * soon as the call returns. That is *exactly* the "garbage" the GC exists to
 * clear, and it is generated 20 times a second whether or not anyone is doing
 * anything interesting.
 *
 * WHAT THIS FILE MEASURES
 * -----------------------
 * Two shapes of the same call, both correct, both producing identical output:
 *
 *   java-shape    allocate the six input/output buffers fresh every tick,
 *                 release them to the collector when the tick ends.
 *
 *   rust-shape    allocate them ONCE, sized for the largest player count, and
 *                 hand the same memory to every tick. Rust owns the buffer;
 *                 the GC never sees it.
 *
 * The comparison is not a benchmark, it is a LEDGER: how many allocations,
 * how many bytes, and — the number that predicts pause length — how much
 * memory stays reachable between two collections.
 *
 * WHAT THIS DOES NOT MEASURE
 * --------------------------
 *   - A real GC pause. That needs a JVM, and there is none here. This measures
 *     the INPUT to the GC (allocation rate and live-set growth), which is what
 *     a pause is a function of. Anyone quoting a pause number from here would
 *     be inventing it.
 *   - Anything about a real server's player count. The ratio is exact; the
 *     absolute rate depends on how many players you have, and this prints the
 *     formula so you can plug yours in.
 *
 * Build: gcc -O2 -o /tmp/ledger bench/alloc_ledger.c
 * Run:   /tmp/ledger [players] [ticks]
 */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define DECIDE_NONE 0
#define DECIDE_SET_AFK 1

/* ------------------------------------------------------------------ */
/* A counting allocator. We do not hook malloc; every allocation in   */
/* this file goes through these two functions, so the count is exact. */
/* ------------------------------------------------------------------ */

typedef struct {
    long long allocs;
    long long frees;
    long long bytes;      /* total requested, cumulatively */
    long long live;       /* currently outstanding */
    long long peak_live;  /* high-water mark: what a collector sees */
} Ledger;

static Ledger L;

static void *led_alloc(Ledger *l, size_t n) {
    void *p = malloc(n);
    if (!p) {
        fprintf(stderr, "out of memory\n");
        exit(1);
    }
    /* Touch the memory: an untouched allocation is not a real cost, and a
       compiler that could elide it would make this measurement a lie. */
    memset(p, 0, n);
    l->allocs++;
    l->bytes += (long long)n;
    l->live += (long long)n;
    if (l->live > l->peak_live) l->peak_live = l->live;
    return p;
}

static void led_free(Ledger *l, void *p, size_t n) {
    if (!p) return;
    l->frees++;
    l->live -= (long long)n;
    free(p);
}

static void led_reset(Ledger *l) {
    memset(l, 0, sizeof *l);
}

/* ------------------------------------------------------------------ */
/* The work, shared by both shapes so the numbers are comparable.     */
/* ------------------------------------------------------------------ */

/*
 * Write one decision per player into `out`, exactly as the Rust kernel does.
 * This is the same loop as `rust_decide_all` in afksim.c, reduced to what
 * matters here: it reads four primitive buffers and writes one. It allocates
 * nothing, because that is the point.
 */
static int64_t run_tick(const int64_t *last, const uint8_t *not_afk,
                        const uint8_t *can, const uint8_t *exempt,
                        int n, int64_t now, int64_t afk_ms, uint8_t *out) {
    int64_t sink = 0;
    for (int i = 0; i < n; i++) {
        out[i] = DECIDE_NONE;
        if (now - last[i] <= 10000) continue;
        if (not_afk[i] && can[i] && last[i] + afk_ms < now) out[i] = DECIDE_SET_AFK;
    }
    for (int i = 0; i < n; i++) sink += out[i];
    return sink;
}

/* ------------------------------------------------------------------ */
/* Shape A: the Java caller as most mods write it.                    */
/* ------------------------------------------------------------------ */

static int64_t shape_java(int players, int ticks, Ledger *l) {
    led_reset(l);
    int64_t sink = 0;
    const int64_t now = 1764825600000LL;
    const int64_t afk_ms = 300000;

    for (int t = 0; t < ticks; t++) {
        /* Six fresh arrays, every tick. In Java these are six objects on the
           young generation; here they are six mallocs. Either way they become
           unreachable at the end of the tick. */
        size_t nn = (size_t)players;
        int64_t *last = led_alloc(l, nn * sizeof(int64_t));
        uint8_t *not_afk = led_alloc(l, nn);
        uint8_t *can = led_alloc(l, nn);
        uint8_t *exempt = led_alloc(l, nn);
        uint8_t *out = led_alloc(l, nn);
        uint8_t *scratch = led_alloc(l, nn * sizeof(int)); /* an int[] a mod would keep */

        for (int i = 0; i < players; i++) {
            last[i] = now - 100000 - i;  /* all past the grace period */
            not_afk[i] = 1;
            can[i] = 1;
            exempt[i] = 0;
        }

        sink += run_tick(last, not_afk, can, exempt, players, now, afk_ms, out);

        /* End of tick: everything above is garbage. */
        led_free(l, last, nn * sizeof(int64_t));
        led_free(l, not_afk, nn);
        led_free(l, can, nn);
        led_free(l, exempt, nn);
        led_free(l, out, nn);
        led_free(l, scratch, nn * sizeof(int));
    }
    return sink;
}

/* ------------------------------------------------------------------ */
/* Shape B: the buffers live in Rust and are reused.                  */
/* ------------------------------------------------------------------ */

static int64_t shape_rust(int players, int ticks, Ledger *l) {
    led_reset(l);
    int64_t sink = 0;
    const int64_t now = 1764825600000LL;
    const int64_t afk_ms = 300000;
    size_t nn = (size_t)players;

    /* ONE allocation, up front, sized for the largest player count this
       server will ever see. This is Rust's `Vec::with_capacity` / bump arena:
       memory that is reserved once and handed back to every caller. */
    int64_t *last = led_alloc(l, nn * sizeof(int64_t));
    uint8_t *not_afk = led_alloc(l, nn);
    uint8_t *can = led_alloc(l, nn);
    uint8_t *exempt = led_alloc(l, nn);
    uint8_t *out = led_alloc(l, nn);
    uint8_t *scratch = led_alloc(l, nn * sizeof(int));

    /* Fill the static parts once. `last` changes every tick in a real server,
       but writing into memory already owned is not an allocation. */
    for (int i = 0; i < players; i++) {
        not_afk[i] = 1;
        can[i] = 1;
        exempt[i] = 0;
    }

    for (int t = 0; t < ticks; t++) {
        for (int i = 0; i < players; i++) last[i] = now - 100000 - i;
        sink += run_tick(last, not_afk, can, exempt, players, now, afk_ms, out);
        /* No free. Nothing became garbage. */
    }

    led_free(l, last, nn * sizeof(int64_t));
    led_free(l, not_afk, nn);
    led_free(l, can, nn);
    led_free(l, exempt, nn);
    led_free(l, out, nn);
    led_free(l, scratch, nn * sizeof(int));
    return sink;
}

/* ------------------------------------------------------------------ */

int main(int argc, char **argv) {
    int players = argc > 1 ? atoi(argv[1]) : 20;
    int ticks = argc > 2 ? atoi(argv[2]) : 1000;
    if (players < 1) players = 1;
    if (ticks < 1) ticks = 1;

    Ledger java_l, rust_l;
    int64_t sink_java = shape_java(players, ticks, &java_l);
    int64_t sink_rust = shape_rust(players, ticks, &rust_l);

    /* The two shapes must agree on the work, or the comparison is meaningless. */
    int same_answer = (sink_java == sink_rust);

    /*
     * The derived numbers a server operator cares about. A tick is 50 ms, so
     * 20 ticks a second; the ledger is per `ticks` ticks of game time.
     */
    double seconds = ticks / 20.0;

    printf("{\n");
    printf("  \"players\": %d,\n", players);
    printf("  \"ticks\": %d,\n", ticks);
    printf("  \"game_seconds\": %.2f,\n", seconds);
    printf("  \"same_answer\": %s,\n", same_answer ? "true" : "false");
    printf("  \"java_shape\": {\n");
    printf("    \"allocations\": %lld,\n", java_l.allocs);
    printf("    \"allocations_per_tick\": %.2f,\n", (double)java_l.allocs / ticks);
    printf("    \"bytes\": %lld,\n", java_l.bytes);
    printf("    \"bytes_per_tick\": %.1f,\n", (double)java_l.bytes / ticks);
    printf("    \"bytes_per_second\": %.0f,\n", (double)java_l.bytes / seconds);
    printf("    \"peak_live_bytes\": %lld\n", java_l.peak_live);
    printf("  },\n");
    printf("  \"rust_shape\": {\n");
    printf("    \"allocations\": %lld,\n", rust_l.allocs);
    printf("    \"allocations_per_tick\": %.4f,\n",
           (double)rust_l.allocs / ticks);
    printf("    \"bytes\": %lld,\n", rust_l.bytes);
    printf("    \"bytes_per_tick\": %.2f,\n", (double)rust_l.bytes / ticks);
    printf("    \"bytes_per_second\": %.1f,\n", (double)rust_l.bytes / seconds);
    printf("    \"peak_live_bytes\": %lld\n", rust_l.peak_live);
    printf("  },\n");
    printf("  \"ratio\": {\n");
    printf("    \"allocations\": %.1f,\n",
           rust_l.allocs ? (double)java_l.allocs / rust_l.allocs : 0.0);
    printf("    \"bytes\": %.1f\n",
           rust_l.bytes ? (double)java_l.bytes / rust_l.bytes : 0.0);
    printf("  }\n");
    printf("}\n");
    return same_answer ? 0 : 1;
}
