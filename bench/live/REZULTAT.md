# Rust vs Java, pe octeți reali — 2026-12-10T07:00Z

Dovada: `bench/live/kernel-live-2026-12-10T06-59-*.txt`, commit `4591bac2`, run 48491798906.
Aceeași mașină, același JVM, aceleași bytes, nivel 1 ambele.

| payload | bytes | JDK | Rust | câștig |
|---|---|---|---|---|
| 256 B | 256 | 46.814 ns | refuzat | — (sub prag, corect) |
| 1 KiB | 1024 | 39.844 ns | 7.607 ns | **5,24×** |
| 4 KiB | 4096 | 14.036 ns | 7.268 ns | **1,93×** |
| 64 KiB chunk | 65536 | 190.656 ns | 52.727 ns | **3,62×** |
| 64 KiB entropie | 65536 | 1.201.083 ns | refuzat | — |

**3 payload-uri mai rapide, 0 mai lente, 0 corupte.**

Fiecare stream a fost inflatat și comparat byte cu byte cu pachetul original.

## Ce înseamnă pentru server

Pachetele de chunk sunt 64 KiB și ies în **3,62×** mai puțin timp. Pachetele mici (sub 1 KiB) rămân la JDK — asta e decizia din cod, nu o scăpare.

## Prețul

Nivel 1 face 8.854 bytes unde nivel 6 face 6.845 — **+29% trafic** pe chunk.
Se plătește în bandă, se câștigă în CPU pe thread-ul de tick.

## Ce NU e dovedit încă

Nu e un procent din tick. E timpul compresiei, izolat. Cât din tick-ul tău e compresie nu știe nimeni până nu rulează `run-local.sh` pe serverul tău cu spark.
