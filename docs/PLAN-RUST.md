# Ce mutăm în Rust, în ordinea în care merită

Regula ta: **performanță maximă fără să strici vanilla-ul și compatibilitatea cu
modurile.** Alegerile de mai jos sunt ordonate după ăsta — cât câștigi, cu cât
risc, și cât de repede afli dacă a meritat.

## Ce nu se atinge niciodată (constrângerea)

Un client Forge 1.16.5 normal, cu moduri normale, trebuie să intre, să joace și
să iasă. Deci rămân în Java, indiferent de câștig:

- registrele și ID-urile (blocuri, itemi, entități)
- protocolul de rețea, handshake-ul de login, formatul de pachete
- formatul salvării lumii (NBT, regiuni)
- încărcarea modurilor (FML), evenimentele Forge, contractul Bukkit

Ce se poate muta: **calcul pur pe date primitive**, apelat în batch. Nimic din
ce ține de lume nu trece granița în obiecte.

## Ordinea, cu motivul

| # | Ce | De ce acum | Risc | Stare |
|---|---|---|---|---|
| 1 | **AABB pe tick** (coliziuni, `getEntitiesWithinAABB`) | kernelul există, are paritate cu Java, e cel mai fierbinte calcul pur din vanilla. Singurul lucru care lipsește e să fie *apelat*. | mic: ieșirea e verificată cu oracle Java la fiecare rulare | scris, **necablat** |
| 2 | **Rețea** (comprimare + serializare) | 72 % din timpul de tick era rețeaua, măsurat de noi | mediu: nu atinge protocolul, doar cum se compune bufferul | kernel scris, **nelegat la pipeline** |
| 3 | **Pathfinding** | cel mai scump lucru la mobi mulți; complet izolat (grilă → drum) | mic: nu atinge lumea, primește o grilă | kernel nou |
| 4 | **Generare chunk (noise)** | matematică pură, fără lume | mic, dar se vede la pornire, nu la jucători | kernel nou |
| 5 | **Iluminare** | recalcul la fiecare plasare de bloc | mediu: trebuie comparat bit cu bit cu vanilla | kernel nou |

Fluidele și redstone-ul **nu** intră: mutarea lor înseamnă rescrierea logicii, iar
acolo „optimizarea" schimbă jocul. Un server mai rapid care rulează altfel nu e
optimizat, e alt server.

## De ce rust pe fiecare hibrid, nu doar pe al nostru

Jar-ul de mod e același fișier pe orice server Forge 1.16.5. Deci optimizarea
rulează oriunde se încarcă modul — Arclight, CatServer, Forge simplu — fără un
build per server. Ce diferă per server e doar **dacă modul se încarcă**, și asta
e verificat în lineup: fiecare celulă `rust` trebuie să arate un kernel apelat.

## Ce s-a stricat și s-a reparat azi, pentru că era chiar cauza

Biblioteca nativă era împachetată, dar manifestul numea **una** din patru, iar
sonda încărca doar pe cea numită. Adică: Rust prezent în jar, trei sferturi din el
inert, iar `backend: native` putea apărea fără ca vreun kernel să ruleze vreodată.
Acum manifestul numește toate patru, sonda le încarcă pe toate, iar logul spune
câte au intrat (`incarcat: 4/4 biblioteci`).

Al doilea lucru reparat: **nimic nu compila Java-ul înainte de CI**. Verificările
de reguli spuneau ele însele „NEVERIFICAT AICI: compilarea Java". `tools/ci/javac_check.sh`
compilează acum modul cu un stub de Forge, în două secunde, local.
