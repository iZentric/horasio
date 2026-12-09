/*
 * Does the vendorable `compat/kernels/packet_codec.c` agree with the bytes the
 * harness pins?
 *
 * Same reason as `netstage_parity.c`: the codec exists twice -- once inside
 * `bench/packetsim.c` where it was measured, once in `compat/kernels/` where an
 * embedder would take it. Two copies of a byte format drift in silence.
 *
 * THE FIVE-BYTE CASE IS THE REASON THIS FILE EXISTS
 * -------------------------------------------------
 * -1 must encode to `ffffffff0f`. A signed-shift loop produces `ff` and then
 * spins forever; a clamp-to-zero produces one byte. Both look plausible in
 * review. Only the bytes settle it.
 *
 * Build: gcc -O2 -o /tmp/pp bench/packet_parity.c compat/kernels/packet_codec.c
 * Run:   /tmp/pp
 */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint8_t *buf;
    int cap;
    int start;
} Packet;

int packet_varint_len(int32_t v);
int packet_encode_varint(uint8_t *buf, int at, int32_t v);
void packet_begin(Packet *p, uint8_t *buf, int cap, int at);
int packet_encode(Packet *p, int32_t id, const uint8_t *body, int body_len);

static int fails = 0;
static int first = 1;

static void expect(const char *name, const uint8_t *b, int n, const char *want) {
    char got[128];
    for (int i = 0; i < n; i++) sprintf(got + i * 2, "%02x", b[i]);
    got[n * 2] = '\0';
    int ok = strcmp(got, want) == 0;
    printf("%s{\"name\":\"%s\",\"match\":\"%s\",\"got\":\"%s\",\"want\":\"%s\"}",
           first ? "" : ",", name, ok ? "true" : "false", got, want);
    first = 0;
    if (!ok) fails++;
}

int main(void) {
    printf("{\"cases\":[");

    struct { const char *name; int32_t v; const char *want; } vec[] = {
        {"varint_0",        0,          "00"},
        {"varint_127",      127,        "7f"},
        {"varint_128",      128,        "8001"},
        {"varint_16384",    16384,      "808001"},
        {"varint_max",      2147483647, "ffffffff07"},
        {"varint_negative", -1,         "ffffffff0f"},
        {"varint_min",      INT32_MIN,  "8080808008"},
    };
    for (unsigned i = 0; i < sizeof vec / sizeof vec[0]; i++) {
        uint8_t st[16];
        memset(st, 0, sizeof st);
        int at = packet_encode_varint(st, 0, vec[i].v);
        expect(vec[i].name, st, at, vec[i].want);
    }

    /* whole packets, including the id that needs two bytes */
    {
        uint8_t st[32];
        memset(st, 0, sizeof st);
        Packet p;
        packet_begin(&p, st, (int)sizeof st, 0);
        int at = packet_encode(&p, 1, (const uint8_t *)"AB", 2);
        expect("packet_id1_ab", st, at, "014142");

        memset(st, 0, sizeof st);
        packet_begin(&p, st, (int)sizeof st, 0);
        at = packet_encode(&p, 300, NULL, 0);
        expect("packet_id300_empty", st, at, "ac02");
    }

    /* refusal leaves every byte alone */
    {
        uint8_t st[4];
        memset(st, 0xEE, sizeof st);
        Packet p;
        packet_begin(&p, st, (int)sizeof st, 0);
        int at = packet_encode(&p, 1, (const uint8_t *)"ABCD", 4);
        int untouched = 1;
        for (int i = 0; i < 4; i++) if (st[i] != 0xEE) untouched = 0;
        int ok = (at == -1) && untouched;
        printf("%s{\"name\":\"refused_packet\",\"match\":\"%s\",\"refused\":\"%s\",\"bytes\":%d}",
               first ? "" : ",", ok ? "true" : "false",
               at == -1 ? "true" : "false", at < 0 ? 0 : at);
        first = 0;
        if (!ok) fails++;
    }

    /* a null body with a length is a caller bug, refused not dereferenced */
    {
        uint8_t st[8];
        memset(st, 0, sizeof st);
        Packet p;
        packet_begin(&p, st, (int)sizeof st, 0);
        int at = packet_encode(&p, 1, NULL, 5);
        int ok = (at == -2);
        printf("%s{\"name\":\"null_body\",\"match\":\"%s\"}",
               first ? "" : ",", ok ? "true" : "false");
        first = 0;
        if (!ok) fails++;
    }

    printf("],\"failures\":%d}\n", fails);
    return fails == 0 ? 0 : 1;
}
