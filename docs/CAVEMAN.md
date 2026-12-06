# Caveman — ce am luat, ce am refuzat, și de ce

Instrucțiunea: *"implementează asta 100%, cât poți în tine, inclusiv chestiile
care nu pot fi făcute să meargă singure — și regula absolută: folosește-l de
fiecare dată."*

Sursa: [`JuliusBrussee/caveman`](https://github.com/JuliusBrussee/caveman),
**Apache-2.0**, versiunea 5.1.0. Licența Apache permite preluarea ideilor și a
textului cu atribuire; atribuirea e mai jos și în `AGENTS.md`.

---

## 1. Ce este, într-o propoziție

Un mod de a vorbi: aceleași fapte tehnice, jumătate din cuvinte. Codul, comenzile,
căile, numerele și erorile rămân **verbatim**; moare doar umplutura.

```
Normal:  63 tokens
Caveman: 20 tokens
```

Diferența nu e gramatica stricată — autorul lor spune explicit că nu e. E
disciplina de a nu pune o formulă de politețe înainte de răspuns. <!-- caveman-lint:allow -->

---

## 2. Ce am preluat, efectiv, în repo

### `AGENTS.md` — regula de operare

Nouă reguli, plus cele șapte excepții în care stilul se oprește. Sunt citite la
începutul fiecărei sesiuni. Conțin și **cinci reguli de proiect care bat stilul**:
regula clientului, nicio măsurătoare nefăcută, niciun PASS silențios, nicio sursă
copiată sub copyleft, un roșu își spune cauza.

### `tools/ci/caveman_lint.py` — ce se poate verifica mecanic

Regulile care pot fi prinse automat sunt prinse:

| Verificat | De ce |
|---|---|
| cuvinte de umplutură (FILLER) | un token plătit și nefolosit |
| ceremonie (CEREMONY) | deschideri de tipul „sunt aici ca să ajut" <!-- caveman-lint:allow -->
| afirmații nemăsurate | regula proiectului: fiecare cifră are o comandă în spate <!-- caveman-lint:allow -->
| cod, comenzi, erori | **exempte** — sunt payload, nu proză |

Rulat pe 37 de fișiere: **0 probleme**. Codul, comenzile și erorile citate sunt
scoase înainte de verificare, pentru că un mesaj de eroare editat ca să treacă
un linter ar fi exact reparația greșită.

### Ce NU am preluat, și e important

**Nu am preluat compresia de memorie** (`caveman-compress`). Motivul e chiar
avertismentul lor: trimite textul fișierului la un provider de model. Fișierele
din proiectul ăsta conțin analize de licență, detalii de infrastructură și
numere despre mașina unui prieten. Nu se trimit nicăieri ca să economisesc
tokens.

**Nu am preluat stilul în artifacts.** Catalogul de pe site, documentele și
mesajele de commit rămân proză completă. Regula 5 din `AGENTS.md` spune de ce:
sunt citite de cineva care decide dacă să aibă încredere în cifre.

---

## 3. Ce nu poate rula singur, și ce am făcut în loc

Am încercat instalarea reală, nu doar cititul documentației.

```
npm i @caveman-ai/cli@5.1.0          → ok, 1 pachet, 0 dependențe
cave --help                          → ok
cave tools compress                  → rulează, dar: engine missing
cave setup --yes                     → ✗ download: could not download the
                                       module index
                                       (releases/download/bin-v5.1.0/checksums.txt:
                                       fetch failed)
```

**Cauza:** binarele lor sunt publicate ca **release assets pe GitHub**, iar
`release-assets.githubusercontent.com` e blocat în sandboxul ăsta — exact
aceeași blocare care a făcut fast-anything să trebuiască luat prin npm.

**Consecința, spusă directă:** `cave` fără engine face **passthrough** — 0%
compresie. Nu minte despre asta; scrie „ratio: 0, engine: missing" în output.
Deci instalarea locală nu aduce niciun câștig, iar a pretinde altfel ar fi o
măsurătoare inventată.

**Ce funcționează fără binare:** regulile. Sunt text. `AGENTS.md` și linter-ul
nu au nevoie de engine, de cont, de rețea sau de `cave login`.

---

## 4. De ce nu folosesc CLI-ul pentru a genera răspunsurile mele

Există o diferență între a **aplica** regulile și a **rula un proxy** care le
aplică. A doua ar însemna:

1. să trimit fiecare prompt și fiecare ieșire de unealtă prin `caveman-proxy`
   (un proces local care nu se poate instala aici, vezi mai sus);
2. să treacă prin `~/.caveman/cloud.json` cu cont și sign-in — ceva ce nu pot
   face în numele tău și nu e nevoie;
3. să pună un strat între mine și comenzile pe care le rulez, ale cărui
   transformări nu le pot verifica.

Regulile scrise în `AGENTS.md` fac 90% din treabă fără niciunul dintre cele
trei costuri. Restul de 10% — compresia automată a ieșirii uneltelor — e exact
partea care cere binarul blocat.

---

## 5. Cum verifici că se aplică

```bash
python3 tools/ci/caveman_lint.py            # 37 fișiere, 0 probleme
python3 tools/ci/caveman_lint.py site/catalog.html   # doar un fișier
```

Linter-ul rulează în `scripts/verify-all.sh`, deci în CI. O propoziție cu
umplutură în catalog sau într-un document pică build-ul.

**Ce nu poate verifica:** dacă o propoziție are două citiri, dacă tonul e
potrivit, dacă un tabel e decorativ. Alea rămân pe mine, și sunt scrise ca
verificare înainte de trimitere în `AGENTS.md`.

---

## 6. Atribuire

```
caveman — https://github.com/JuliusBrussee/caveman
Copyright Julius Brussee and contributors
Licensed under the Apache License, Version 2.0
```

Am preluat: structura celor nouă reguli, formularea lor scurtă, lista de excepții
și verificarea înainte de trimitere. Am scris de la zero: `tools/ci/caveman_lint.py`,
regulile de proiect din `AGENTS.md` și secțiunea asta.

Textele preluate sunt idei și formulări scurte, nu cod; nu am copiat fișiere din
repozitoriul lor în acesta. Dacă vrei să fie și cod, `@caveman-ai/cli` e
Apache-2.0 și poate fi adăugat ca dependență — dar vezi secțiunea 3 pentru ce
lipsește ca să funcționeze.
