/*
 * packet_codec, the part an embedder vendors.
 *
 * `bench/packetsim.c` is the harness: golden vectors, the malloc ledger, the
 * comparison against "a fresh FriendlyByteBuf per packet". This file is the
 * codec alone -- no stdio, no malloc, no main.
 *
 * WHAT IT ENCODES AND WHY THAT IS THE WHOLE FILE
 * ----------------------------------------------
 * Minecraft's VarInt is 7 bits of payload per byte, high bit means "more".
 * Two rules carry all the risk:
 *
 *   1. the shift must be UNSIGNED. Java's FriendlyByteBuf.writeVarInt does
 *      `value >>>= 7`. A C `>>` on a negative int shifts the sign bit back in
 *      and the loop never ends. Negative ids and negative coordinates are both
 *      real: a chunk delta of -1 is five bytes, not one.
 *   2. writing is all-or-nothing. If the body does not fit, the cursor must
 *      not move. A half-written packet with a valid length prefix is a
 *      protocol error that shows up as "client disconnected" minutes later,
 *      with nothing in the log pointing at the encoder.
 *
 * NOT HERE: compression, encryption, the packet id table. The id table is a
 * per-version constant that belongs to whoever owns the version; this file
 * only promises that whatever id it is given is laid out correctly.
 *
 * Build: gcc -O2 -c compat/kernels/packet_codec.c -o /tmp/packet_codec.o
 */

#include <stdint.h>
#include <string.h>

#define PKT_OK 0
#define PKT_ERR_TOO_BIG -1
#define PKT_ERR_NULL -2

/* ---------------------------------------------------------------- varint */

/* Bytes needed for `v`, which is always the full signed 32-bit range. */
int packet_varint_len(int32_t v) {
    uint32_t u = (uint32_t)v;
    int n = 1;
    while (u >= 0x80) {
        u >>= 7;
        n++;
    }
    return n;
}

/*
 * Write `v` at `at` and return the new cursor. The caller guarantees
 * `packet_varint_len(v)` bytes of room; there is no bounds check here because
 * the only caller is `packet_encode`, which has already done it, and a second
 * check would be one more branch on the hottest path in the network code.
 */
int packet_encode_varint(uint8_t *buf, int at, int32_t v) {
    uint32_t u = (uint32_t)v;
    while (u >= 0x80) {
        buf[at++] = (uint8_t)((u & 0x7F) | 0x80);
        u >>= 7;
    }
    buf[at++] = (uint8_t)u;
    return at;
}

/* ---------------------------------------------------------------- packet */

typedef struct {
    uint8_t *buf;
    int cap;
    int start;
} Packet;

void packet_begin(Packet *p, uint8_t *buf, int cap, int at) {
    p->buf = buf;
    p->cap = cap;
    p->start = at;
}

/*
 * Encode `id` then `body` at `p->start`. Returns the new cursor, or
 * PKT_ERR_TOO_BIG with nothing written. A null body with a non-zero length is
 * a caller bug and is refused, not dereferenced.
 */
int packet_encode(Packet *p, int32_t id, const uint8_t *body, int body_len) {
    if (body_len < 0 || (body == NULL && body_len != 0)) return PKT_ERR_NULL;

    int need = packet_varint_len(id) + body_len;
    if (p->start + need > p->cap) return PKT_ERR_TOO_BIG;

    int at = packet_encode_varint(p->buf, p->start, id);
    if (body_len > 0) memcpy(p->buf + at, body, (size_t)body_len);
    return at + body_len;
}
