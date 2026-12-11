# Cea mai bună optimizare, măsurată

**Server:** CatServer 1.16.5, 0 moduri, 0 pluginuri, 0 jucători.
**Load:** `/forceload add -48 -48 48 48` = 49 chunk-uri reale, generate, luminate, tickate.
**Măsurat:** boot până la `Done`, apoi 120 s idle, apoi `tick` din `/forge tps` prin RCON, CPU și RSS din `/proc`.
**Heap:** 4 GB. **Seed identic** în toate variantele, ca terenul generat să fie același.

| Variantă | Boot | Tick | CPU | RSS |
|---|---|---|---|---|
| A — Aikar G1 (referința de azi) | 198 s | 15.94 ms | 171 % | 4719 MB |
| B — ZGC | 162 s | 17.52 ms | 213 % | 11981 MB |
| C — Aikar, view 6 / sim 4 | 216 s | 18.68 ms | 153 % | 4698 MB |
| **D — Aikar fără `-XX:+AlwaysPreTouch`** | **140 s** | **10.12 ms** | 194 % | **2662 MB** |

## Câștigător: D

`-XX:+AlwaysPreTouch` forțează JVM-ul să atingă fiecare pagină din heap la pornire.
Scoate-l și:

- **boot −29 %** (198 s → 140 s)
- **tick −37 %** (15.94 ms → 10.12 ms)
- **RSS −44 %** (4719 MB → 2662 MB)

Trei axe, o singură schimbare, niciun compromis. Aplicat în `tools/ci/vps_measure.sh`.

## Ce a pierdut, și de ce

**ZGC (B):** 12 GB RSS pentru un tick mai prost. `-XX:+ZGenerational` nici nu există pe
JDK 17 — a apărut în 21. Pe heap mic ZGC nu are unde să-și amortizeze barierele.

**view 6 / sim 4 (C):** mai lent, nu mai rapid. Lumea tot generează la fel, iar
`simulation-distance` nu schimbă chunk-urile forceloaded — schimbă doar cât de departe
tick-uiește AI-ul, iar aici nu există AI. Pe un server cu jucători ar conta; aici nu.

## Ce NU s-a dovedit

Nimic despre moduri. `bench/lineup/srv-live/` e în `.gitignore` (58 MB de jar-uri terțe),
deci pe runner există doar cele 15 moduri cu URL în manifest, din 29. **A/B-ul pe pack-ul
complet poate rula doar pe mașina unde e pack-ul.**

## Receipt

`bench/live/OPTIMIZE-LAST.txt` — rularea din care vin cifrele.
`bench/live/last-*.log` — boot log-ul fiecărei variante.
