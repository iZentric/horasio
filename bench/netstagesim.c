/*
 * net_stage, transliterated to C, next to the shape it replaces.
 *
 * Same reason as the other sims: no rustc here, so `native/kernels/net_stage`
 * has never run. This runs the logic.
 *
 * WHAT THIS IS FOR
 * ----------------
 * The whole-tick ledger found that at 300 players the network is 72% of the
 * per-tick memory a server throws away. This file answers the two questions
 * that follow:
 *
 *   1. Is the staging correct?      -> framing, byte for byte, vs the golden
 *                                      vectors and vs the Rust source.
 *   2. Does it actually stop the    -> allocations counted over a long run,
 *      churn?                         in the reuse shape and the rebuild shape.
 *
 * WHAT IT DOES NOT ANSWER
 * -----------------------
 * Milliseconds, and players per core. Those need a booted server with spark.
 * A C file counting mallocs cannot speak about a JVM's pause lengths, and
 * pretending otherwise is the exact thing this project keeps refusing to do.
 *
 * Build: gcc -O2 -o /tmp/netstage bench/netstagesim.c
 * Run:   /tmp/netstage golden
 *        /tmp/netstage ledger <players> <ticks>
 */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* ==================================================================== */
/* rust_*: transliteration of native/kernels/net_stage/src/lib.rs        */
/* ==================================================================== */

#define STAGE_OK 0
#define STAGE_ERR_TOO_BIG -1

/*
 * `PacketSink`. The Rust type owns a Vec; here it owns a fixed buffer the
 * caller passes in, which is the same idea with the ownership shown explicitly.
 *
 * The invariant, and the whole point of the type: `buf` is written to and read
 * from, but `cap` never changes and no memory is requested after init.
 */
typedef struct {
    uint8_t *buf;
    int cap;
    int written;
    uint32_t packets_this_tick;
    uint64_t packets_total;
} Sink;

static void sink_new(Sink *s, uint8_t *storage, int cap) {
    memset(s, 0, sizeof *s);
    s->buf = storage;
    s->cap = cap;
}

/* `begin_tick`: reset the cursor, keep the allocation. */
static void sink_begin_tick(Sink *s) {
    s->written = 0;
    s->packets_this_tick = 0;
}

/*
 * `stage`: 4-byte little-endian length, payload, one trailing sum byte.
 * Returns STAGE_OK or STAGE_ERR_TOO_BIG. A refusal writes nothing.
 */
static int sink_stage(Sink *s, const uint8_t *payload, int payload_len) {
    int need = 4 + payload_len + 1;
    if (s->written + need > s->cap) return STAGE_ERR_TOO_BIG;

    int at = s->written;
    uint32_t len = (uint32_t)payload_len;
    s->buf[at + 0] = (uint8_t)(len & 0xFF);
    s->buf[at + 1] = (uint8_t)((len >> 8) & 0xFF);
    s->buf[at + 2] = (uint8_t)((len >> 16) & 0xFF);
    s->buf[at + 3] = (uint8_t)((len >> 24) & 0xFF);
    for (int i = 0; i < payload_len; i++) s->buf[at + 4 + i] = payload[i];

    uint8_t sum = 0;
    for (int i = 0; i < payload_len; i++) sum = (uint8_t)(sum + payload[i]);
    s->buf[at + 4 + payload_len] = sum;

    s->written += need;
    s->packets_this_tick++;
    s->packets_total++;
    return STAGE_OK;
}

/* ==================================================================== */
/* the shape this replaces: a fresh buffer per packet, per tick          */
/* ==================================================================== */

typedef struct {
    long long allocs;
    long long bytes;
} Ledger;

static uint8_t *alloc_led(Ledger *l, size_t n) {
    uint8_t *p = malloc(n);
    if (!p) { fprintf(stderr, "oom\n"); exit(1); }
    memset(p, 0, n);
    l->allocs++;
    l->bytes += (long long)n;
    return p;
}

