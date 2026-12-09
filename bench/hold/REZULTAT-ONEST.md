# Rezultatul, fără împodobire

Toate cifrele: `bench/hold/mf-2026-12-09T*.txt`. Aceeași mașină (4 nuclee),
aceiași boți, aceeași lume, 120 s per treaptă, 4 GB heap.

## Ce e măsurat solid

| | Jucători | CPU | RAM | Boot |
|---|---|---|---|---|
| **CatServer + cele 9 moduri ale tale** | **60 ținuți** ✅ | 1,3 nuclee | 3,5 GB | 68–92 s |
| **CatServer + moduri + Rust** | **100 ținuți** ✅ (o rulare) | 1,7 nuclee | 3,96 GB | 80 s |

**Rust rulează.** Dovada din propriul lui log, în receipt:
```
rust: INFO: OxiHybrid backend: nativ activ (ABI 1)
```
Nu „încărcat". Nu „prezent". **Activ, ABI 1** — biblioteca s-a încărcat și a
răspuns cu versiunea de interfață așteptată.

## Ce NU e măsurat, și de ce

**Rust nu are încă un efect măsurabil.** Și motivul nu e Rust.

Aceleași condiții, două rulări la rând:

```
catserver-mods, 100 ceruți → 69 ținuți
oxihybrid,      100 ceruți → 50 ținuți      (rularea A)

oxihybrid,      100 ceruți → 100 ținuți     (rularea B, cu o oră înainte)
```

**Aceeași configurație, rezultate de la 50 la 100.** Diferența dintre „cu Rust"
și „fără Rust" e mai mică decât diferența dintre două rulări ale aceluiași lucru.
Deci nu pot spune că Rust ajută. Nici că încurcă. **Zgomotul e mai mare decât
efectul.**

Și consumul confirmă: 1,6 vs 1,7 nuclee, 3958 vs 3962 MB. Indistinguibil.

## Cauza reală a zgomotului — și e o greșeală de metodă

**Boții rulează pe aceeași mașină ca serverul.** 4 nuclee, împărțite între:
- serverul Java (1,5–1,8 nuclee)
- 100 de clienți mineflayer într-un singur proces Node

Când serverul urcă la 1,8 nuclee, boților le rămân 2,2. Când boții se înghesuie
la join, serverul primește mai puțin. **Cele două se încetinesc reciproc**, iar
cine cedează primul depinde de noroc.

De asta Arclight pe server gol a dat 100, apoi 62, apoi 100 — la aceleași
condiții. Nu e serverul. **E instrumentul.**

## Ce trebuie schimbat ca să am un răspuns

1. **Boții pe alt proces, cu CPU fixat** (`taskset`): serverul pe nucleele 0–1,
   boții pe 2–3. Altfel măsor competiția dintre ele, nu serverul.
2. **Sau mai puțini boți, mai multe treceri**: 40 de boți × 5 rulări dă un
   număr cu eroare mică; 100 × 1 dă un număr aleatoriu.
3. Abia apoi diferența „cu Rust / fără Rust" are sens.

## Ce e adevărat acum, fără să mai aștept

**Arclight nu pornește cu modurile tale.** `Critical injection failure`, Mixin.
Nu e o setare. E incompatibilitate la 1.16.5.

**CatServer e singura bază hibridă care pornește cu modurile tale și ține
jucători.** Asta e o alegere măsurată, nu o preferință.

**60 de jucători e cifra pe care o repetă.** 100 e la limită, depinde de noroc.
