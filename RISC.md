# Ce intră în Rust și ce NU

Scris 2026-12-08, după întrebarea proprietarului:

> „ești sigur că ai pus pe toate aceleași optimizări în Rust? hai să alegem cu cap
> să nu avem probleme pe viitor la moduri și să renun la moduri încet încet"

Întrebarea era corectă. Răspunsul e **nu**: kernelurile nu sunt la fel de sigure, și
**doar unul atinge jocul azi**. Fișierul ăsta e regula de la care nu se derogă.

---

## Starea reală, fără înfrumusețare

| Kernel | Scris | Testat | **Legat la joc** | Atinge jocul? |
|---|---|---|---|---|
| `afk_idle` | ✓ | ✓ | **✓ DA** | doar timestamps |
| `stove_cook` | ✓ | ✓ | ✗ (depreciat) | rețete |
| `entity_cull` | ✓ | ✓ 7 teste | ✗ | ce vede clientul |
| `spatial_hash` | ✓ | ✓ 49 teste | ✗ | coliziune |
| `net_stage` | ✓ | ✓ 9 simboluri | ✗ | pachete |

**Consecința:** câștigul măsurat (2,1×–9,6×) vine din `afk_idle`. Restul nu
contribuie încă. Iar riscul e zero pentru că nimic nu e legat.

**Asta e o stare de tranziție, nu o victorie.** Următorul pas nu e „legăm tot" —
e „legăm pe rând, cu dovada".

---

## Clasificarea pe risc

### Nivel 1 — SIGUR. Se leagă fără frică.

**`afk_idle`** — citește timestamps de activitate, întoarce „e AFK / nu e AFK".
Nu atinge lumea, entitățile, pachetele sau inventarul. Un rezultat greșit =
un jucător marcat AFK prea devreme sau prea târziu. Se vede, se corectează,
nu strică nimic.

**Regulă:** orice kernel care ia numere și întoarce numere, fără să atingă
starea jocului, e Nivel 1. Se leagă direct.

### Nivel 2 — MEDIU. Se leagă doar cu fallback la Java.

**`stove_cook`** — logica de gătit a cuptorului Farmer's Delight. Atinge
**progresul cuptorului**, care e stare de joc. Dacă diferă cu un tick,
mâncarea se gătește altfel.

**Regulă:** un kernel care atinge stare de joc (inventar, progres, temperatură,
timp) trebuie să aibă **calea Java păstrată** și un comutator. Dacă kernelul
refuză (cod negativ), se rulează Java. Nu „sperăm că e bine".

### Nivel 3 — RISCANT. Nu se leagă fără dovada byte-cu-byte.

**`entity_cull`** — decide ce entități se trimit clientului.
**Rupe:** `entityculling` (modul face exact asta — se bat cap în cap),
nametags, orice mod care presupune că o entitate e încărcată pe client,
minimap-uri care arată mobi din afara ecranului.

**`spatial_hash`** — calculează coliziunea.
**Rupe:** vehicule (au collision box propriu), mobilă (CFM), arme (CGM),
orice mod care își definește coliziunea nestandard. O diferență de 1 mm =
jucătorul cade prin podea sau se blochează în perete.

**Regulă:** Nivel 3 se activează **per mod**, cu o listă de excepții.
Dacă modul X e instalat → kernelul tace pentru tipul de entitate al lui X.
Nu global, niciodată global.

### Nivel 4 — FATAL. Nu se atinge.

**`net_stage`** — rescrie pachetele de rețea.

Dacă octeții nu sunt **identici cu ce ar fi scris Java**, clientul:
1. nu se poate conecta,
2. sau se conectează și deconectează la primul pachet prost,
3. sau — cel mai rău — merge dar cu un bug de sincronizare care apare peste
   o oră și nu se poate reproduce.

**Regulă:** Nivel 4 nu se activează **niciodată** pe un server cu moduri
până nu există un test care compară octet cu octet ieșirea Rust cu ieșirea
Java, pe trafic real, pe fiecare tip de pachet. Fără acel test, kernelul
rămâne scris și nelegat. **Asta e ordinea corectă, nu invers.**

---

## Regula de aur

> **Niciun kernel nu se leagă la joc înainte de a fi dovedit că nu schimbă
> rezultatul. Iar dacă îl schimbă, se scoate — nu se „ajustează modul".**

Proprietarul a spus clar: **nu vrea să renunțe la moduri încet, încet.**
Deci prioritatea nu e viteza. Prioritatea e: **serverul să rămână al lui.**

---

## Ce se întâmplă dacă un kernel rupe ceva

Ordinea de reacție, scrisă dinainte ca să nu se decidă în panică:

1. **Se scoate kernelul** din build (comutator, nu revert de cod).
2. **Se scrie în `PROBLEME-SI-RUST.md`** ce s-a rupt, cu logul.
3. **Se măsoară din nou** fără el, ca să știm ce am pierdut.
4. Se reia doar cu un test care dovedește că nu se mai întâmplă.

**Nu se negociază:** modurile bat optimizarea. Dacă `spatial_hash` rupe
mobilă, mobilă rămâne și kernelul pleacă.

---

## Ce urmează, în ordine

| Pas | Ce | De ce |
|---|---|---|
| 1 | Verifică că `afk_idle` nu schimbă nimic | e singurul legat; trebuie dovedit |
| 2 | Test octet-cu-octet pentru `net_stage` | fără el, Nivel 4 nu se atinge |
| 3 | Listă de excepții per mod pentru `entity_cull` | să nu bată `entityculling` |
| 4 | Test coliziune: mod vs vanilla, aceeași poziție | înainte de `spatial_hash` |

**Niciun pas nu se sare.** Fiecare are un fișier care dovedește că s-a făcut.
