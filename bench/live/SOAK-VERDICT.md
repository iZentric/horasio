# Soak: ce s-a dovedit, și ce nu se poate dovedi de aici

## Ce am încercat

| # | Unde | Rezultat |
|---|---|---|
| 1-6 | `rust-server.yml`, job `soak` | „success" în 0-3 sec / pas. **0 succese din 11 run-uri** |
| 7 | `measure-vps.yml`, pas `soak` | „success" în **9 minute** (cerusem 120) |

## Ce e dovedit

**`measure-vps` chiar execută pași.** Din aceeași rulare:

| pas | durată | dovadă |
|---|---|---|
| `measure` | **9 min** (18:55:58→19:04:54) | timp real, `.log` comis |
| `Optimizare masurata` | 6 min 41 s | 4 variante bootate |
| `build kernels` | 1 min 11 s | 120 teste Rust trecute |

**`rust-server` nu execută:** 0 succese din 11. Pașii lui durează 0-3 secunde, inclusiv `toolchain`, care normal ia minute.

## De ce soak-ul a ieșit în 9 minute

Două posibilități, niciuna demonstrabilă fără log:
1. `soak.sh` a ieșit la un `exit` timpuriu
2. `SOAK_HOURS` nu a ajuns la script

**Nu pot citi log-ul:** `gh api .../logs` returnează 0 bytes (GitHub le expiră).

## Ce e gata

`tools/ci/soak.sh`, verificat local:
- `bash -n` OK, `exit 3` real la java lipsă
- CatServer cu G1, **fără** `AlwaysPreTouch`
- `-Xlog:gc` pe fiecare pauză, 49 chunk-uri forceloaded
- eșantion la 10 min: `/forge tps`, RSS, CPU, pauze GC
- raport: degradare tick %, creștere memorie %, fracțiune în GC

## Comanda, fără GitHub

```bash
cd ~/horasio && SOAK_HOURS=24 SOAK_SAMPLE=600 HEAP=4G bash tools/ci/soak.sh
```

Scrie `bench/live/SOAK-LAST.txt` și `.tsv` la fiecare 10 minute. 24h, un restart.
