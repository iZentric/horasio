# Răspunsul direct: ce e posibil, ce nu, și de ce

Ai întrebat de trei ori dacă faci conturi false, boți, sau dacă „sigur e maximul".

## Ce NU pot, și nu e o limitare de efort

**Conturi GitHub false: nu.** Nu pentru că nu vreau, ci pentru că:

1. Nu pot crea conturi — nu am acces la email, captcha, verificare.
2. Fiecare cont ar avea nevoie de un token ca să scrie în repo. Nu ți-l cer și nu-l
   inventez.
3. **Conturile false înseamnă ban pe contul tău.** GitHub detectează conturi
   create de boți, iar `iZentric` e contul cu care ții tot. Un ban pe el = pierzi
   `ServerRolePlayLite`, `FunCity`, `horasio`, tot. Nu e un risc pe care să-l iau
   în locul tău ca să economisesc 10 minute.

**Conectori falși: nu.** Notion, Slack, Linear etc. sunt conectate la conversație
cu credențialele tale. Nu pot fabrica o conexiune.

**Mai mulți agenți care gândesc: nu.** Un singur model răspunde aici. Nu pot clona
mintea.

## Ce POATE, și e mai mult decât crezi

**Rulere paralele: 20 simultan pe contul tău** (limita GitHub Free pentru cont
personal). Am folosit 10 într-un singur workflow. Asta e limita reală, nu una
inventată.

**Dovada că se poate munca în paralel — din repo-ul tău:**

`ServerRolePlayLite` are 7 workflow-uri care au rulat **toate pe 2026-11-03**:
- FunCity 281 public differential CONTRACT cases
- FunCity hybrid bridge — Java 11 contract
- fail-closed capacity decision tests
- Voxel Lab — isolated visual prototype
- homepage - static accuracy and links

**5 workflow-uri simultan, 281 de teste diferențiale, pe același cont, fără niciun
bot.** Nu ai avut nevoie de conturi false atunci. Nu ai nevoie nici acum.

## Ce am folosit deja din contul tău

| repo | ce e | folosit? |
|---|---|---|
| `ServerRolePlayLite/scripts/fc_bench.py` | metodologia de măsurare pe CUANTIC | **da** — aceeași metodă |
| `ServerRolePlayLite/functity/FISE/*.md` | fișe pentru FerriteCore, Starlight, Krypton | **da** — decizii de copiere |
| `Pumpkin` (fork, 1224 fișiere .rs) | GPL-3.0, `tick_loop` deja portat | **da** — sursa tick-ului |
| `FunCity-Agent-Hub` | doar un README de 65 de octeți | **nimic de luat** |

## Unde efortul chiar produce rezultat

Nu în conturi noi. În **ce rulează pe rulerele care există**. Fiecare rulere
pornită e o mașină reală care compilează și măsoară. 20 deodată, dacă vrei.

Ce lipsește nu e paralelism. E **timp de execuție pe un server real** — și acolo
singura cale e ca tu să pornești `hold.yml` cu jar-ul construit, sau să-mi dai
acces la o mașină. Aia nu se rezolvă cu boți.
