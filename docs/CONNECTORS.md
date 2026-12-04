# Conectoare — unde stă fiecare lucru

Proiectul nu trăiește într-un singur loc. Fiecare aplicație are un rol, iar rolul e
treaba pe care o face mai bine decât markdown-ul.

## Harta

| Aplicație | Rol real | Identificator |
|---|---|---|
| **Linear** | munca: ce e de făcut, în ce ordine, cu criterii de acceptare | echipa `EvoKode` (`EVO`), proiect `OxiHybrid` |
| **Google Sheets** | matricea de compatibilitate și tabelele de lucru, editabile de om | `1F-iwbbUC7Rp5qRC8ZD6J0c3COPC0tJHJnLdhDdIZELc` |
| **Supabase** | numerele. O linie per soak, un contor de paritate per kernel | proiect `evo-relay` (`ruqczjnrcbnusynvkims`) |
| **Notion** | documentația narativă, pentru citit | pagina „OxiHybrid — documentație proiect" |
| **Google Docs** | caietul de măsurători + regulile de raportare RSS/heap | `1wh-bYjUe5CF6vQ6i8lyGVz_SPWi9jycpRHrHUz68Lec` |
| **Google Slides** | arhitectura, 6 slide-uri, pentru explicat altcuiva | `1klR-sjmwY1oh9ehLm_XKh5c-bEKkPnSHPUusmXDAKaI` |
| **Google Drive** | arhivă versionată a paginii de status | `site/index.html` urcat ca HTML |
| **Dropbox** | arhivă de artefacte grele (log-uri, jare de test) | `/PC/OxiHybrid/` |
| **Google Calendar** | sesiunile de test, cu blocantul scris în descriere | „OxiHybrid — bake-off Tenet vs CatServer" |
| **WordPress** | anunțuri publice pentru jucători, în română | `zentric4.wordpress.com`, postare draft |
| **Vercel** | pagina publică de status | proiect `oxihybrid-status` |
| **Figma** | **blocat** — conexiunea nu are scope de echipe | — |

## De ce așa și nu altfel

**Numerele nu stau în text.** Un proiect cu 7 pași și soak-uri repetate acumulează
zeci de rulări. În markdown nu le poți interoga: „care e cel mai bun TPS minim la
10 jucători cu Farmer's Delight și hopper activat?" e o întrebare SQL, nu o căutare
în fișier. De asta `oxihybrid_runs` și `oxihybrid_kernels` există.

**Linear nu e un todo list.** Fiecare issue are un criteriu de acceptare verificabil.
EVO-9 nu se închide pentru că „am scris codul", ci pentru că există 100k apeluri cu
0 nepotriviri.

**Calendarul are un rost îngust.** Blocantul e scris în descrierea evenimentului,
ca să nu se piardă: sandbox-ul nu are `java`, deci bake-off-ul se rulează pe
i7-14700F. Un eveniment fără blocant e o promisiune goală.

**WordPress e pentru jucători, nu pentru noi.** Un om care vrea să intre pe server
nu citește `DECISIONS.md`. Citește o postare care explică de ce 1.16.5 și ce
înseamnă că intră cu clientul normal.

## Ce nu s-a putut folosi

**Figma** răspunde cu `Invalid scope`: conexiunea curentă nu are drept de citire a
echipelor. Nu blochează nimic — nu avem nevoie de design pentru un server, iar
diagrama de arhitectură e în Slides. Dacă vrei să o folosim, reconectează Figma
cu scope de echipe.

## Regula care se aplică tuturor

Niciun conector nu primește date inventate. Unde nu există măsurătoare, câmpul e
gol sau zero, nu completat cu o estimare plauzibilă. Un zero onest e mai util
decât un 19.8 inventat.
