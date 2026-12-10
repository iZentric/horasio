# Serverul e pornit

**Adresa: `169.58.65.236:25580`**

- Minecraft **1.16.5**, Forge + Arclight
- deci merg **moduri si pluginuri** in acelasi server
- `online-mode=false` — intra orice launcher, fara cont premium
- **fara whitelist** — intri fiind primul
- modul Rust OxiHybrid incarcat (`nativ activ (ABI 1)`)

## Ce e in el

| | |
|---|---|
| boot | 133s |
| pid | 2060020 |
| direct | `/home/mcrunner/oxi-measure-2026-12-10T11-11-56Z` |
| log | `.../server-cu-rust/stdout.log` |
| jar com/mojang | 0 (curat) |
| jar net/minecraft | 0 (curat) |

## Cum se opreste

```bash
kill -- -2060020
```

## Cum se reporneste

```bash
gh workflow run measure-vps.yml --ref arena/2d96bd1f-horasio -f serve=cu-rust
```

## Ce e viu din Rust, dovedit pe serverul asta

```
[OxiHybrid/native] afk_idle: kernel apelat: decizie AFK pe tot lotul,
                   o singura intrare JNI pe tick
OxiHybrid kernel: 4 jucatori de proba, 3 decizii AFK si 1 in gratie;
                  net_stage: 4 octeti incadrati corect si parsati la intoarcere
```

Adica: JNI-ul **ruleaza pe server real cu jucatori**, nu in laborator.
Semnatura se verifica la fiecare apel (`ABI 1`), iar daca semnatura nu se
potriveste, codul cade pe Java si scrie de ce — nu crapa serverul.
