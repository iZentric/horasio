# HOTPATHS — ce merită portat în Rust

**Stare: tabelul e gol, intenționat.**

Nu există încă un profil. Orice rând scris aici ar fi o presupunere despre ce e lent în tick, iar brieful interzice exact asta: „Start from the profile, not from this table."

## De ce e gol, concret

Profilarea cere un server care bootează. Serverul cere JDK 11 + Gradle + build din sursă. Sandbox-ul în care a fost scris acest fișier nu are niciunul dintre ele, iar descărcarea unui toolchain e blocată la nivel de rețea (`static.rust-lang.org` și `api.adoptium.net` nu răspund; `objects.githubusercontent.com` întoarce 302 cu 0 bytes).

Deci: profilul se face pe mașina proprietarului, cu `spark`, și abia apoi tabelul se completează.

## Ce intră în tabel, și cum

Un rând per metodă care depășește **2% din timpul de tick** — pragul folosit de fast-anything însuși. Pentru fiecare:

| Coloană | Ce înseamnă | Cum se obține |
|---|---|---|
| Metodă | semnătura completă, cu clasă | `spark` / async-profiler, top în flame graph |
| % din tick | ponderea măsurată | profil, nu estimare |
| Clasificare | **kernel pur** / **cere snapshot** / **neportabil** | citind codul |
| Plafon teoretic | `1 / (1 - s)` unde `s` e ponderea | aritmetică, se calculează |
| Cost JNI | apeluri per tick × cost per apel | măsurat după primul kernel |
| Câștig realizabil | plafon − cost JNI − marja de eroare | măsurat whole-tick |

**Plafonul e plafon, nu promisiune.** Legea lui Amdahl: un hotspot de 3% nu poate da niciodată mai mult de 3,1%. Dacă cineva raportează 7% din 3%, ori a măsurat greșit, ori a optimizat altceva.

## Clasificarea, cu exemple

**Kernel pur** — date simple intră, date simple ies, fără stare a lumii:
- funcții de zgomot și densitate pentru worldgen (array-uri de coordonate → array de valori)
- framing, compresie, criptare de pachete (bytes → bytes)
- serializare NBT (structură → bytes)

**Cere snapshot** — citește starea lumii, deci are nevoie de un buffer împachetat înainte de apel:
- coliziune și împingere de entități (poziții + AABB-uri → perechi) ← **singurul kernel scris până acum**
- pathfinding pe grilă (blocuri împachetate → traseu)
- propagare de lumină (array-uri → array-uri)

**Neportabil** — nu merită sau nu se poate:
- orice atinge obiecte Java vii de pe alt thread
- orice depinde de ordinea de execuție a modurilor (Rust n-ar vedea evenimentele Forge)
- alocare de obiecte scurte (Rust n-are ce optimiza; e treaba GC-ului)

## Singurul kernel scris: spatial hash pentru coliziune

Ales **înainte de profil**, ceea ce încalcă regula de mai sus. Motivul e onest: e singurul kernel pentru care am putut verifica contractul de paritate fără un server. Am preferat un kernel corect dovedit pe un caz real decât zero kernel-uri și o pagină de planuri.

Ce s-a măsurat, în `bench/results/kernel-cells-2026-12-04.csv`:

| Scenariu | Configurație | Teste de perechi executate | Respins | Perechi |
|---|---|---|---|---|
| pen-200 (200 mobi la 0.5 blocuri) | per-axă 0.6/1.8/0.6 | **2.838** | **85,74%** | 716 |
| pen-200 | cub 1.8 | 10.528 | 47,10% | 716 |
| pen-500 | per-axă | 7.761 | 93,78% | 1.868 |
| pen-500 | cub 1.8 | 31.604 | 74,67% | 1.868 |
| scattered-500 | per-axă | 123 | 99,90% | 5 |

Perechile găsite sunt identice între configurații — asta e garanția de corectitudine. Doar munca diferă.

**Atenție la citire:** „respins" înseamnă teste de perechi evitate, nu timp economisit. Nu am măsurat nanosecunde; asta cere Rust compilat. A 3,7× mai puține teste înseamnă 3,7× mai puține iterații de buclă, nu neapărat 3,7× mai puțin timp.

