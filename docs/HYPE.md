# Ce se întâmplă, și prin ce e al nostru diferit

---

## Azi, pe un hibrid normal

Intri pe server. E frumos. Ai mașini, arme, mobile, un oraș întreg.

Apoi se strâng oameni. La 60 e bine. La 90 începe să scârțâie. La 120 serverul
se îneacă: tick-ul depășește 50 ms, lumea îngheață o clipă, apoi iar, apoi iar.
GC-ul se trezește și ține totul oprit 73 de milisecunde. Nimeni nu știe de ce.
Se dă vina pe moduri — „mașinile sunt grele". Nu mașinile sunt grele.

Serverul stă de vorbă cu fiecare lucru din lume, unul câte unul, de o mie de ori
pe secundă. Fiecare entitate întreabă de fiecare altă entitate. Fiecare jucător
primește tot ce se mișcă. Fiecare bloc se citește prin trei straturi de obiecte.

Nimeni nu a măsurat niciodată *unde* se duce timpul. Se ghicește. Se pune un mod
de la cineva care a ghicit și el. Merge puțin. Apoi iar.

---

## Ce facem noi

**Întâi măsurăm.** Nu ghicim. Avem profilul: 38 de metode, 40,5% din tick.
Știm exact ce arde.

**Apoi tăiem unde nu se poate câștiga.** 8,5% din tick e matematică din JVM și
citire de obiecte Java. Acolo nu intrăm. Pierdem timpul dacă intrăm.

**Apoi copiem, nu inventăm.** Tot ce s-a dovedit deja în Rust — de la Ferrite,
Horizon, ferrumc, mcrs — se ia așa cum e. Nu rescriem ce e scris.

**Și cel mai important:** Rust nu vorbește cu Java de un milion de ori pe tick.
Vorbește **o dată**. Tot lotul de entități iese din Java, se calculează în Rust,
și se întoarce. O singură trecere, nu un milion de micro-apeluri.

---

## Diferența, într-un tabel

| | hibrid normal | al nostru |
|---|---|---|
| unde se duce timpul | se ghicește | **măsurat, 38 de metode** |
| optimizări | moduri de la alții, după intuiție | **după profil, în ordinea greutății** |
| cod nativ | bucăți ici și colo | **un kernel per straturi fierbinți** |
| trecerea Java→Rust | — | **o dată per tick** |
| ce se întâmplă dacă un mod atinge codul | se strică | **Rust se dă la o parte, modul câștigă** |
| măsurat înainte de livrare | nu | **paritate + viteză, altfel oprit** |
| ce rămâne în Java | tot | **doar ce nu se poate muta** |
| GC | 73 ms pauză | **mai puține alocări, pauze mai scurte** |

---

## Ce se va întâmpla, pe lună

**Săptămâna 1.** Arclight pornește cu toate cele 29 de moduri. Nu presupunem —
încercăm. Dacă nu pornește, tot proiectul se oprește aici și spunem cinstit.
Nu construim pe nisip.

**Săptămâna 2.** Ferrite `cramming` — motorul care calculează unde se înghesuie
entitățile — ajunge în server, adaptat la 1.16.5. Ăsta e locul unde orașul tău
dens chiar arde. O singură trecere per tick.

**Săptămâna 3.** `jni.rs` rescris corect: critical, zero alocări, ID-uri ținute
minte. Și `net_stage` — pachetele — legat la rețea. Aici nu e CPU, e **memorie**:
47% din alocările per tick la 100 de jucători sunt pachete. Memoria aia umple
GC-ul, GC-ul dă pauzele.

**Săptămâna 4.** Măsurat, în aceeași celulă, cu aceiași boți. Un tabel. Dacă nu
bate, se scoate. Fără sentimentalisme.

---

## Ce spunem la final

O propoziție, nu o prezentare:

> **„Serverul duce X jucători, cu modurile tale, fără să se înece."**

X. Un număr. Nu „semnificativ mai bine". Nu „până la". Un număr, măsurat, în
aceeași celulă, cu aceleași moduri.

---

## Ce NU promitem

- **Zero GC.** Nu se poate. GC-ul rulează pe obiecte Java. Se reduce, nu dispare.
- **100% din tick în Rust.** 8,5% e imposibil prin construcție. Restul depinde
  de măsurători.
- **Modurile rescrise.** Nu le atingem. Rămân Java, rămân ale tale.
- **Că merge din prima.** Probabil nu. De asta măsurăm.

---

## Ce ne face diferiți, într-o frază

Hibridul normal **pune moduri peste un server**. Noi **măsurăm unde arde, tăiem
ce nu se poate, și mutăm în Rust doar ce câștigă** — cu regula că modul tău
câștigă mereu în fața optimizării.
