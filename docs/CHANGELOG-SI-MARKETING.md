# Changelog-ul: structura copiată de la KernelOS, verificarea a noastră

## Ce face bun pagina lor

`kernelos.org/changelogs` nu e o listă de „îmbunătățiri". Fiecare versiune e
aceeași formă, de sus în jos:

1. **un titlu care spune ce s-a schimbat, nu că s-a schimbat ceva** —
   „KernelOS11 AiO v1.7.1: două comenzi noi, un plan de putere, NIP-uri noi";
2. **grupare pe componente** (ISO, Toolbox, KRNLGame), nu pe tip de muncă;
3. **fiecare linie începe cu un verb concret** — *Added* `kosfetch`, *Updated*
   Secure Boot, *Removed* Explorer Patcher, *Fixed* the Chrome install;
4. **cifre unde există** — „Module scanning went from 2.96 ms to 1.15 ms";
5. **o secțiune „Do I Need to Update?"** care îți spune când **nu** trebuie;
6. **known issues înainte** să le descoperi tu.

Punctul 5 e cel care vinde. O pagină care te învață să nu actualizezi e mai de
încredere decât una care te roagă s-o faci.

## Ce am copiat

Structura, nu textele. Pe site, secțiunea `#changelog`:

- fiecare versiune are **hash de commit** și **dată**;
- fiecare linie are **o etichetă** în față: `adăugat`, `măsurat`, `reparat`,
  `verificat`, `citat`, `hotărât`;
- filtre pe etichete (fără framework, ~15 linii de JS);
- titlul spune ce s-a schimbat, nu că s-a întâmplat ceva.

## Ce am adăugat, și e partea care contează

Changelog-ul lor e **de necontrolat**. Al nostru nu e: fiecare hash de pe pagină
e verificat de `bench/verify_changelog.py` la fiecare `scripts/verify-all.sh`.

| verificare | de ce |
|---|---|
| fiecare hash există în git | un changelog poate inventa un commit |
| data de pe pagină = data commit-ului | o versiune nu poate precede codul |
| niciun hash de două ori | copiere-lipire între versiuni |
| ultima versiune de pe pagină **este** `HEAD` | o pagină mai veche decât codul minte prin omisiune |
| fiecare versiune are cel puțin un punct | o versiune cu „îmbunătățiri" și atât e marketing |
| blocuri `<div class="rel">` în HTML = blocuri parsate | altfel markup stricat = release dispărut în tăcere |

32 de verificări. Plus `--self-test`: checker-ul își strică propria pagină în
patru feluri și trebuie să observe fiecare.

## Cele două mutații care nu testau nimic

Scrise de mine, prinse de rulare:

1. **`"#changelog" in html`** — verificarea „pagina are changelog" era falsă
   în timp ce secțiunea exista, fiindcă atributul e `id="changelog"`, nu un
   anchor. Prima rulare a raportat un eșec pentru ceva corect.
2. **`<li>` → `<p>` cu `count=4` global** — mutația a atins `<li>`-uri din altă
   secțiune (21 → 17), changelog-ul rămânea neatins, iar self-testul raporta
   „missed". Mutația greșită, nu testul slab. Rescrisă să citească doar blocul
   versiunii respective.

A patra oară în proiect când o „mutație supraviețuitoare" era de fapt o mutație
care nu schimba nimic.

## Regula care rămâne

> Fiecare cifră de pe site are o comandă în spate. O etichetă fără verificare
> e o culoare.

Etichetele nu sunt gusturi: `măsurat` = există comandă în repo, `verificat` =
un test executabil trece, `hotărât` = am ales și am scris de ce. Ce nu apare
deloc: cifre fără comandă.
