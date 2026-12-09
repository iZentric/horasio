/*
 * net_stage, transliterated to C, next to the Java it replaces.
 *
 * `bench/netstagesim.c` is the harness: golden vectors, ledger counts, the
 * comparison against "a fresh buffer per packet". This file is the part an
 * embedder vendors — the sink alone, no main(), no JSON, no malloc in the
 * hot path after init.
 *
 * WHY THIS SHAPE AND NOT byte[]: a packet buffer that is created per tick is
 * garbage the moment it is queued. One buffer per connection, cleared at the
 * start of each tick, is the same bytes written to the same address. The GC
 * has nothing to collect because nothing was created.
 *
 * THE FRAMING IS THE CONTRACT. 4-byte little-endian length, payload, one
 * trailing sum byte. `PacketSink.stage` in lib.rs, `sink_stage` here and the
 * Java reader must agree byte for byte or clients get a corrupt stream that
 * fails minutes later, somewhere else. Refusal writes nothing, so a caller
 * that ignored STAGE_ERR_TOO_BIG leaves the previous frames intact.
 *
 * WHAT AN EMBEDDER MUST DO:
 *   1. call net_sink_init() once at connect time with the largest packet the
 *      connection will ever stage;
 *   2. call net_sink_begin_tick() at the top of every tick;
 *   3. call net_sink_stage() per packet and check the return value;
 *   4. read net_sink_bytes() once, at the end of the tick, and write it to the
 *      socket. The buffer is reused, so it must be consumed before the next
 *      begin_tick.
 *
 * WHAT IS NOT HERE: compression, encryption, packet ordering across channels.
 * Those stay in Java. This is only the buffer discipline.
 *
 * Mirrored verbatim at `compat/kernels/net_stage.c`; `scripts/sync-kernels.sh`
 * copies it and `bench/verify_kernels_c.py` fails on any byte difference.
 *
 * Build: gcc -O2 -c compat/kernels/net_stage.c -o /tmp/net_stage.o
 */

#include <stdint.h>
#include <string.h>

#define NET_OK 0
#define NET_ERR_TOO_BIG -1
#define NET_ERR_NULL -2

/* The header is 4 bytes and the trailer is 1. Named so callers stop doing 5. */
#define NET_FRAME_OVERHEAD 5

typedef struct {
    uint8_t *buf;
    int cap;
    int written;
    uint32_t packets_this_tick;
    uint64_t packets_total;
} NetSink;

/*
 * Init. The caller owns `storage` and must keep it alive for the whole
 * connection. `cap` is the most this sink will ever hold in one tick; a stage
 * that does not fit is refused rather than growing, because growing is the
 * allocation this whole kernel exists to remove.
 */
void net_sink_init(NetSink *s, uint8_t *storage, int cap) {
    memset(s, 0, sizeof *s);
    s->buf = storage;
    s->cap = cap;
}

/* Keep the allocation, reset the cursor. Never frees, never allocates. */
void net_sink_begin_tick(NetSink *s) {
    s->written = 0;
    s->packets_this_tick = 0;
}

/*
 * Stage one packet: length, payload, sum. All-or-nothing — on refusal `buf` and
 * the counters are untouched, so a caller that ignores the error sends the
 * frame before it, not a half-written one.
 */
int net_sink_stage(NetSink *s, const uint8_t *payload, int payload_len) {
    if (payload_len < 0 || (payload == NULL && payload_len != 0)) return NET_ERR_NULL;

    int need = NET_FRAME_OVERHEAD + payload_len;
    if (s->written + need > s->cap) return NET_ERR_TOO_BIG;

    int at = s->written;
    uint32_t len = (uint32_t)payload_len;
    s->buf[at + 0] = (uint8_t)(len & 0xFF);
    s->buf[at + 1] = (uint8_t)((len >> 8) & 0xFF);
    s->buf[at + 2] = (uint8_t)((len >> 16) & 0xFF);
    s->buf[at + 3] = (uint8_t)((len >> 24) & 0xFF);

    uint8_t sum = 0;
    for (int i = 0; i < payload_len; i++) {
        s->buf[at + 4 + i] = payload[i];
        sum = (uint8_t)(sum + payload[i]);
    }
    s->buf[at + 4 + payload_len] = sum;

    s->written += need;
    s->packets_this_tick++;
    s->packets_total++;
    /* NET_OK, matching net_sink_len() as the source of truth for "how much".
     *
     * The Rust side had this wrong in a way worth writing down: PacketSink's
     * stage() returns the OFFSET it wrote at, and the JNI wrapper forwarded
     * that as if it were the total. Offset 0 for the first packet of every
     * tick, so every caller read the first packet as "nothing staged". It
     * reached a real server: "sinkStage a scris 0 din 4". Bytes correct, one
     * number wrong.
     *
     * Here the two are separate functions on purpose: this one says whether
     * the frame fitted, net_sink_len() says how much is in the buffer. A
     * single return value has to pick one meaning, and picking it wrongly is
     * silent. */
    return NET_OK;
}

const uint8_t *net_sink_bytes(const NetSink *s) { return s->buf; }
int net_sink_len(const NetSink *s) { return s->written; }
int net_sink_capacity(const NetSink *s) { return s->cap; }
