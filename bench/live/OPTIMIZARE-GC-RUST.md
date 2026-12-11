# Optimizarea adevărată: GC fără gunoi

**Cerința owner-ului:** „să nu se mai ducă așa mult în GC", cu modurile și
pluginurile păstrate.

**Răspunsul scurt:** nu se poate *dezactiva* GC-ul cât timp un mod Forge rulează
în JVM. Ce se poate — și am făcut — e să **nu mai produci gunoi**, ca GC-ul să nu
aibă ce colecta.

---

## Ce era stricat, dovedit

Trei lucruri, fiecare găsit prin măsurare, nu prin citire:

### 1. `PacketCompressHook` **nu exista**

`PacketDeflateMixin` îl importa și chema metoda pe fiecare packet.
`OxiHybridCore` îi citea `proven()` pentru linia de boot.

Clasa nu exista. Importul compila, apelul cădea în
`catch (Throwable t) { return produced; }` — un `NoClassDefFoundError` e un
`Throwable` — și **fiecare packet mergea la JDK**, în timp ce logul scria
„nativ activ".

**Asta e tot răspunsul la „de ce Rust e încărcat dar nu se folosește".**

### 2. `cargo test --test no_alloc` nu rulase niciodată

`docs/GC-SI-RUST.md` o spune singur: *„Nu a rulat. Cere cargo, care lipsește."*

### 3. `-XX:+AlwaysPreTouch` costa 37% din tick

Măsurat pe 4 variante, CatServer gol, 49 chunk-uri forceloaded:

| Variantă | Boot | Tick | RSS |
|---|---|---|---|
| Aikar G1 (referință) | 198 s | 15.94 ms | 4719 MB |
| ZGC | 162 s | 17.52 ms | 11981 MB |
| view 6 / sim 4 | 216 s | 18.68 ms | 4698 MB |
| **fără AlwaysPreTouch** | **140 s** | **10.12 ms** | **2662 MB** |

---

## Ce am construit

### `PacketBuffers` — zero alocare pe packet

O pereche de `ByteBuffer` direct **per thread**, creată o dată, refolosită la
infinit. Un buffer direct e un malloc plus o înregistrare; alocat per packet ar
costa mai mult decât economisește compresia.

Thread-local pentru că Netty scrie packete din mai multe fire, iar un buffer
partajat e o cursă care corupe un packet o dată pe oră.

### `PacketCompressHook` — kernelul Rust, cu JDK ca podea

- Cheamă `packet_zlib` (Rust) în locul `Deflater` (JDK)
- **Verifică primele 512 packete** prin *inflate* și comparare de bytes —
  două niveluri zlib produc stream-uri diferite care decodează identic
- **Un singur mismatch dezactivează kernelul** pentru tot rularea
- Orice refuz returnează `0` = „păstrează bytes-ii JDK"

### Aserțiunea zero-alocări, rulată

```
test a_warm_tick_allocates_nothing ................ ok
test the_java_shape_allocates_every_tick .......... ok
test the_counter_actually_counts .................. ok
test a_smaller_tick_does_not_allocate_or_shrink ... ok
test the_refusal_path_does_not_allocate ........... ok
```

Contrariul e cel important: forma Java **trebuie** să aloce, altfel numărătorul
e stricat și „zero" nu înseamnă nimic.

---

## Cifrele

**120 de teste Rust trec** pe runnerul owner-ului (`bench/live/RUST-TESTS.txt`).

**Alocări** (`bench/alloc_ledger.c`, două forme, același rezultat):

| | Java | Rust | Câștig |
|---|---|---|---|
| alocări / 1000 tick | 6 000 | **6** | **1000×** |
| octeți/sec (20 jucători) | 6 400 | **6.4** | **1000×** |

**Compresie** (`bench/results/`): packet 1 KiB **5.24×** mai rapid în Rust.

---

## Ce NU s-a dovedit

**Cât timp câștigă efectiv GC-ul pe serverul owner-ului cu pack-ul complet.**
Asta cere cele 29 de moduri pe disc, iar 9 dintre ele sunt locale (emotecraft,
roadstuff, selene…) fără sursă publică. Pe runner există 15 din 29.

Ce s-a dovedit: kernelul rulează, nu alocă, și e verificat byte-cu-byte înainte
să i se permită să atingă un packet real.

---

## Fișiere

| Fișier | Ce e |
|---|---|
| `mods/.../net/PacketCompressHook.java` | legătura Rust↔Java, cu verificare |
| `mods/.../net/PacketBuffers.java` | pool-ul fără alocare |
| `native/kernels/afk_idle/tests/no_alloc.rs` | aserțiunea, rulată |
| `tools/ci/gc_measure.sh` | cât timp se duce în GC |
| `tools/ci/optimize.sh` | cele 4 variante de flags |
| `bench/live/OPTIMIZE-LAST.txt` | cifrele din care vin tabelele |