**Ce lipsește ca să devină un rând valid de hotpath:** ponderea lui `Entity#collide` în tick. Fără ea, nu știm dacă plafonul e 0,4% sau 40%. Dacă e 0,4%, kernel-ul rămâne oprit și e corect așa.


---

## Ordinea de atac, decisă 2026-12-06 (nu așteaptă profilul)

Owner-ul a cerut: *"mută maximul în Rust, rapid, fără să strici serverul"*.
Profilul rămâne modul corect de a alege **al doilea și al treilea** kernel. Dar
există o parte din cost care nu depinde de ce e lent, ci de **cât de des se
întâmplă** — și aia poate fi atacată acum, cu date care există deja.

Regula de prioritate, în ordine:

1. **Câte apeluri pe tick** — un kernel chemat de 20 000 de ori/tick costă JNI
   mai mult decât economisește. Deci: batch, mereu.
2. **Cât de mult din tick** — asta cere profil. E pasul următor, nu acum.
3. **Dacă se poate dovedi fără server** — un kernel care are nevoie de un
   server ca să-și dovedească paritatea așteaptă după CI; unul care are nevoie
   doar de vectori de aur se poate face azi.

### Tabelul de atac, cu ce se știe deja

| # | Hotspot | De ce e candidat | Dovada că se poate | Stare |
|---|---|---|---|---|
| 1 | Coliziune entități (`spatial_hash`) | peste 1000 de entități: 5,36× mai rapid, 97% teste evitate | vectori de aur + holdout, 18/18 | **făcut** |
| 2 | Cuptor Farmer's Delight (`stove_cook`) | numărătoare pe 6 sloturi, per tile entity, per tick | 7 cazuri lit + 4 cool | **făcut** |
| 3 | AFK EssentialsX (`afk_idle`) | o decizie per jucător per tick, în batch | 14 cazuri + batch de 6 | **făcut** |
| 4 | Framing/compresie pachete (`net_stage`) | bytes → bytes, zero obiecte; fiecare pachet, fiecare jucător | paritate pe 1000+ pachete | **făcut (cod)**, nelegat în produs |
| 5 | **Tick-ul de entități per tip** (mob AI decision) | mii de mobi × 20 tick/s. Aici e „multe mașini/entități" din cerință | mobil AI e stare + decizie; decizia pe primitive se poate scoate | **următorul** |
| 6 | **Pathfinding pe grilă** | A* e buclă pură pe int-uri; cerut de mobi care se înghesuie | se poate dovedi cu hărți sintetice, fără server | **candidat puternic** |
| 7 | **Light propagation** | array-uri → array-uri, zero obiecte, per chunk | se poate dovedi cu chunk-uri sintetice | candidat |
| 8 | **Densitate/zgomot worldgen** | coordonate → valori; per chunk, la generare | se poate dovedi fără server | candidat |
| 9 | **Item/entity ticking în masă** | fiecare item entity, fiecare săgeată, fiecare XP orb | cere profil, fiindcă depinde de lume | după profil |
| 10 | Compresie textură/pachet resursă | **nu** — se întâmplă o dată la login, nu per tick | — | respins |
| 11 | Gestionarea texturilor | **nu** — e parte de client, rulează la jucător | regula din `TOT-RUST-PUR.md` | respins |

Ultimele două rânduri sunt acolo intenționat: când owner-ul cere „și texturi din
moduri", răspunsul e că texturile se încarcă o dată pe client și nu costă nimic
pe server. Ce costă, la multe moduri încărcate, e **memoria de metadata** —
rezolvabilă prin nu a ține în RAM ce nu se folosește, nu prin Rust.

### Ce înseamnă „multe mașini și entități" în cod

Cerința owner-ului, tradusă în trei lucruri măsurabile:

| Cerință | Ce se măsoară | Unde se vede |
|---|---|---|
| puțin consum cu mulți jucători | RSS la repaus + RSS cu N boți | `tools/ci/ram_matrix.py`, extins cu `--players` |
| multe entități | MSPT la N entități, înainte/după kernel | bench de tick, după profil |
| multe moduri (texturi, metadata) | RSS cu N moduri încărcate | boot cu moduri, RSS după `Done` |

Primele două sunt deja instrumentate parțial. A treia nu e deloc — și e cea care
contează pentru „moduri multe puse pe viitor".
