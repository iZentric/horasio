# Decizia: pe ce hibrid construim

**Data:** 2026-12-09
**Întrebarea owner-ului:** care hibrid nu ne va încetini proiectul pe viitor.
**Răspuns: Arclight.** Și, fiindcă OxiHybrid *este* Arclight plus modul nostru,
asta înseamnă că baza pe care construim e deja cea corectă.

---

## Criteriul nu a fost viteza. A fost cine mai mișcă.

Am comparat cele trei după un singur lucru care contează pe termen lung: dacă
proiectul din spate mai merge. Nu cât de repede e azi — cât de repede putem
repara ce se strică mâine.

| | CatServer | Arclight | OxiHybrid |
|---|---|---|---|
| ultimul push | 2026-02-25 | **2026-12-02** (acum 7 zile) | al nostru |
| ultimul release | 23.05.26 (2023-05-10) | **Dipper/1.1.0-SNAPSHOT** (2026-11-05) | al nostru |
| release-uri în ultimele 3 luni | 0 | **3** | — |
| issues deschise | 90 | 426 | — |
| stele | 2052 | 2083 | — |

CatServer: ultimul release real e din **mai 2023**. Codul a fost atins ultima
dată în februarie 2026, dar nu a produs niciun release de atunci. E un proiect
care încă respiră, dar nu mai crește.

Arclight: release-uri în septembrie, octombrie și noiembrie 2026. Push acum
șapte zile. E singurul dintre cele trei care se mișcă.

## De ce asta decide, și nu benchmark-ul

Toate cifrele de mspt pe care le avem sunt măsurate pe **diferențe mai mici
decât zgomotul propriei măsurători** — vezi `docs/TABEL-PROBLEME.md`, unde
delta dintre două rulări ale aceleiași configurații e de trei ori mai mare decât
delta dintre variante. Pe un astfel de semnal nu poți alege un server.

Dar un lucru se vede fără nicio măsurătoare: **dacă baza moare, tot ce am
construit deasupra moare cu ea.** Fiecare patch pe care îl facem pentru Arclight
are un upstream care îl poate absorbi sau înlocui. Fiecare patch pe CatServer
e o modificare într-un cod care nu mai primește fix-uri de securitate și nu va
avea niciodată 1.20.

Pentru un proiect care vrea să ajungă la propriul motor, baza trebuie să fie
una care se mișcă, ca să putem fura din ea în timp ce mergem.

## Ce înseamnă concret

1. **Arclight 1.16.5 (1.0.25) e baza.** OxiHybrid e definit ca „Arclight +
   modul nostru", nu ca un fork separat. Un singur upstream de urmărit.
2. **CatServer rămâne doar ca martor.** A bootat cu modurile owner-ului când
   Arclight nu o făcea, deci rămâne în tabel ca dovadă că modurile *pot* rula.
   Nu mai investim în el.
3. **Blocajul de boot al Arclight e reparat, nu ocolit.** `BreakBlockGoalMixin`
   pierdea o instrucțiune în fața lui ModernFix. Fix-ul e o cheie publică
   ModernFix (`mixin.bugfix.remove_block_chunkloading=false`), scrisă de
   `tools/ci/hybrid_mod_fixes.py` înainte de boot. Nu patch-uim jar-uri: un jar
   patch-uit merge o dată și putrezește.
4. **Dacă Arclight bootează cu modurile, „blocat" dispare din tabel** pentru
   două din trei rânduri, și rămâne un singur hibrid de întreținut.

## Ce rămâne neadevărat până la dovadă

Decizia de mai sus e despre **cine rezistă în timp**, nu despre viteză. Nu am
dovedit încă faptul că Arclight bootează cu cele nouă moduri după fix — rularea
care verifică asta e în curs. Dacă pică, nu schimbăm alegerea: reparăm, pentru
că alternativa e un proiect mort. Dacă reușește, tabelul se simplifică la un
hibrid și întrebarea „pe care construim" dispare.

**Nu s-a dovedit nimic despre Rust.** Niciun experiment nu a avut kernelul pe
calea de tick ȘI jucătorii conectați în același timp. Decizia asta nu schimbă
asta și nu pretinde că o face.
