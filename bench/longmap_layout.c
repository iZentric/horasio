/*
 * Doua layout-uri pentru aceeasi harta. Care e mai rapid, si de ce.
 *
 * INTREBAREA
 * ----------
 * long_map a iesit 1.24x mai LENT decat fastutil. Nu e o problema de limbaj:
 * amandoi fac linear probing peste un array. Diferenta e ce e in array.
 *
 *   AoS (ce e acum):  struct { i64 key; i64 val; }  -- 16 octeti
 *   SoA (ce propun):  i64 keys[];  i64 vals[];      -- 8 octeti la proba
 *
 * O linie de cache are 64 de octeti. Cu AoS, o linie tine 4 intrari. Cu SoA,
 * proba atinge doar array-ul de chei, deci o linie tine 8 chei -- de doua ori
 * mai multe verificari pentru acelasi miss. `val` se citeste doar la hit.
 *
 * De ce conteaza exact aici: profilul arata HashMap.getNode la 3.15% si
 * Long2ObjectLinkedOpenHashMap.get la 5.93%, iar analiza de layout zice ca
 * miss-urile, nu algoritmul, sunt costul. Un tabel cu 4 intrari pe linie e un
 * tabel care rateaza la fiecare a doua proba.
 *
 * CE MASOARA
 * ----------
 * Aceeasi secventa de chei, aceeasi functie de hash (splitmix64, ca in Rust),
 * aceeasi linear probing, aceeasi rata de umplere. Doar layout-ul difera.
 * Cheile sunt coordonate de chunk (mici, grupate) -- exact cazul care conteaza,
 * nu chei aleatoare care ascund problema.
 *
 * Ce NU demonstreaza: ca Rust e mai rapid decat Java pe server. Asta se masoara
 * pe server. Demonstreaza doar ca intre doua layout-uri in ACELASI limbaj,
 * unul e mai rapid, si cu cat.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

#define EMPTY INT64_MIN
#define TOMB  (INT64_MIN + 1)

static uint64_t hash64(int64_t key) {
    uint64_t z = (uint64_t)key;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    return z ^ (z >> 31);
}

/* ---------------------------------------------------------------- AoS */
typedef struct { int64_t key, val; } AosEntry;

typedef struct {
    AosEntry *slots;
    size_t mask, len;
} AosMap;

static void aos_init(AosMap *m, size_t hint) {
    size_t cap = 16;
    while (cap < hint) cap <<= 1;
    m->slots = malloc(cap * sizeof(AosEntry));
    for (size_t i = 0; i < cap; i++) { m->slots[i].key = EMPTY; m->slots[i].val = 0; }
    m->mask = cap - 1;
    m->len = 0;
}

static void aos_put(AosMap *m, int64_t k, int64_t v) {
    size_t i = (size_t)hash64(k) & m->mask;
    for (;;) {
        AosEntry *e = &m->slots[i];
        if (e->key == k) { e->val = v; return; }
        if (e->key == EMPTY || e->key == TOMB) { e->key = k; e->val = v; m->len++; return; }
        i = (i + 1) & m->mask;
    }
}

static int64_t aos_get(const AosMap *m, int64_t k) {
    size_t i = (size_t)hash64(k) & m->mask;
    for (;;) {
        const AosEntry *e = &m->slots[i];
        if (e->key == k) return e->val;
        if (e->key == EMPTY) return EMPTY;
        i = (i + 1) & m->mask;
    }
}

/* ---------------------------------------------------------------- SoA */
typedef struct {
    int64_t *keys;
    int64_t *vals;
    size_t mask, len;
} SoaMap;

static void soa_init(SoaMap *m, size_t hint) {
    size_t cap = 16;
    while (cap < hint) cap <<= 1;
    m->keys = malloc(cap * sizeof(int64_t));
    m->vals = malloc(cap * sizeof(int64_t));
    for (size_t i = 0; i < cap; i++) { m->keys[i] = EMPTY; m->vals[i] = 0; }
    m->mask = cap - 1;
    m->len = 0;
}

static void soa_put(SoaMap *m, int64_t k, int64_t v) {
    size_t i = (size_t)hash64(k) & m->mask;
    for (;;) {
        if (m->keys[i] == k) { m->vals[i] = v; return; }
        if (m->keys[i] == EMPTY || m->keys[i] == TOMB) {
            m->keys[i] = k; m->vals[i] = v; m->len++; return;
        }
        i = (i + 1) & m->mask;
    }
}

