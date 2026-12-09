# Ce am instalat și testat — rezultat real, nu din README

**Data:** 4 decembrie 2026 · Toate cifrele de mai jos sunt din rulări în acest sandbox.

---

## Tabelul scurt

| Unealtă | Instalat? | Funcționează? | Poate ajuta proiectul? |
|---|---|---|---|
| **fast-anything** `@el4cteo/fast-anything@1.5.1` | ✅ | ✅ **da, testat pe cod real** | ✅ pe kernel-uri pure |
| **rea** `rea-agents@7.0.0` | ✅ | ✅ pornește, 6.7.0 | ⚠️ limitat: fără Ghidra aici |
| **craft-anything** | ❌ | ❌ nu se poate rula | ❌ nu e pentru asta |
| **Rust / cargo** | ❌ | ❌ host blocat | — |
| **Java / JDK** | ❌ | ❌ | — |
| **Docker** | ❌ | ❌ | — |

---

## 1. fast-anything — SINGURA care merge cu adevărat

### Cum arată instalarea (corectă, nu ce zice README-ul)

README-ul zice `npm i -g @el4cteo/fast-anything`. **Adevărul:** pachetul nescos (`fast-anything`) **nu există** pe npm — 404. Cel corect e **scoped**: `@el4cteo/fast-anything`.

```bash
npm install @el4cteo/fast-anything
./node_modules/.bin/fast-anything doctor
```

### `doctor` — rezultat

```
⚡ fast-anything v1.5.1
  ✗ cargo    missing, to port (scan works without it)
  ✓ python   Python 3.11.2
  ✓ node     v22.22.3
  ✓ clang    gcc 12.2.0
✓ ready to scan
! Rust 1.85 or newer is needed to port, verify and enable
```

Observație: binarul nativ cere `GLIBC_2.39`, gazda are mai puțin. **Avertisment, nu eroare** — tool-ul rulează.

### Test real pe cod (nu exemplul lui)

Am scris propriul caz: 700 de nume, 33% cu typo, distanță Levenshtein ≤2, toate perechile.

**Rulare normală:** 8,51 s → `pairs=44026`

**Scan 1 — cod în script-ul de intrare:**
```
1  slow.py:levenshtein   99.4%  244,650 calls
   ✗ lives in the entry script, which runs on import
→ Nothing portable takes a real share of the run yet.
```

Corect. Funcția era în `__main__`, deci niciuna dintre cele 244.650 de ieșiri nu e portabilă.

**Scan 2 — după mutarea codului în modul `dedupe/core.py` + `if __name__ == '__main__'`:**
```
1  dedupe.core.find_pairs   100.0% total   0.4% self   1 call   ✓ port it
     ! calls levenshtein, they get ported together with it
2  app.py:main              100.0%         0.0%      1 call   ✗ does I/O: print
3  dedupe.core.levenshtein   99.5%        69.4%  244,650     ↳ covered by find_pairs
4  dedupe.core.make_names     0.0%         0.0%      1 call   ✗ not deterministic: random.Random
→ fast-anything port dedupe.core.find_pairs
```

**Asta e exact comportamentul din video**, reprodus: alege bucla exterioară (`find_pairs`), nu funcția mică din interior (`levenshtein`, 244.650 de apeluri), tocmai ca traversarea să se facă o dată, nu de 244.650 de ori. Diagnosticul de non-determinism pe `random.Random` e corect.

**Ce lipsește:** `cargo`. Fără Rust nu pot face `port` → `verify` → `enable` → `bench`. Deci **metodologia e validată, portarea efectivă nu**.

Fișierele de test sunt comise în `bench/methodology/`. Oricine le poate rula.

---

## 2. rea — instalează, pornește, dar e limitată aici

```bash
npm install rea-agents    # 7.0.0, 148 pachete
./node_modules/.bin/rea --version   # 6.7.0
```

`rea capabilities` — ce e disponibil pe Linux:

| Provider | Disponibil | Motiv |
|---|---|---|
| `native-macos` | ❌ | „requires macOS” |
| `rea-artifact-graph` | ✅ | — |
| `rea-dotnet-static` | ✅ | — |
| `sqlite` | ⚠️ | cere Node 24.15+ sau 26+; avem 22 |

Util pentru `.NET` și grafuri de artefacte. Pentru proiectul nostru (Java + Rust) e util doar cu Ghidra sau IDA, care nu sunt instalate. **Nu e o unealtă centrală pentru noi** — sursele Tenet, CatServer, Farmer's Delight sunt publice, deci citim sursa. `rea` rămâne în cutia de unelte pentru cazul rar al unui `.so` închis.

---

## 3. craft-anything — nu se poate rula, și nici nu trebuie

- Pe npm: **404**, nu există.
- Lansări: doar **desktop** — AppImage, `.deb`, `.rpm`, `.flatpak`, `.pkg.tar.zst`, zip Windows, zip macOS. Nightly, versiune `0.6.1`.
- Am încercat descărcarea `linux-x86_64.AppImage` din release-ul `v0.6.1`: HTTP 302, fișier 0 bytes. **Nu se poate descărca din acest sandbox.**
- Chiar dacă ar merge: e o aplicație **graphical desktop**, nu are CLI de server. Nu profilează, nu portează, nu accelerează nimic.

**Verdict:** nu ajută proiectul. README-ul lui spune explicit: folosește-l doar pe software pe care îl deții sau ai voie să-l examinezi, și e un motor de „înțelege și reconstruiește”, nu de performanță. Eliminat din lanțul de unelte.

---

## 4. Rust — imposibil de instalat aici

```
curl https://sh.rustup.rs          → SSL_ERROR_SYSCALL (status 000)
curl https://static.rust-lang.org  → status 000
```

Nu sunt în lista de hosturi permise a sandbox-ului. **Fără Rust nu există kernel nativ, punct.** Portarea, verificarea de paritate și benchmark-ul se fac pe mașina ta.

---

## Ce înseamnă asta, pe scurt

**Ce pot face eu aici:** scriu cod, identific hotspot-uri cu fast-anything, scriu documentație, deschid PR-uri, structurez proiectul.

**Ce nu pot face:** compila, rula server, testa kernel, măsura TPS.

**Ce rămâne pe mașina ta (i7-14700F):** `rustup`, JDK 11, cele două comenzi de build, rularea serverului și profilarea cu spark.

---

## Lanțul corect de unelte, dovedit

```
1. spark pe server real          → ce e lent, cu procente
2. fast-anything scan            → ce e portabil din ce e lent        ✅ testat
3. fast-anything port            → crate Rust generat                  ❌ fără cargo
4. fast-anything verify          → replay 500 apeluri + edge cases     ❌ fără cargo
5. integrare JNI manuală         → batch per tick, nu per entitate     — de scris
6. shadow mode + oracol          → 0 nepotriviri înainte de activare   — de scris
7. bench whole-tick              → câștig ≥10% sau rămâne oprit        — de măsurat
```

Pașii 1 și 2 sunt validați. Restul așteaptă un mediu cu Rust.

---

## Corectură la documentația anterioară

În `docs/OxiHybrid-MASTER-PROMPT.md` scrie `npm i -g @el4cteo/fast-anything`. **Corect**, dar incomplet: pachetul nescos `fast-anything` dă 404, iar varianta care merge e cea scoped. Se notează în `DECISIONS.md`.

De asemenea, `craft-anything` **nu are CLI de server** și nu se poate rula headless. Îl scot din lista de unelte operaționale și îl trec la „opțional, doar dacă apare nevoia unui dashboard”.
