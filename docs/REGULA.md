# Regula absolută

> „Mohistul nostru, cel care va câștiga, trebuie să fie mai bun decât orice
> hibrid. Și chiar mai bun decât Fabric normal."

Scrisă ca test, în `bench/lineup/rule.py`, pentru că o regulă care trăiește
doar într-o conversație e o regulă pe care nimeni nu o poate pierde.

## Ce înseamnă „mai bun”, exact

1. **Build-ul nostru trebuie să fie în măsurătoare.** Absența nu e victorie.
   Runda 1 a liniei (2026-12-07) a picat aici: `oxihybrid` nu avea niciun rând.
2. **Strict mai bun decât fiecare rival**, pe CPU per jucător: intervalul nostru
   `[min, max]` trebuie să fie în întregime sub intervalul lui. Dacă intervalele
   se suprapun, rezultatul e „nearătat”, nu „aproape”. Proiectul a publicat deja
   0,31 % și 0,46 % pentru aceeași configurație în aceeași după-amiază — o
   diferență mai mică decât împrăștierea rulărilor nu e o diferență.
3. **Strict mai bun decât Forge simplu.** Vanilla e podeaua. Un jar cu mod în el
   care nu bate un Forge gol nu și-a câștigat locul.
4. **Fără regresie pe pornire și RAM.** Un server rapid care pornește în patru
   minute nu e „mai bun”. Pornirea și RAM-ul nu au voie să fie mai rele decât
   ale celui mai bun rival, dincolo de împrăștierea rulărilor lui.

## Despre „Fabric normal”

Fabric **nu are ediție 1.16.5 pentru server cu moduri Forge**. Fabric e alt ecosistem
de moduri; un client Fabric nu se conectează la un server Forge și invers. Deci
„mai bun decât Fabric” se poate însemna doar un lucru verificabil:

- **Fabric 1.16.5 server, gol, fără moduri** — ca podea de performanță (cât costă
  un server fără nimic din ecosistemul Forge), și
- **Paper 1.16.5** — serverul Bukkit cel mai optimizat, pentru partea de pluginuri.

Amândouă sunt candidate legitime de comparație și le pot adăuga în linie. Ce nu
pot promite: că un server Forge+moduri va fi „mai bun” decât un Fabric gol pe
același hardware — un server gol câștigă aproape orice comparație de CPU, pentru
că nu are ce calcula. Dacă regula trebuie citită literal («mai bun decât Fabric
gol»), atunci criteriul nu poate fi CPU per jucător, ci **cost per jucător la
aceleași funcționalități** — și asta se măsoară cu aceleași moduri pe amândouă,
ceea ce Fabric 1.16.5 nu poate rula.

## Starea de azi

`bench/lineup/2026-12-07/rule.txt`:

```
REGULA NU E ÎNDEPLINITĂ: build-ul nostru nu e în măsurătoare.
Clauza 1 pică. Un server care nu a rulat nu poate fi „mai bun”.
```

Runda următoare adaugă `oxihybrid` (Arclight 1.0.25 + modul nostru, variantele
stock și rust, trei rulări fiecare) în aceeași linie, pe aceeași mașină. Atunci
regula are ce judeca — și poate fi pierdută.
