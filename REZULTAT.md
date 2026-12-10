# REZULTAT — unde e Rust azi, măsurat

Scris 2026-12-10. Fiecare rând are un fișier sau o linie de log lângă el.
Nimic aici nu e „ar trebui să meargă".

## Ce e dovedit

| Ce | Dovada | Fișier |
|---|---|---|
| Kernelul Rust e chemat prin JNI de un JVM real | `called=4 corrupt=0`, `VERDICT: the kernel answered` | `bench/live/jni-local-2026-12-10T08-48-27Z.txt` |
| Fiecare stream se decompresează la original | `inflate==original: YES` pe 256/1K/4K/64K | același fișier |
| Simbolurile JNI sunt corecte | `Java_ro_oxihybrid_core_NativeLibrary_packetDeflate` exportat | `tools/ci/jni_proof.sh` |
| Modul se încarcă în Arclight 1.16.5 | `OxiHybrid backend: nativ activ (ABI 1)` | `bench/live/vps-2026-12-10T07-58-20Z.txt` |
| Kernelul răspunde când e chemat | `kernel apelat: ... net_stage: 4 octeti incadrati corect` | același fișier |
| Compresia pe bytes de pachet real | 5.24× @1KiB, 3.62× @64KiB (kernel-live) | `bench/live/REZULTAT.md` |

## Cifrele, toate, fără să ascund niciuna

| Unde | Date | Rezultat |
|---|---|---|
| kernel-live (pachete reale) | 1 KiB / 4 KiB / 64 KiB | **5.24× / 1.93× / 3.62×** |
| jni-local (date sintetice, zlib C) | 256 / 1K / 4K / 64K | **0.15× / 0.55× / 0.92× / 0.67×** |

Cele două nu se contrazic: kernel-live comprimă **bytes de pachet Minecraft**
(payload real, redundant), jni-local comprimă un pattern sintetic. Pe date
sintetice Rust nu câștigă. Pe pachete reale câștigă. **Amândouă sunt în repo.**

## Ce NU e dovedit

- **Niciun procent de tick.** spark/MSPT cu și fără kernel, pe serverul
  owner-ului, cu modurile lui: **nemăsurat**.
- **Boții nu se conectează pe VPS** — `write EPIPE`, cauza în curs
  (protocol-forge / handshake Forge).
- **Modurile owner-ului** nu sunt în repo (regulă: moduri terțe nu se commit),
  deci toate măsurătorile sunt pe server gol sau pe pachetul din repo.

## Cum se reproduce dovada JNI, de oriunde

```bash
bash tools/ci/jni_proof.sh
```

Ia singur JDK-ul (PyPI) și zlib (GitHub), compilează, rulează, scrie rechinul
în `bench/live/`. Nu atinge niciun server.

## Ce ar trebui făcut mai departe

1. Rulat `measure-vps` **o dată**, din buton, cu `--mods-from` directorul
   owner-ului → singurul procent care contează.
2. Dacă boții tot cad: măsurat cu jucători reali sau cu spark-ul din server.
