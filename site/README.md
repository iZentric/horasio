# site/

Pagina publică: **https://oxihybrid-status.vercel.app**

- `server.html` — **pagina pentru jucător**: toate hibridele pe nume, ce optimizare
  are fiecare, ce moduri îți trebuie ca să intri, câți jucători ține (sau
  `nemăsurat`).
- `index.html` — pagina mare: problemă, soluție, ce facem, tick, rețea, jurnal.
- `masurat.html` — doar cifrele măsurate și ce NU spun ele.
- `rust.html` — toate serverele Rust verificate.
- `catalog.html` — cutiile de update, una per versiune, cu hash de commit.
- Proiect Vercel: `oxihybrid-status` / `prj_q3KdcPI19ttMBT1V86rlNYVvzpjI`
- Setări: `framework: eleventy`, `rootDirectory: "site"`, `outputDirectory: "."`,
  `buildCommand: "echo static"` — Vercel îl tratează ca sit static, fără pas de build.
  `rootDirectory` e obligatoriu pentru ca `/masurat.html` să existe: altfel se
  servește doar `site/index.html` și restul dă 404.

## Cum se actualizează (la fiecare rundă)

1. Editează `site/index.html`.
2. Actualizează linia `ultima actualizare: AAAA-LL-ZZ` din secțiunea „Jurnal de dezvoltare”.
3. Mută pașii din jurnal: ce era `pill now` devine `done`, ce urmează devine `now`.
3b. **Adaugă o versiune în `#catalog`** (cutia mică din grilă + blocul complet)
   cu hash-ul commit-ului. Un commit nu se poate cita pe el însuși, deci regula
   verificată e: cea mai nouă versiune citată e **cel mult două commit-uri în
   urma lui HEAD**. Mai vechi de atât = o versiune a fost sărită, și verificarea
   pică intenționat.
4. Deploy: **din git, cu `target: "production"`**. Deploy-urile de preview NU
   mută aliasul `oxihybrid-status.vercel.app` — de trei ori pagina veche a fost
   servită din cauza asta. Vezi „Lecția" mai jos.
   Varianta veche, cu fișier unic: conținutul `index.html` se trimite ca `files: [{file:"index.html", data:"..."}]`
   la `create_deployment`, cu `project_settings` trimis ca **string JSON**
   (`'{"framework":"eleventy","buildCommand":"echo static","installCommand":"echo none","outputDirectory":"."}'`).
   Conectorul declară câmpul ca `string`, nu ca obiect — dacă îl trimiți ca obiect, Vercel răspunde
   400 „projectSettings is required”.
5. Verifică: `fetch_page` pe `https://oxihybrid-status.vercel.app/?v=<număr nou>`.
   Alias-ul are cache; fără parametru nou poți vedea versiunea veche și să crezi că deploy-ul a eșuat.

## Reguli de conținut

- **Niciun număr inventat.** Fiecare cifră de pe pagină trebuie să aibă un fișier în `bench/results/`
  sau un log în repo. Unde lipsește măsurătoarea, se scrie explicit că lipsește.
- **Secțiunea „Ce nu promitem” nu se șterge.** E singura parte care face restul credibil.
- **Nu se declară „gata” ce nu e compilat.** Pill-ul `cod gata` e pentru cod scris și verificat
  prin teste executabile; `gata` doar pentru ce a rulat pe o mașină reală.

## De ce nu e generată dinamic

N-are ce genera: nu există încă numere de tick. O pagină care ar lua date din Supabase
ar afișa un tabel gol, care arată ca o eroare, nu ca o stare onestă.

## Lecția de la runda 13i

Trei deploy-uri la rând au intrat ca **preview** și aliasul public arăta o
pagină de cinci commit-uri în urmă. Simptomul a fost „nu văd ce ai făcut".
Cauza nu a fost codul, ci `target`: `null` înseamnă preview.

Regulă: orice deploy care trebuie văzut se face cu `target: "production"`.
Se verifică apoi cu `get_deployment` că `alias` conține
`oxihybrid-status.vercel.app`.

## De ce e împărțit

Un fișier de 110 KB nu are „unde ești". Are 19 secțiuni și niciun mod de a sări
la a 14-a. Acum: un nav lipicios sus, cinci linkuri, pagina curentă marcată, iar
cele trei părți care se citesc separat (cifre, Rust, catalog) sunt pagini
proprii. `bench/verify_site.py` (64 de verificări) ține legăturile în picioare:
fiecare link duce undeva, fiecare ancora există pe pagina ei, niciun id de
secțiune nu apare pe două pagini.
