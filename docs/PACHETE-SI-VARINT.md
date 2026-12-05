# Pachetele: varint-ul și buffer-ul în care se scrie

Runda 21 a mutat **unde stau octeții**: un buffer per conexiune, golit la
începutul fiecărui tick. Runda asta mută **cum se scriu**: direct în sink, fără
buffer intermediar.

## Ce era înainte, o dată per pachet

```java
FriendlyByteBuf buf = new FriendlyByteBuf(Unpooled.buffer()); // alocare
buf.writeVarInt(id);
buf.writeBytes(body);                                         // copiere
sink.write(buf);                                              // copiere
```

Trei atingeri ale acelorași octeți și o alocare care există doar ca să fie
copiată și aruncată. `net_stage` a rezolvat a doua copiere. Codecul rezolvă
prima: varint-ul și corpul se scriu la cursorul sink-ului, o singură dată.

## Cifrele

`/tmp/pk` construit din `bench/packetsim.c`, 10 000 de pachete (id 0..255, corp
de 3 octeți):

| | alocări | octeți alocați | pachete scrise |
|---|---|---|---|
| azi | **10 000** | 30 000 | 10 000 |
| după | **0** | 0 | 10 000 |

`encoded_bytes_equal: true` — formele emit octeți identici. Fără asta, un codec
care „economisește" alocări nerul scriind nimic ar trece testul.

Rulează: `gcc -O2 -o /tmp/pk bench/packetsim.c && /tmp/pk golden && /tmp/pk ledger 10000`

## Capcana, și de ce e un test propriu

Un VarInt Minecraft e 7 biți pe octet, bitul 7 înseamnă „mai urmează". Naiv:

```c
while (v) { out[k++] = (v & 0x7F) | 0x80; v >>= 7; }   /* GREȘIT */
```

Pentru `v < 0` ciclul nu se termină niciodată: `>>` pe un int negativ readuce
bitul de semn. Java scapă prin `value >>>= 7` (shift nesemnat). Aici, la fel:

```c
uint32_t u = (uint32_t)v;
```

`-1` → `ff ff ff ff 0f`, **cinci** octeți, nu unul. O variantă „sign-magnitude"
(`-v` dacă e negativ) produce un octet și un stream corupt pe care clientul îl
semnalează un minut mai târziu, în alt loc.

## A doua capcană: refuzul

Dacă un pachet nu încape, cursorul **nu se mișcă**. Un pachet pe jumătate
scris, cu prefix de lungime valid, nu e „un pachet parțial" — e o conexiune
desincronizată. De aceea `packet_encode` calculează întâi `varint_len(id) +
body.len()` și scrie abia după.

## Ce e verificat, și cum

| fișier | ce face |
|---|---|
| `bench/packetsim.c` | 14 cazuri golden: toate granițele varint, `i32::MAX`, `-1`, refuz, două pachete lipite |
| `bench/packet_parity.c` | linkează `compat/kernels/packet_codec.c` și reverifică octeții |
| `native/kernels/net_stage/src/codec.rs` | portul Rust, 7 teste inline |

`bench/verify_kernels_c.py` → **213 verificări**, **20 mutații**, toate ucise.
Trei dintre ele sunt țintite în `packetsim.c`, trei în fișierul vandabil.

## O mutație care a trebuit rescrisă

`(u & 0x7F)` → `(u & 0xFF)` **supraviețuiește**, și e corect să supraviețuiască:
bitul 7 e oricum forțat de `| 0x80`, deci masca nu schimbă nimic. Mutația care
chiar testează „7 biți" e condiția ciclului: `u >= 0x80` → `u >= 0x100`.

> O mutație care supraviețuiește nu înseamnă că testul e rău. Înseamnă că
> mutația nu schimba comportamentul.

## Ce nu e aici

Compresia, criptarea și **tabelul de id-uri de pachete pe versiune**. Tabelul e
o constantă per versiune 1.16.5 și aparține celui care deține versiunea. Fișierul
promite doar că id-ul primit e așezat corect.

## Ce încă nu s-a rulat

`cargo test`. Nu există `rustc` pe mașina asta. `scripts/verify-all.sh` raportează
lacuna ca BLOCKED, nu ca trecut.
