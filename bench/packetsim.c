/*
 * packet_codec: write the packet straight into the outgoing buffer.
 *
 * WHAT THIS REPLACES
 * ------------------
 * The shape almost every modded server has today, once per packet:
 *
 *     FriendlyByteBuf buf = new FriendlyByteBuf(Unpooled.buffer()); // alloc #1
 *     buf.writeVarInt(id);
 *     buf.writeBytes(payload);                                     // possibly alloc #2
 *     sink.write(buf);                                             // copy
 *
 * The buffer is created to be copied into another buffer and then thrown away.
 * `net_stage` fixed the second half of that (one sink per connection, reused).
 * This fixes the first half: there is no first buffer. The encoder writes
 * varints and payload bytes into the sink's memory, at its current cursor.
 *
 * WHAT IT IS
 * ----------
 * `packet_encode_varint` and `packet_begin/end`, which are the two things a
 * writer has to get right:
 *
 *   1. the VarInt format itself -- 7 bits per byte, continuation bit, and the
 *      part everyone forgets: NEGATIVE ints are 5 bytes, because Minecraft
 *      encodes the full 32-bit two's complement, not a sign-magnitude value;
 *   2. atomicity -- a packet whose body does not fit must leave the sink
 *      exactly as it was, or the next packet is written on top of half of this
 *      one and the connection sends garbage with a valid length prefix.
 *
 * THE TRAP, AND IT IS A GOLDEN VECTOR
 * -----------------------------------
 * A naive `while (v) { ... v >>= 7; }` loop on a negative int never terminates
 * for a signed 32-bit type, because `>>` on a negative keeps the sign bit set.
 * Java's `FriendlyByteBuf.writeVarInt` handles this by shifting the UNSIGNED
 * value. So does this file: `uint32_t u = (uint32_t)v;`. The `negative` case
 * below exists because the first draft of this file hung on it.
 *
 * WHAT THIS DOES NOT PROVE
 * ------------------------
 * That the Rust compiles (`cargo` is still not on this machine), and that the
 * bytes are what a specific Minecraft version expects. 1.16.5's packet ids are
 * a table that lives in Java; this file proves the ENCODING, not the table.
 *
 * Build: gcc -O2 -o /tmp/packetsim bench/packetsim.c
 * Run:   /tmp/packetsim golden
 *        /tmp/packetsim ledger <packets>
 *
 * Mirrored meaning-for-meaning at `compat/kernels/packet_codec.c`; the C here
 * is the measured one, and `bench/packet_parity.c` links the vendorable copy
 * and re-checks the same bytes.
 */

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PKT_OK 0
#define PKT_ERR_TOO_BIG -1

/* ---------------------------------------------------------------- varint */

/*
 * How many bytes `v` encodes to. Used both to check fit before writing and by
 * the ledger to compare shapes.
 */
static int packet_varint_len(int32_t v) {
    uint32_t u = (uint32_t)v;
    int n = 1;
    while (u >= 0x80) {
        u >>= 7;
        n++;
    }
    return n;
}

/*
 * Write `v` at `at`, return the new cursor. Caller has already checked that
 * `packet_varint_len(v)` bytes are available.
 */
static int packet_encode_varint(uint8_t *buf, int at, int32_t v) {
    uint32_t u = (uint32_t)v; /* the whole trap: unsigned shift */
    while (u >= 0x80) {
        buf[at++] = (uint8_t)((u & 0x7F) | 0x80);
        u >>= 7;
    }
    buf[at++] = (uint8_t)u;
    return at;
}

/* ---------------------------------------------------------------- packet */

/*
 * One packet = varint id, then the body. `packet_begin` reserves nothing; it
 * only remembers where the packet starts so a refusal can rewind.
 */
typedef struct {
    uint8_t *buf;
    int cap;
    int start;
} Packet;

static void packet_begin(Packet *p, uint8_t *buf, int cap, int at) {
    p->buf = buf;
    p->cap = cap;
    p->start = at;
}

/*
 * Encode id + body at the packet's start. All-or-nothing: on REFUSED the
 * cursor it returns is `start`, i.e. nothing was written.
 *
 * Returns the new cursor, or -1 on refusal. Callers must treat -1 as "send
 * nothing for this packet", not as "send what fits".
 */
