# Intri tu pe server în timpul testelor: „IP-ul fantomă”

*Răspunsul scurt: da, se poate — și nu cu un IP inventat, ci cu o adresă
publică pe care GitHub o deschide pentru câteva minute, cu un tunel pornit din
runner. Mai jos e exact ce trebuie să dai click, ce vei vedea, și ce poate
merge prost.*

## De ce nu se poate „un IP fantomă” pur și simplu

Un server de Minecraft ascultat pe un runner GitHub stă pe o mașină care nu are
adresă publică: e în spatele NAT-ului GitHub, nimeni din afară nu poate iniția o
conexiune către ea. Deci nu există un IP pe care să-l pui în client. Ce există
sunt două variante oneste:

1. **Tunel** (recomandat): serverul se conectează el în afară, la un serviciu de
   tunel, iar tu primești o adresă gen `nume.tunel.example:25565` pe care o pui
   în client. Traficul merge prin tunel. E adresa pe care o vezi tu; „fantomă”
   e doar pentru că nu e IP-ul nostru și moare când închidem.
2. **Port deschis** (ner recomandat): GitHub Actions nu permite deschiderea unui
   port inbound către internet, deci varianta asta nu există pe runner.

## Ce am făcut deja

Am avut un workflow de tunel (`tunnel.yml`, rulat pe tag-urile v0.1 și v0.2).
A fost **șters de pe branch-ul curent** într-o curățenie anterioară, dar
istoricul îl are în continuare în tag-uri. Îl readuc, cu o schimbare de fond:
nu mai pornește un server gol, ci **serverul tău real** — CatServer + cele 9
moduri + pluginurile EssentialsX — pentru că acela e serverul despre care e
vorba.

## Ce trebuie să faci tu (2 minute)

1. Intri pe pagina de Actions a proiectului și rulezi workflow-ul
   **„live: serverul tău, cu adresă publică”** (rulează și singur când dau eu
   push pe el).
2. În log, la pasul `address`, apare o linie de forma:
   `ADDRESS: xxx.trycloudflare.com:25565` (sau ce folosim atunci).
3. Pornești Minecraft 1.16.5 **Forge 36.2.x** cu exact jarurile din pachetul
   tău (cele originale, nemodificate).
4. În „Multiplayer → Direct Connect” lipești adresa. Intri.

## Cât durează și ce limite sunt

- Fereastra e de **~30 de minute** per rulare (limita job-ului), apoi adresa
  moare. Nu e un server permanent.
- Serverul pornește **rece**: lume goală, fără clădirile tale. E pentru test de
  conectare și senzație de joc, nu pentru jucat pe lumea ta.
- Poți fi **singurul jucător** sau pot fi și boți. Recomandat: tu singur, ca să
  vezi dacă merge; boții se adaugă după.
- Tunelurile gratuite au întârziere (lag) de la câteva zeci până la sute de ms.
  **Nu** folosi o rulare cu tunel ca cifră de performanță: cifrele se iau pe
  runner, fără tunel, cu boți.

## Ce poate merge prost, spus dinainte

| Ce vezi | De ce | Ce facem |
| --- | --- | --- |
| „Connection refused” | tunelul nu a pornit încă, sau a expirat | aștepți 30 s și încerci din nou; adresa apare doar când e gata |
| „This server has mods that require Forge” | ai intrat cu client vanilla sau fără Forge | pornești profilul Forge 1.16.5, nu vanilla |
| „mismatched mod channel list” | ai altă versiune de mod decât serverul | folosești jarurile din pachetul tău, nemodificate |
| Te dă afară după 5 secunde | serverul încă încarcă lumea | intri din nou; „Done” apare în log înainte să fie gata |
| Merge, dar sacadează | e tunelul, nu serverul | ignori senzația; cifrele se măsoară altfel |

## De ce merită

Pentru că e singurul mod în care poți verifica **tu**, nu pe încrederea mea,
că:

- clientul tău Forge normal intră pe serverul modificat de noi;
- modurile tale (Supplementaries, RoadStuff, Emotecraft, voice chat) se încarcă
  pe server;
- pluginurile EssentialsX răspund.

Dacă vreuna nu merge, o vedem în log împreună și o reparăm — asta e tot scopul.

## Adăugat după ce am încercat să trimit dispatch-ul

Două lucruri azi, ca să nu te mint cu un „se poate” teoretic:

1. `gh workflow run pair.yml` răspunde **„Workflow does not have
   'workflow_dispatch' trigger”**, deși YAML-ul îl declară și API-ul raportează
   workflow-ul ca activ. Declanșarea funcțională e **push**. La fel va fi și la
   workflow-ul de tunel: îl pornești dând push pe fișierul lui de cerere
   (`.github/live-request.json`), nu din buton, până nu se repară partea GitHub.
2. Am descărcat artifactele rulării de la 10:52: **logurile nu se pot
   descărca din sandbox** (`EOF` la `blob.core.windows.net`). De aceea orice
   „de ce a picat” trebuie scris **în repo**, nu în artifact — regula e deja în
   `pair.yml` de la commitul `c027248`.