/* ==================================================================== */

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "golden";

    if (strcmp(mode, "golden") == 0) {
        /*
         * A fixed set of cases whose exact bytes are pinned. These are the same
         * cases the Rust `#[cfg(test)]` block asserts, so the two
         * implementations cannot drift without one of them failing.
         *
         * `expect_refused` rather than an "ok" flag: a refusal is a SUCCESS
         * here, not an error. The first version of this block reused an `ok`
         * variable for both meanings, so the one_over case reported a mismatch
         * while behaving perfectly.
         */
        typedef struct {
            const char *name;
            int cap;
            const char *payloads[4];
            int lens[4];
            int count;
            int expect_len;
            int expect_refused;
        } Case;

        Case cases[] = {
            {"one_packet",      64, {"\xAA\xBB"}, {2}, 1, 7, 0},
            {"three_packets",  128, {"\x01\x02\x03", "hello", "\x00"},
                                    {3, 5, 1}, 3, 8 + 10 + 6, 0},
            {"empty_payload",   16, {""}, {0}, 1, 5, 0},
            {"exact_fit",       20, {"\x00\x00\x00\x00\x00\x00\x00\x00"
                                     "\x00\x00\x00\x00\x00\x00"}, {15}, 1, 20, 0},
            {"one_over",        20, {"\x00\x00\x00\x00\x00\x00\x00\x00"
                                     "\x00\x00\x00\x00\x00\x00\x00"}, {16}, 1, 0, 1},
        };
        int ncases = (int)(sizeof cases / sizeof cases[0]);

        printf("{\"cases\":[");
        for (int c = 0; c < ncases; c++) {
            /* Zeroed on purpose. The first version left this stack array
               uninitialised, so a mutation that dropped the checksum byte
               passed whenever the garbage underneath happened to match. A
               test whose result depends on uninitialised memory is not a
               test. */
            uint8_t storage[256];
            memset(storage, 0, sizeof storage);
            Sink s;
            sink_new(&s, storage, cases[c].cap);
            sink_begin_tick(&s);
            int refused = 0;
            for (int k = 0; k < cases[c].count; k++) {
                int rc = sink_stage(&s, (const uint8_t *)cases[c].payloads[k],
                                    cases[c].lens[k]);
                if (rc == STAGE_ERR_TOO_BIG) { refused = 1; break; }
            }
            int got = refused ? 0 : s.written;
            int pass = (got == cases[c].expect_len)
                    && (refused == cases[c].expect_refused);

            printf("%s{\"name\":\"%s\",\"bytes\":%d,\"expected\":%d,"
                   "\"refused\":\"%s\",\"match\":\"%s\"}",
                   c ? "," : "",
                   cases[c].name, got, cases[c].expect_len,
                   refused ? "true" : "false",
                   pass ? "true" : "false");

            /* The framing itself, byte for byte, not just its length. */
            if (c == 0 && !refused) {
                printf(",{\"name\":\"one_packet_bytes\",\"hex\":\"");
                for (int i = 0; i < s.written; i++) printf("%02x", s.buf[i]);
                int ok = s.written == 7
                      && s.buf[0] == 2 && s.buf[1] == 0 && s.buf[2] == 0
                      && s.buf[3] == 0 && s.buf[4] == 0xAA && s.buf[5] == 0xBB
                      && s.buf[6] == (uint8_t)(0xAA + 0xBB);
                printf("\",\"match\":\"%s\"}", ok ? "true" : "false");
            }
        }
        printf("]}\n");
        return 0;
    }

    /* ledger: how many allocations, in each shape, for N players over T ticks */
    int players = argc > 2 ? atoi(argv[2]) : 20;
    int ticks   = argc > 3 ? atoi(argv[3]) : 1200;
    if (players < 1) players = 1;
    if (ticks < 1) ticks = 1;

    enum { PKT_PER_PLAYER = 3, PKT_BYTES = 64 };

    /* ---- shape A: a fresh buffer per packet, per tick ----------------- */
    Ledger today = {0, 0};
    for (int t = 0; t < ticks; t++) {
        for (int p = 0; p < players; p++) {
            for (int k = 0; k < PKT_PER_PLAYER; k++) {
                uint8_t *buf = alloc_led(&today, PKT_BYTES);
                Sink one;
                /* the buffer is used as that packet's sink, then dropped */
                sink_new(&one, buf, PKT_BYTES);
                sink_begin_tick(&one);
                uint8_t payload[8] = {1, 2, 3, 4, 5, 6, 7, 8};
                sink_stage(&one, payload, 8);
                free(buf);
            }
        }
    }

    /* ---- shape B: one buffer per player, allocated once --------------- */
    Ledger after = {0, 0};
    Sink *sinks = (Sink *)alloc_led(&after, sizeof(Sink) * (size_t)players);
    uint8_t *stor = alloc_led(&after, (size_t)players * PKT_BYTES);
    uint8_t payload[8] = {1, 2, 3, 4, 5, 6, 7, 8};
    uint64_t staged_packets = 0;
    for (int p = 0; p < players; p++)
        sink_new(&sinks[p], stor + (size_t)p * PKT_BYTES, PKT_BYTES);
    for (int t = 0; t < ticks; t++) {
        for (int p = 0; p < players; p++) {
            sink_begin_tick(&sinks[p]);
            for (int k = 0; k < PKT_PER_PLAYER; k++) sink_stage(&sinks[p], payload, 8);
            staged_packets += sinks[p].packets_this_tick;
        }
    }
    free(sinks);
    free(stor);

    printf("{\n");
    printf("  \"players\": %d,\n  \"ticks\": %d,\n", players, ticks);
    printf("  \"game_seconds\": %.1f,\n", ticks / 20.0);
    printf("  \"packets_staged\": %llu,\n", (unsigned long long)staged_packets);
    printf("  \"today\": {\"allocs\": %lld, \"bytes\": %lld},\n",
           today.allocs, today.bytes);
    printf("  \"after\": {\"allocs\": %lld, \"bytes\": %lld},\n",
           after.allocs, after.bytes);
    printf("  \"today_bytes_per_second\": %.0f,\n",
           today.bytes / (ticks / 20.0));
    printf("  \"after_bytes_per_second\": %.1f,\n",
           after.bytes / (ticks / 20.0));
    printf("  \"ratio\": %.1f\n", after.bytes ? (double)today.bytes / after.bytes : 0.0);
    printf("}\n");
    return 0;
}
