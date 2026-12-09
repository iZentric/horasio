/*
 * Does the vendorable `compat/kernels/net_stage.c` produce the same bytes as
 * the harness that was measured?
 *
 * `bench/netstagesim.c` proved the framing and counted the allocations, but it
 * is a harness: it has a main(), it has a ledger, it has malloc accounting in
 * it. Nobody embeds a harness. `compat/kernels/net_stage.c` is what an
 * embedder takes, and it is a *second copy* of the framing logic — which is
 * exactly the kind of thing that silently drifts.
 *
 * So this links the real library and checks its output against the byte
 * strings that closed the measurement: `02000000aabb65` for payload AABB, and
 * a refused frame that must leave the buffer untouched.
 *
 * THIS IS NOT A RUST TEST. lib.rs still has to be compiled with rustc, which
 * this machine cannot do. This proves the C that ships matches the C that was
 * measured, nothing more.
 *
 * Build: gcc -O2 -o /tmp/nsp bench/netstage_parity.c compat/kernels/net_stage.c
 * Run:   /tmp/nsp
 */

#include <stdint.h>
#include <stdio.h>
#include <string.h>

typedef struct {
    uint8_t *buf;
    int cap;
    int written;
    uint32_t packets_this_tick;
    uint64_t packets_total;
} NetSink;

void net_sink_init(NetSink *s, uint8_t *storage, int cap);
void net_sink_begin_tick(NetSink *s);
int net_sink_stage(NetSink *s, const uint8_t *payload, int payload_len);
const uint8_t *net_sink_bytes(const NetSink *s);
int net_sink_len(const NetSink *s);
int net_sink_capacity(const NetSink *s);

#define NET_OK 0
#define NET_ERR_TOO_BIG -1

static int fails = 0;

static void expect_hex(const char *name, const NetSink *s, const char *want) {
    char got[256];
    int n = net_sink_len(s);
    if (n * 2 + 1 > (int)sizeof got) { printf("{\"name\":\"%s\",\"match\":\"false\"}", name); fails++; return; }
    for (int i = 0; i < n; i++) sprintf(got + i * 2, "%02x", net_sink_bytes(s)[i]);
    got[n * 2] = '\0';
    int ok = strcmp(got, want) == 0;
    printf("{\"name\":\"%s\",\"match\":\"%s\",\"got\":\"%s\",\"want\":\"%s\"}\n",
           name, ok ? "true" : "false", got, want);
    if (!ok) fails++;
}

int main(void) {
    uint8_t storage[64];
    NetSink s;

    /* one packet. Payload AA BB -> length 02, payload, sum AC (the wrapping
     * sum of 0xAA + 0xBB = 0x165 -> 0x65). */
    memset(storage, 0, sizeof storage);
    net_sink_init(&s, storage, (int)sizeof storage);
    net_sink_begin_tick(&s);
    net_sink_stage(&s, (const uint8_t *)"\xAA\xBB", 2);
    expect_hex("one_packet_bytes", &s, "02000000aabb65");

    /* three packets in one tick, then a second tick reusing the same storage */
    net_sink_begin_tick(&s);
    net_sink_stage(&s, (const uint8_t *)"\x01\x02\x03", 3);
    net_sink_stage(&s, (const uint8_t *)"hello", 5);
    net_sink_stage(&s, (const uint8_t *)"\x00", 1);
    expect_hex("three_packets", &s, "0300000001020306" "0500000068656c6c6f14" "010000000000");
    if (s.packets_total != 4) { printf("{\"name\":\"counters_survive_begin_tick\",\"match\":\"false\"}\n"); fails++; }
    else printf("{\"name\":\"counters_survive_begin_tick\",\"match\":\"true\"}\n");

    /* exact fit and one over, on a sink of exactly one frame */
    uint8_t tight[5];
    memset(tight, 0xEE, sizeof tight);
    net_sink_init(&s, tight, 5);
    net_sink_begin_tick(&s);
    int r = net_sink_stage(&s, (const uint8_t *)"", 0);
    expect_hex("empty_payload", &s, "0000000000");
    if (r != NET_OK) fails++;

    uint8_t exact[6];
    memset(exact, 0xEE, sizeof exact);
    net_sink_init(&s, exact, 7);
    net_sink_begin_tick(&s);
    r = net_sink_stage(&s, (const uint8_t *)"AB", 2);
    expect_hex("exact_fit", &s, "02000000414283");

    uint8_t five[6];
    memset(five, 0xEE, sizeof five);
    net_sink_init(&s, five, 5);
    net_sink_begin_tick(&s);
    r = net_sink_stage(&s, (const uint8_t *)"AB", 2);
    int ok = (r == NET_ERR_TOO_BIG) && net_sink_len(&s) == 0 && s.packets_total == 0;
    for (int i = 0; i < 5; i++) if (five[i] != 0xEE) ok = 0;
    printf("{\"name\":\"one_over\",\"match\":\"%s\",\"refused\":\"%s\",\"bytes\":%d}\n",
           ok ? "true" : "false", r == NET_ERR_TOO_BIG ? "true" : "false", net_sink_len(&s));
    if (!ok) fails++;

    printf("{\"failures\":%d}\n", fails);
    return fails == 0 ? 0 : 1;
}