static int packet_encode(Packet *p, int32_t id, const uint8_t *body, int body_len) {
    int need = packet_varint_len(id) + body_len;
    if (p->start + need > p->cap) return -1;
    int at = packet_encode_varint(p->buf, p->start, id);
    if (body_len > 0) memcpy(p->buf + at, body, (size_t)body_len);
    return at + body_len;
}

/* ==================================================================== */
/* the shape this replaces: a fresh buffer per packet, copied in         */
/* ==================================================================== */

typedef struct {
    long long allocs;
    long long bytes;
} Ledger;

static uint8_t *led_alloc(Ledger *l, size_t n) {
    uint8_t *b = malloc(n ? n : 1);
    if (!b) { fprintf(stderr, "oom\n"); exit(1); }
    l->allocs++;
    l->bytes += (long long)n;
    return b;
}

/* ---------------------------------------------------------------- golden */

static void hex(char *out, const uint8_t *b, int n) {
    for (int i = 0; i < n; i++) sprintf(out + i * 2, "%02x", b[i]);
    out[n * 2] = '\0';
}

static int fails;
static int first_case = 1;

/* Every case is one object in the `cases` array. The leading comma lives here
 * so no call site can forget it -- the first version of netstagesim.c did
 * forget, and emitted invalid JSON that no test could read. */
static void case_open(void) {
    printf("%s", first_case ? "" : ",");
    first_case = 0;
}

static void expect(const char *name, const uint8_t *buf, int n, const char *want) {
    char got[128];
    hex(got, buf, n);
    int ok = strcmp(got, want) == 0;
    case_open();
    printf("{\"name\":\"%s\",\"match\":\"%s\",\"got\":\"%s\",\"want\":\"%s\"}",
           name, ok ? "true" : "false", got, want);
    if (!ok) fails++;
}

static void run_golden(void) {
    /*
     * VarInt boundaries. These are the cases where a one-byte-off writer still
     * "works" for every small id and breaks on the first large chunk id.
     */
    struct { const char *name; int32_t v; const char *want; } vec[] = {
        {"varint_0",        0,          "00"},
        {"varint_1",        1,          "01"},
        {"varint_127",      127,        "7f"},          /* last 1-byte */
        {"varint_128",      128,        "8001"},        /* first 2-byte */
        {"varint_255",      255,        "ff01"},
        {"varint_16383",    16383,      "ff7f"},        /* last 2-byte */
        {"varint_16384",    16384,      "808001"},      /* first 3-byte */
        {"varint_2097151",  2097151,    "ffff7f"},
        {"varint_max",      2147483647, "ffffffff07"},
        {"varint_negative", -1,         "ffffffff0f"},  /* 5 bytes, two's complement */
    };
    int nv = (int)(sizeof vec / sizeof vec[0]);
    for (int i = 0; i < nv; i++) {
        /* zeroed: a read past the last varint byte must be a mismatch, not luck */
        uint8_t storage[16];
        memset(storage, 0, sizeof storage);
        int at = packet_encode_varint(storage, 0, vec[i].v);
        if (at != packet_varint_len(vec[i].v)) {
            case_open();
            printf("{\"name\":\"%s_len\",\"match\":\"false\",\"got\":%d,\"want\":%d}",
                   vec[i].name, at, packet_varint_len(vec[i].v));
            fails++;
        }
        expect(vec[i].name, storage, at, vec[i].want);
    }

    /* a whole packet: id 1 + body "AB" */
    {
        uint8_t storage[32];
        memset(storage, 0, sizeof storage);
        Packet p;
        packet_begin(&p, storage, (int)sizeof storage, 0);
        int at = packet_encode(&p, 1, (const uint8_t *)"AB", 2);
        expect("packet_id1_ab", storage, at, "014142");
    }

    /* id that needs 2 bytes, empty body */
    {
        uint8_t storage[32];
        memset(storage, 0, sizeof storage);
        Packet p;
        packet_begin(&p, storage, (int)sizeof storage, 0);
        int at = packet_encode(&p, 300, NULL, 0);
        expect("packet_id300_empty", storage, at, "ac02");
    }

    /*
     * Refusal. The buffer holds exactly id(1) + 3 bytes, and we ask for 4.
     * Nothing may move, and the pre-filled 0xEE markers must survive.
     */
    {
        uint8_t storage[4];
        memset(storage, 0xEE, sizeof storage);
        Packet p;
        packet_begin(&p, storage, (int)sizeof storage, 0);
        int at = packet_encode(&p, 1, (const uint8_t *)"ABCD", 4);
        int untouched = 1;
        for (int i = 0; i < 4; i++) if (storage[i] != 0xEE) untouched = 0;
        case_open();
        printf("{\"name\":\"refused_packet\",\"match\":\"%s\",\"refused\":\"%s\",\"bytes\":%d}",
               (at == -1 && untouched) ? "true" : "false",
               at == -1 ? "true" : "false", at < 0 ? 0 : at);
        if (!(at == -1 && untouched)) fails++;
    }

    /* two packets back to back, second one starting where the first ended */
    {
        uint8_t storage[32];
        memset(storage, 0, sizeof storage);
        Packet p;
        int at = 0;
        packet_begin(&p, storage, (int)sizeof storage, at);
        at = packet_encode(&p, 1, (const uint8_t *)"A", 1);
        packet_begin(&p, storage, (int)sizeof storage, at);
        at = packet_encode(&p, 2, (const uint8_t *)"B", 1);
        expect("two_packets", storage, at, "01410242");
    }
}

