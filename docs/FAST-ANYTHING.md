# Ce am luat din fast-anything, și ce am schimbat efectiv

Ai dat linkul: **`EL4CTEO/fast-anything`** — *„Don't rewrite it in Rust. Rewrite
the 5% that's slow."*

Nu l-am citit și citat. L-am instalat, l-am rulat, și am notat ce a mers, ce
n-a mers, și ce am schimbat în proiect după el.

---

## De ce contează pentru noi

Metoda lui e exact metoda pe care e construit proiectul ăsta de la runda 1:

```
profilează  →  alege funcția  →  portează  →  dovedește că se comportă la fel  →  comută
```

Diferența e că el o face cu un instrument, iar noi o făceam de mână, cu
`parity_reference.py` și cu vectorii de aur. Aceeași idee, mai puțin automatizat.

Și, important: **fast-anything suportă Java** („Java 22+, or Maven, Gradle"), cu
un bridge JNI generat. Adică nu e un instrument pentru alt limbaj — e pentru
exact cazul nostru.

---

## Ce am rulat, pe bune

```bash
bash tools/fast-anything/fetch.sh      # npm i @el4cteo/fast-anything-linux-x64
python3 bench/verify_fast_anything.py  # 21 verificări
```

| Pas | Rezultat aici | Dovada |
|---|---|---|
| `--version` | ✓ 1.5.1 | rulează |
| `languages` | ✓ C instalat, Java suportat | 4 din 12 limbaje instalate |
| `scan` | ✓ **a găsit funcția fierbinte** | `warm_loop`, 95,9% din timp, verdict „✓ port it" |
| `port` | ✓ **a înregistrat 400 de apeluri reale** | crate Rust cu `TASK.md`, `recordings.jsonl`, `src/port.rs` |
| `verify` | ✗ **blocat de `cargo`** | nu există `rustc` în sandbox |
| `enable`, `bench` | ✗ | depind de `verify` |

Verificatorul asertează și că `verify` **e blocat**, și că motivul e `cargo`.
Un test care ar pretinde că merge ar fi minciună; unul care ar ignora pasul ar
ascunde că pipeline-ul nostru se oprește exact unde se oprește și restul.

---

## Ce vinde el, comparat cu ce avem noi

| | fast-anything | noi |
|---|---|---|
| Profilare | automată, cu verdict per funcție | `spark`, manual, **încă nefăcut** (fără server) |
| Înregistrare apeluri reale | **da, 400 apeluri, cu 80 ținute deoparte** | vectori de aur transcriși de mână |
| Verificare | replay pe apelurile înregistrate | 103 verificări C + oracol Python |
| Comutare | `enable` / `disable` | un `if` în fața Java-ului |
| Limbaje | 12 | 1 (Java) |
| Garantul de siguranță | `catch_unwind` în glue | `catch_unwind` în fiecare `jni.rs` (12 locuri) |

**Ce au ei și noi nu:** profilarea automată și **cazurile ținute deoparte**
(„80 more recorded calls are held out: verify checks them too and reports a
mismatch there without the values"). A doua e o idee bună pe care o avem doar
parțial — `bench/holdout_parity.py` ține 819 perechi deoparte, dar la nivel de
algoritm, nu la nivel de apel real.

**Ce avem noi și ei nu:** verificarea contra **sursei Java upstream**, prin patch
care aplică pe jar-ul original. fast-anything portează o funcție dintr-un limbaj
oarecare; noi trebuie să dovedim în plus că patch-ul intră pe un mod pe care
clientul îl are deja instalat.

---

## Ce am schimbat efectiv în proiect după el

Nu „ne-am inspirat". Trei lucruri concrete:

**1. Gărzi de siguranță testate, nu presupuse.** fast-anything își învelește
portul în `catch_unwind` ca un panic să nu ia gazda jos. Noi aveam deja asta în
`jni.rs` (12 locuri), dar **nu o testasem niciodată** — pentru că n-a rulat nimic.
Acum `bench/fuzz_kernels.c` hrănește cele trei kernel-uri cu NaN, ±inf,
`i32::MIN`, `i32::MAX`, buffere cu un slot prea mic, lungimi care nu sunt
multiplu de șase. **24 de cazuri, toate refuză politicos.**

**2. Și dovada că „C crapă, Rust nu" e adevărat.** Ai spus-o tu:
*„șansa să crape e mai mică în Rust decât în C"*. Corect. `bench/fuzz_contrast.c`
construiește aceeași logică **fără gărzi**, și sub AddressSanitizer:

```
guarded   slot-index : refused, rc=-1
unguarded              AddressSanitizer: stack-buffer-overflow
                       WRITE of size 4
```

Un C fără gărzi moare la primul input ostil. Un C cu gărzi supraviețuiește. Și
aici e partea care contează: **gărzile din C-ul nostru au fost copiate din Rust,
unde nu sunt opționale.** `checked_add` nu e stil defensiv, e aritmetica
implicită cu `overflow-checks = true`. Un index în afara feliei e panic, nu citire
dincolo de capăt.

**3. Un test care nu poate pica e decor — întărit.** Verificatorul de siguranță
șterge intenționat garda de output din kernel și cere ca sanitizerul **să pice**.
Prima versiune a trecut fără să pice, pentru că niciun caz nu umplea bufferul —
adică exact ce voiam să prind. Am adăugat un caz cu buffer dimensionat exact.
Acum ștergerea gărzii produce `stack-buffer-overflow`, și testul e real.

---

## Ce rămâne blocat, și e un singur lucru

`cargo`. Nu există `rustc` în sandbox:

- `static.rust-lang.org` → conexiune TLS respinsă (`000`)
- pachetul npm `rustc` e doar un installer care descarcă **de acolo**
- `@el4cteo/*-linux-x64` conține binarul lor, nu un toolchain

Deci: `verify`, `enable`, `bench` din fast-anything, `cargo test`, și orice cifră
Rust reală — toate așteaptă **același** lucru. Un blocaj, nu cinci.

Când apare un `rustc`, ordinea e: `cargo test` pe cele trei kernel-uri →
`fast-anything verify` pe portul demo → abia apoi un server.

---

## Ce am refuzat să copiez

fast-anything nu promite că orice merită portat — dă un **verdict per funcție**,
inclusiv „✗ the entry point". Asta e partea bună și am păstrat-o: pragul nostru
de 2% și cifra de 0,33× de la 64 de entități sunt aceeași idee.

Ce n-am copiat: cifrele lor de tip „14x end to end". Sunt ale lor, pe codul lor,
pe mașina lor. Regula proiectului rămâne — **fiecare cifră de pe site are o
comandă în spate, în repo-ul ăsta.**
