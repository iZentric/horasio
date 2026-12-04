# Hot path-uri — ce e lent, măsurat

**Regulă: nimic nu trece în Rust înainte să apară aici cu un procent.** Sub 2% din tick = nu merită traversarea JNI.

**Stare: gol intenționat.** Se completează după profilarea reală. Un tabel plin cu ghicitori e mai rău decât unul gol.

---

## Cum se completează

1. Rulezi serverul cu 25 boți, 10 minute, cu `spark`.
2. `spark profiler --timeout 600` sau `/spark profiler start` din joc.
3. Expamplezi arborele, notezi fiecare metodă ≥2%.
4. Completezi rândul.

---

## Tabel

| # | Metodă / call site | self % | total % | Categorie | Plafon câștig | Candidat Rust? |
|---|---|---|---|---|---|---|
| | | | | | | |

**Categorii:**
- `(1) Java-fixable` — structură de date proastă, boxing, alocare. Se repară în Java, ieftin.
- `(2) Kernel pur` — intrări primitive, ieșiri date. Cel mai bun candidat Rust.
- `(3) Kernel pe snapshot` — are nevoie de starea lumii, dar se poate împacheta în buffer.
- `(4) Graf de obiecte` — identitate de obiect, capabilități, evenimente. **Rămâne în Java.**
- `(5) IO / GC / lock` — nu e problemă de calcul. Rust nu ajută.

**Plafon de câștig** = `1 / (1 - share)`. Exemplu: 50% din tick, făcut infinit de rapid → aplicația devine de 2× mai rapidă. Nu mai mult.

---

## Ce ne așteptăm să vedem (ipoteze, de confirmat)

Acestea NU sunt rezultate. Sunt întrebări pe care le punem profilului.

| Ipoteză | De ce ar apărea | Cum se infirmă |
|---|---|---|
| Tick de block entity (cratițe, cuptoare) | Farmer's Delight are `tile` care ticează | nu apare în spark |
| Dispatch de evenimente Bukkit | fiecare acțiune trece prin stratul hibrid | e sub 2% |
| Căutări Material/EntityType | mapări de nume pe hot path | nu apare |
| Cramming de entități | clasic la 1000+ mobi | nu testăm 1000 de mobi la început |
| Compresie de pachete | Netty, per jucător | e sub 2% la 25 boți |

Prima care se confirmă devine primul kernel. Restul rămân în tabel ca `infirmat`, cu dovada.

---

## Avertisment care se repetă în fiecare raport

Rust taie **CPU**. Nu micșorează **heap-ul JVM** care ține graful de obiecte al lumii. Deci:
- timp de tick: se îmbunătățește
- RAM per jucător: rămâne aproape de bază

Se raportează RSS și heap separat, mereu. Niciodată o medie care ascunde diferența.