static int64_t soa_get(const SoaMap *m, int64_t k) {
    size_t i = (size_t)hash64(k) & m->mask;
    for (;;) {
        if (m->keys[i] == k) return m->vals[i];
        if (m->keys[i] == EMPTY) return EMPTY;
        i = (i + 1) & m->mask;
    }
}

/* ---------------------------------------------------------------- timp */
static double now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1000.0 + ts.tv_nsec / 1e6;
}

/* Coordonate de chunk: mici si grupate. Asta e cazul real -- nu chei aleatoare,
 * care ar face hash-ul sa para bun si problema sa ramana ascunsa. */
static int64_t chunk_key(int64_t x, int64_t z) {
    return (x & 0x3FFFFFF) | ((z & 0x3FFFFFF) << 26);
}

#define N 200000
#define LOOKUPS 2000000
#define REPS 11

int main(void) {
    /* Umplere la ~50%, ca o harta de chunk-uri incarcate. */
    size_t cap = N * 2;
    AosMap a; aos_init(&a, cap);
    SoaMap s; soa_init(&s, cap);

    int64_t *ks = malloc(N * sizeof(int64_t));
    int64_t *vals = malloc(N * sizeof(int64_t));
    for (int i = 0; i < N; i++) {
        ks[i] = chunk_key(i % 512, i / 512);
        vals[i] = (int64_t)i * 7;
    }
    for (int i = 0; i < N; i++) { aos_put(&a, ks[i], vals[i]); soa_put(&s, ks[i], vals[i]); }

    /* Aceeasi secventa de cautari pentru ambele. Un sfert sunt misses. */
    int64_t *q = malloc(LOOKUPS * sizeof(int64_t));
    for (int i = 0; i < LOOKUPS; i++) {
        q[i] = (i % 4 == 3) ? chunk_key(9999, i) : ks[(i * 7919) % N];
    }

    /* Verificare de echivalenta inainte de orice masuratoare: un benchmark
     * intre doua lucruri care dau raspunsuri diferite masoara altceva. */
    for (int i = 0; i < LOOKUPS; i++) {
        if (aos_get(&a, q[i]) != soa_get(&s, q[i])) {
            printf("  [FAIL] layout-urile nu dau acelasi raspuns la q[%d]\n", i);
            return 1;
        }
    }
    printf("  paritate: AoS == SoA pe %d cautari\n", LOOKUPS);

    double aos_ms[REPS], soa_ms[REPS];
    for (int r = 0; r < REPS; r++) {
        volatile int64_t sink = 0;
        double t0 = now_ms();
        for (int i = 0; i < LOOKUPS; i++) sink += aos_get(&a, q[i]);
        aos_ms[r] = now_ms() - t0;

        t0 = now_ms();
        for (int i = 0; i < LOOKUPS; i++) sink += soa_get(&s, q[i]);
        soa_ms[r] = now_ms() - t0;
        (void)sink;
    }

    /* Mediana, nu media: un hiccup de scheduler muta media. */
    #define SORT(a_, n_) do { \
        for (int i_ = 1; i_ < (n_); i_++) { \
            double k_ = (a_)[i_]; int j_ = i_ - 1; \
            while (j_ >= 0 && (a_)[j_] > k_) { (a_)[j_+1] = (a_)[j_]; j_--; } \
            (a_)[j_+1] = k_; } } while (0)
    SORT(aos_ms, REPS);
    SORT(soa_ms, REPS);
    double am = aos_ms[REPS/2], sm = soa_ms[REPS/2];

    printf("  AoS (16 octeti/intrare) mediana %8.3f ms\n", am);
    printf("  SoA ( 8 octeti/proba)   mediana %8.3f ms\n", sm);
    printf("  SoA e %.3fx timpul AoS", sm / am);
    if (sm < am) printf("  -> SoA e mai rapid cu %.1f%%\n", 100.0 * (am - sm) / am);
    else          printf("  -> SoA e mai LENT cu %.1f%%\n", 100.0 * (sm - am) / am);

    printf("  sizeof(AosEntry)=%zu octeti, deci %zu intrari per linie de 64B\n",
           sizeof(AosEntry), 64 / sizeof(AosEntry));
    printf("  SoA: %zu chei per linie de 64B\n", 64 / sizeof(int64_t));
    return 0;
}
