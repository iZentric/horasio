# Poarta: fără „înainte" nu există „după"

Starea la 2026-12-10. Scris aici ca să nu depindă de memoria nimănui.

## Ce lipsește

| # | Ce | Stare |
|---|---|---|
| 1 | MSPT p50 / p95 cu jucători | **nu există** |
| 2 | top 10 metode după self time | **nu există** |
| 3 | numărul de jucători la profilare | **nu există** |

## De ce nu există

- `spark.lucko.me` → HTTP 000 din sandbox. Domeniul e în afara rețelei permise
  agentului, deci nici descărcare, nici citirea unui link de profil.
- boții Node nu trec de login pe Forge/Arclight:
  `HOLD_JSON {"joined":1,"still_connected":0,"lost":20}`. Documentat în
  `docs/PROBLEMA-BOTI.md`, nereparat. Nu se mai încearcă în buclă.

## Regula, când cifrele apar

O metodă cu self time mare e **candidată la testare**, nu la portare și nu la
păstrare. Clasificarea „lot de bytes" vs „apel mic" se face din numele și codul
metodei, deci **decide ce se testează, nu ce rămâne**. Ce rămâne se decide doar
prin măsurătoarea cu și fără X, pe serverul real. O metodă bănuită „bună pentru
Rust" care nu trece poarta se scoate la fel de repede ca una bănuită „rea". Din
`bench/results/kernel-java-vs-rust.txt`, măsurat:

```
java scalar   33.10 ms
rust scalar   56.38 ms   (0.59x vs java)
rust batched  38.13 ms   (0.87x vs java)
```

Rust a pierdut pe apeluri mici și dese. A câștigat pe loturi de bytes
(packet-1KiB 5.24x, chunk-64KiB 3.62x). Deci din top 10, candidat real e doar
ce **iterează un lot într-o singură trecere**: compresie, serializare de chunk.
Un lookup chemat de milioane de ori nu devine mai rapid fiindcă e scris în Rust.

## Poarta, formulată mecanic

    dacă MSPT p50(cu X) > MSPT p50(fără X)  →  X se scoate, nu se apără

Asta nu e o promisiune. E testul care a prins deja o regresie reală: contorul de
coliziuni a costat 0.053 → 0.134 ms p50 și a fost scos din calea fierbinte.
