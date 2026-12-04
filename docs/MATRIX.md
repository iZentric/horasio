# Bake-off: care bază hibridă o alegem

**Regula:** nu alegem după reputație. Construim, bootăm, măsurăm, notăm. Fiecare rând are dovadă.

**Scor:** compatibilitate 40% · stabilitate 30% · performanță 20% · mentenanță 10%

---

## Candidați (stare verificată 4 dec. 2026)

| Candidat | Repo real | Licență | Branch 1.16.5 | Ultim commit | Stare |
|---|---|---|---|---|---|
| **Tenet** (ex-Mohist) | `TiangongCraft/Tenet` | GPL-3.0 | ✅ | 2025-11-13 | activ |
| **CatServer** | `Luohuayu/CatServer` | LGPL-3.0 | ✅ default | 2024-10-02 | stabil, dar vechi |
| Arclight | `IzzelAliz/Arclight` | GPL-3.0 | branch `1.16` | 2024-05-01 | înghețat |
| Magma | — | — | — | — | **404** |
| Mist / LoliServer | — | — | — | — | **404** |
| Youer | `MohistMC/Youer` | NOASSERTION | ❌ | — | doar 1.21/26.x |

---

## Tabel de măsurători (se completează pe măsură ce rulăm)

| Criteriu | Tenet | CatServer | Arclight 1.16 |
|---|---|---|---|
| Build din sursă, curat | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| Boot fără moduri | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| + Farmer's Delight | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| + EssentialsX | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| Ambele împreună | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| Soak 30 min, 25 boți | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| MSPT p99 @ 25 boți | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| RSS după soak | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| Conflicte Mixin | _necunoscut_ | _necunoscut_ | _necunoscut_ |
| Forge version | 36.2.42 | 36.x | 1.16 |
| JDK | 11 | 11 | 11 |

**Nimic din tabelul ăsta nu e completat.** Se completează doar cu log-uri comise în `bench/results/`. Nu cu impresii.

---

## Criteriu de decizie

Câștigă cine trece primele 5 rânduri cu „da” **și** are cel mai bun MSPT p99. Dacă niciunul nu trece, ne oprim și raportăm de ce — asta e un rezultat valid.

---

## Ipoteze de verificat (nu fapte)

1. Tenet 1.16.5 e mai compatibil, pentru că are fix explicit pentru conflictul Mixin cu Radon.
2. CatServer are tick loop mai bun, pentru că are patch-uri din Paper.
3. Amândouă crapă la fel pe EssentialsX, pentru că stratul Bukkit e incomplet în amândouă.
4. Forge 36.1.0 (modul) vs 36.2.42 (baza) nu cauzează probleme.

Fiecare ipoteză se marchează `confirmat` / `infirmat` cu dovadă, sau rămâne `neverificat`.
