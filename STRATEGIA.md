# Strategia

Una singură. Fără variante. Dacă e greșită, o schimb când o dovedește un
fișier, nu o părere.

---

## Ce facem

**Un jar de mod care intră în joc și mută lucrurile grele în Rust.**

Nu un server nou. Nu o rescriere. Un mod.

Îl pui în `mods/`. Clientul intră cu modul Forge normal, neatinse. Serverul
rulează Arclight sau CatServer, cum merge azi. Modul nostru se strecoară în
locurile unde Java e lent și pune Rust acolo.

---

## De ce așa și nu altfel

**Pentru că e singurul drum care nu are o prăpastie la mijloc.**

| Drum | Unde se rupe |
|---|---|
| Server Rust nou | nimeni n-a pus moduri Forge 1.16.5 pe el. Niciodată. |
| Rescriere completă | ani. tu ai o lună. |
| **Mod + Rust** | **nimic nu se rupe. Modul e în mods/, ca oricare altul.** |

Modul e exact ce ai cerut: „modurile și pluginurile noastre, modificate un pic
în Rust". Modificate un pic — nu rescrise.

---

## Cele trei lucruri care intră în Rust

Nu toate deodată. În ordinea asta:

**1. Rețeaua** — `net_stage` (gata, 9 funcții native)
Pachetele se scriu în Rust, în buffer propriu, o dată per tick per jucător.
Forge scrie în Java, de trei ori, cu garbage la fiecare. Ăsta e câștigul cel
mai mare și e deja scris.

**2. Entitățile** — `entity_cull` (gata, 7 teste trecute)
Mobii care nu pot fi văzuți nu se mai trimit. Forge trimite tot. Arclight cu
entity activation range taie 30%. Al nostru taie ce nu se vede.

**3. Coliziunea** — `spatial_hash` (gata, 49 teste)
„Cad prin apă" e problema #1279 a lui Arclight. Vine din faptul că Forge și
Bukkit calculează diferit coliziunea. Un singur calcul în Rust, amândouă îl
folosesc.

---

## Ce NU facem, și de ce

- **Nu rescriem lumea.** FerrumC are 2 481★ și tot nu e gata. Nu concurăm.
- **Nu facem Bukkit API în Rust.** PatchBukkit are 233★ și e „early". Pluginurile
  tale merg pe Java prin Arclight. Rust-ul le înlocuiește pe rând, nu pe toate.
- **Nu atingem 1.16.5-ul.** Clientul tău intră cu modul Forge normal. Pachetele
  trebuie identice byte cu byte. Se verifică, nu se presupune.

---

## Cum arată livrarea

**Săptămâna 1-2:** modul intră în Arclight, net_stage rulează. Măsurat cu 30,
50, 80 de boți. Cifra vine din log, nu din gură.

**Săptămâna 2-3:** entity_cull legat. Comparație: Arclight gol vs Arclight + mod.

**Săptămâna 3-4:** spatial_hash. Și benchmark-ul final: Forge gol vs hibrid + mod.

**Dacă iese mai lent decât Arclight gol,** scot kernelul. Nu apăr o idee care nu
merge.

---

## De ce cred că iese mai repede

Pentru că **nu ghicesc unde e lent.** spark e acum în modlist (1 352★, standardul).
Rulez, mă uit unde se duce timpul, pun Rust exact acolo.

Pumpkin scrie pachetele direct în sink — 13 000 de stele, nu vorbă. Paper încarcă
chunk-urile în alt fir. Horizon ține modurile în sandbox. Iau fiecare idee 1:1.

---

## Riscul, spus dinainte

Arclight poate să nu accepte un mod care înlocuiește rețeaua. E prima încercare.

**dacă nu merge:** CatServer. Are 170 GC pauses la 80 boți, mai puțin decât
Arclight cu 199. Și acceptă moduri.

**dacă nici ăla nu merge:** modul rulează deasupra, nu înăuntru — citește ce
trimite Forge și optimizează ce poate fără să-l atingă. Mai slab, dar merge.

**Trei planuri. Nu unul.** Asta e strategia.

---

## Corectura (2026-12-08, seara)

Proprietarul a văzut strategia și a spus ce era greșit: **Arclight ca fundație e
ca Go în loc de Rust.** Are dreptate. Un proiect care pornește pe Java ca să
ajungă în Rust nu ajunge în Rust: fiecare an îl îndoaie mai departe de țintă.

Ce se schimbă, concret:

**Kernelurile nu mai sunt scrise pentru Java.** `native/kernels/host` definește un
`trait Host` — ce poate un kernel să ceară de la serverul care îl găzduiește:
tick-ul curent, dacă un jucător e conectat, trimiterea unui buffer, dacă un
jucător vede o poziție. Atât. Kernelurile vorbesc cu trait-ul, nu cu JVM-ul.

**Arclight devine primul host, nu fundația.** E o coajă care implementează
`Host` peste JNI. Când apare host-ul Rust, aceeași coajă se scrie în Rust și
kernelurile nu se ating — aceleași teste, aceleași cifre.

**Diferența practică:** dacă rămânem pe JNI, mutarea la Rust înseamnă rescriere.
Cu trait-ul, mutarea înseamnă un al doilea `Host` și ștergerea shim-ului.

Arclight rămâne ce e folosit azi, pentru că e singurul lucru care ține cele 15
moduri. Dar nu mai e direcția. E prima treaptă.
