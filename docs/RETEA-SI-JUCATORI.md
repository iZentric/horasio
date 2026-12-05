# Rețeaua: 72% din problemă, și ce am făcut în Rust

## De unde vine cifra

`bench/tick_ledger.c` a numărat un tick complet pe cinci categorii. La
**300 de jucători**, rețeaua e **72,3%** din tot ce aruncă serverul pe tick.
La 100 de jucători e 47,1%. Restul — coliziuni, snapshot-uri, cuptoare, AFK —
e sub 25%.

Deci dacă obiectivul e „mai mulți jucători", ăsta e fișierul care contează:
`native/kernels/net_stage/`.

## Ce face un server azi

Pentru fiecare jucător, la fiecare tick, un buffer nou:

```java
byte[] payload = new byte[estimate];   // obiect nou, la fiecare tick
writeChunkData(payload);               // umple-l
// bufferul devine inaccesibil imediat ce pachetul e pus în coadă
```

La 300 de jucători și 20 de tick-uri pe secundă: **18 000 de buffere pe
secundă**, alocate și aruncate, la infinit.

## Ce face `net_stage`

Fiecare conexiune are un `PacketSink`: un `Vec<u8>` alocat **o dată**, la
conectare, cu o capacitate aleasă atunci. La fiecare tick, `begin_tick()` mută
cursorul la zero și păstrează capacitatea. Umplerea scrie în memorie pe care
conexiunea o deține deja.

**Nimic nu devine gunoi, pentru că nimic nu e creat în timpul tick-ului.**

Nu e „GC dezactivat". E GC-ul care nu are ce colecta pe calea asta — singura
versiune a promisiunii care rezistă pe un server încă jumătate Java.

## De ce în Rust și nu în Java

Pentru că bufferul e exact lucrul la care Rust e mai bun: o arenă de octeți cu
dimensiune cunoscută, fără graf de obiecte, fără identitate, nimic de care un mod
să țină o referință. În momentul în care un buffer trebuie *văzut* de cod Java,
trebuie să fie un obiect Java, iar `byte[]` e cea mai ieftină formă a lui — API-ul
de aici ia `&[u8]` la graniță și copiază o dată.

## Măsurat

`bench/netstagesim.c` — aceeași logică în C, rulată:

| Jucători | azi | după | alocări |
|---|---|---|---|
| 20 | 0,08 MB/s | ~0 | 72 000 → **2** |
| 100 | 0,38 MB/s | ~0 | 360 000 → **2** |
| 300 | 1,15 MB/s | ~0 | 1 080 000 → **2** |

**Două alocări, indiferent de numărul de jucători.** Ăsta e tot câștigul.

## Cadrul pachetului, fixat byte cu byte

`lungime (4 octeți LE) | payload | sumă de control (1 octeț)`

Vectorii de aur verifică șirul exact (`02000000aabb65` pentru payload `AABB`),
lungimile, refuzul la depășirea capacității, și că un refuz nu scrie nimic.

## Bug-uri găsite scriind asta

1. **Verificare greșită a mea**: am asertat că rata de octeți rămâne constantă
   la creșterea jucătorilor. Fals — mai mulți jucători înseamnă mai multe
   pachete. Ce rămâne constant e numărul de **alocări**. Prins rulând.
2. **Buffer neinițializat**: vectorii de aur foloseau un tablou pe stivă
   nememorat, deci o mutație care șterge suma de control trecea din noroc. Un
   test al cărui rezultat depinde de memorie neinițializată nu e test.
3. **Căutătorul de mutații** nu se uita în `cases` pentru fișierul ăsta, deci
   trei mutații reale erau raportate ca prinse fără să fie.

## Ce NU se pretinde

Niciun număr de milisecunde. Niciun jucător-per-nucleu. Alea cer un server
bootat cu `spark`, care nu există aici. Ce se pretinde și se testează e mai
îngust: calea de staging alocă un număr fix de ori, indiferent câte pachete
stagează, și produce aceiași octeți ca scriitorul de referință.

## Următorul pas

Învelișul JNI (`jni.rs`) și bucla Java care ține un sink per conexiune. Apoi,
singura măsurătoare care contează: `spark` pe un server bootat.
