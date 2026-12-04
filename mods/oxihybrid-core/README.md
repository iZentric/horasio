# oxihybrid-core — primul mod real

**Ce e:** un mod Forge 1.16.5 care nu adaugă conținut. Treaba lui e una singură: la pornire, decide dacă partea nativă (Rust) poate fi folosită, și spune în log ce a decis.

**De ce ăsta e primul:** cerința proprietarului e *„modurile noastre trebuie să meargă pe un Forge pur"*. Modul ăsta e poarta prin care trec toate celelalte. Dacă poarta are nevoie de serverul nostru ca să se deschidă, fiecare mod construit peste ea devine captiv. Deci se testează primul, înainte să existe altceva peste el.

## Ce face, concret

La `FMLCommonSetupEvent`, o singură dată:

1. Caută `oxihybrid-native.properties` în jar.
2. Dacă lipsește → **JAVA_FALLBACK**. Cazul normal pe un Forge pur.
3. Dacă există → caută biblioteca lângă jar, o încarcă, întreabă ABI-ul.
4. Dacă ABI ≠ 1, sau încărcarea eșuează → **NATIVE_BROKEN**, cu eroare în log.
5. Altfel → **NATIVE**.

Apoi tace. Nu mai scrie nimic până la pornirea serverului, unde confirmă starea încă o dată.

## Cele trei stări, și de ce nu sunt două

| Stare | Când | Ce înseamnă | Se reîncearcă? |
|---|---|---|---|
| `NATIVE` | bibliotecă prezentă, ABI corect | merge optimizat | — |
| `JAVA_FALLBACK` | lipsește, sau oprit manual | **normal**, rezerva funcționează | da (poate apare biblioteca) |
| `NATIVE_BROKEN` | prezentă dar stricată, sau ABI greșit | **defect de instalare** | nu |

Distincția `JAVA_FALLBACK` / `NATIVE_BROKEN` e importantă pentru un motiv practic: „nativ indisponibil" e starea de pe orice Forge pur și nu trebuie să pară o problemă. „Nativ prezent dar inutilizabil" e o problemă și trebuie să se vadă ca eroare, nu îngropată între mesaje de info.

## De ce ABI, și nu încercare-și-eroare

Jar-ul Java și biblioteca nativă se compilează separat și pot ajunge desincronizate: actualizezi modul, uiți să copiezi `.so`-ul nou. Fără verificare de versiune, biblioteca citește memorie cu un layout pe care jar-ul nu-l așteaptă și segfault-ează la al treilea tick — în producție, nu la dezvoltare.

Cu verificare, refuză la încărcare. O eroare de instalare care se vede în log e infinit mai bună decât un server care moare singur.

`ABI_VERSION` există în două locuri — `native/.../jni.rs` și `BackendSelector.EXPECTED_ABI` — și `bench/verify_abi_contract.py` le compară. Dacă diferă, jar-ul ar rula pe Java pur fără să spună clar de ce, iar cineva s-ar întreba de ce optimizarea nu face nimic.

## Ce NU face (și e intenționat)

- **Nu atinge clientul.** Zero `Side.CLIENT`, zero pachete de rețea, zero handler-uri. Un client nemodificat se conectează exact ca la un server Forge obișnuit, pentru că exact asta e serverul din punctul lui de vedere.
- **Nu adaugă blocuri, itemi, mobi.** Nu e un mod de conținut.
- **Nu descarcă nimic.** Dacă biblioteca nu e lângă jar, nu e. Un mod care își procură singur binare de pe rețea la pornire e un mod pe care nu l-ai vrea pe server.
- **Nu depinde de nimic în afara de Forge și Minecraft.** Zero referințe la CatServer, Tenet, sau la patcher-ul nostru.

## Verificat, și neverificat

Trece acum, fără JDK:

- `bench/verify_mod_backend.py` — regulile de decizie, 6 cazuri + 32 combinații exhaustive + capcana `"0"`/`"false"`. Modelul a fost testat cu 3 bug-uri introduse deliberat; toate trei prinse.
- `bench/verify_mod_structure.py` — acolade, paranteze, ghilimele curbate, `package` vs cale, `mods.toml`, MODID consistent, importuri permise, zero client-side. Testat cu 3 defecte introduse deliberate; toate trei prinse.
- `bench/verify_abi_contract.py` — Rust și Java declară același ABI.

**Nu trece, pentru că nu se poate aici:**

- compilarea Java (fără JDK)
- semnături de metode Forge — **aici se va rupe primul build**, cel mai probabil
- `gradle build` + verificarea de puritate a jar-ului
- pornirea reală pe un Forge curat

Ultimele două sunt testul care contează cu adevărat. Scriptul `build.sh` le face pe mașina proprietarului și spune la final exact ce să caute în log.

## Cum se testează promisiunea

```bash
cd mods/oxihybrid-core && ./build.sh
```

Apoi, manual, pe un Forge 1.16.5 curat, **fără OxiHybrid**:

1. Pune jar-ul în `mods/`.
2. Pornește serverul.
3. În log trebuie să apară: `[OxiHybrid] Backend: nativ indisponibil (...); serverul ruleaza pe Java pur`
4. Serverul trebuie să ajungă la `Done` și să accepte un client normal.

Dacă pasul 3 lipsește, modul nu s-a încărcat. Dacă pasul 4 eșuează, modul nu e pur — și atunci se reface, nu se patch-uiește.