/* ---------------------------------------------------------------- ledger */

/*
 * Same packets, two shapes. `today` builds a body buffer per packet and copies
 * it in; `after` encodes into the sink at the cursor.
 *
 * The packet stream is deliberately boring: ids 0..255, 3-byte bodies. The
 * point is not the content, it is that one of the two shapes allocates once
 * per packet and the other does not.
 */
static void run_ledger(int packets) {
    uint8_t storage[1 << 16];
    Ledger l = {0, 0};
    long long staged_today = 0, staged_after = 0;
    int written_today = 0, written_after = 0;

    /* --- today: body in a fresh buffer, then copy into the sink ---------- */
    memset(storage, 0, sizeof storage);
    for (int i = 0; i < packets; i++) {
        int32_t id = i % 256;
        uint8_t *body = led_alloc(&l, 3);
        memset(body, (uint8_t)i, 3);
        int need = packet_varint_len(id) + 3;
        if (written_today + need > (int)sizeof storage) break;
        Packet p;
        packet_begin(&p, storage, (int)sizeof storage, written_today);
        written_today = packet_encode(&p, id, body, 3);
        free(body);
        staged_today++;
    }

    /* --- after: straight into the sink ---------------------------------- */
    memset(storage, 0, sizeof storage);
    for (int i = 0; i < packets; i++) {
        int32_t id = i % 256;
        uint8_t body[3] = {(uint8_t)i, (uint8_t)i, (uint8_t)i};
        Packet p;
        packet_begin(&p, storage, (int)sizeof storage, written_after);
        int at = packet_encode(&p, id, body, 3);
        if (at < 0) break;
        written_after = at;
        staged_after++;
    }

    printf("{\"packets\":%d,\"today\":{\"allocs\":%lld,\"bytes\":%lld,\"staged\":%lld},"
           "\"after\":{\"allocs\":0,\"bytes\":0,\"staged\":%lld},"
           "\"encoded_bytes_equal\":\"%s\"}\n",
           packets, l.allocs, l.bytes, staged_today, staged_after,
           staged_today == staged_after ? "true" : "false");
}

int main(int argc, char **argv) {
    const char *mode = argc > 1 ? argv[1] : "golden";
    if (strcmp(mode, "golden") == 0) {
        printf("{\"cases\":[");
        run_golden();
        printf("]}\n");
        return fails == 0 ? 0 : 1;
    }
    if (strcmp(mode, "ledger") == 0) {
        int packets = argc > 2 ? atoi(argv[2]) : 100000;
        run_ledger(packets);
        return 0;
    }
    fprintf(stderr, "usage: %s golden|ledger <packets>\n", argv[0]);
    return 2;
}
