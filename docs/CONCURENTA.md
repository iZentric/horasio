# Cine mai face asta? Căutare, nu impresie

Întrebarea: **există un alt proiect care ia un server hibrid (Forge + Bukkit) și mută
jumătate din calcul în Rust, păstrând mod-urile și pluginurile 1:1?**

Căutat pe 2026-12-06: GitHub, npm, wiki-uri de servere, liste de server software.
Rezultatul e mai jos, cu ce face fiecare și de ce **nu** e același lucru.

## Tabloul

| Proiect | Ce e | Moduri Forge | Pluginuri Bukkit | Rust în server | Verdict |
|---|---|---|---|---|---|
| **OxiHybrid** (al nostru) | hibrid Java, calcul mutat în Rust | da (Arclight) | da | **da, JNI, cu rezervă Java** | — |
| Arclight / Mohist / Tenet / Youer | hibride Java | da | da | nu | sunt **baza** noastră |
| Pumpkin | server scris în Rust, de la zero | **nu** | prin PatchBukkit, parțial | e totul Rust | alt produs: fără moduri |
| FerrumC | server Rust, 1.21.8, neîntreținut | nu | nu | totul | alt produs |
| PatchBukkit | **JVM în interiorul Pumpkin** | nu | parțial (NMS nu merge) | gazda e Rust | direcția inversă |
| rustmc-server | server Rust + punte JNI pentru pluginuri Paper | nu | da, prin JNI | gazda e Rust | direcția inversă |
| **rustify** | motor Rust + straturi JNI pentru Fabric/NeoForge/Forge | adaptoare | nu | da, dar **nu înlocuiește algoritmi** | cel mai aproape ca metodă |
| **drakestar-fused** | host Bukkit în clientul Fabric + tickere Rust off-heap (AVX-512) | Fabric, nu Forge | **nu încă** (alpha) | da, JNI/FFM | cel mai aproape ca ambiție |
| C2ME / Lithium / FerriteCore | moduri Java de performanță | — | — | nu | alt nivel |

## Răspunsul direct

**Nu am găsit niciun proiect care să facă exact combinația noastră:**
server hibrid Java ca **gazdă**, cu bucăți de calcul mutate în Rust în spatele JNI,
și cu mod-urile plus pluginurile existente păstrate **neschimbate** pentru jucător.

Ce e aproape, și de ce nu e totuna:

- **rustify** are exact metoda (nativ + rezervă Java + adaptoare per loader), dar
  spune singur în README: *„No Minecraft algorithms are replaced by default and no
  startup/FPS improvement is claimed."* E fundație, nu produs. Și e pe partea de client.
- **drakestar-fused** are exact ambiția (Rust off-heap pentru rețele de energie, în
  același proces), dar rulează în clientul Fabric, iar în alpha.3 **nu execută
  pluginuri Bukkit deloc** — o spune el însuși, cu majuscule.
- **PatchBukkit** și **rustmc-server** merg în direcția opusă: gazda e Rust, Java e
  musafir. La noi gazda e Java, pentru că altfel modurile Forge nu se pot încărca.

## Limita onestă a răspunsului

„Nu am găsit" nu e „nu există". Un proiect privat, un fork fără README sau ceva
nepublicat nu apare în nicio căutare. Ce pot spune cu certitudine e ce e public:
**în tot ce e public, combinația asta nu e făcută de nimeni.**

## Ce înseamnă practic

1. Nu există de unde să copiem soluția gata făcută. Metoda se copiază (fast-anything,
   rustify), codul nu.
2. Nu există nici **benchmark public** pentru așa ceva — deci nu există nicio cifră
   care să ne contrazică sau să ne confirme. Trebuie măsurat de la zero.
3. Faptul că nimeni nu o face e un semnal, nu o medalie: poate fi pentru că e greu
   (adevărat — vezi `docs/COMPAT-CONTRACT.md`) sau pentru că nu merită (de dovedit).
