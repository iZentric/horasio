# Contractul de compatibilitate cu clientul

**Data:** 2026-12-04 · **Regula:** se încalcă o dată și proiectul nu mai are rost.

Cerința proprietarului, în cuvintele lui: *„modurile noastre sunt făcute pentru serverul nostru — adică dacă intră cineva cu modul nemodificat în Rust, poate intra pe server, doar serverul e optimizat."*

Asta e exact promisiunea, și are trei părți care trebuie ținute simultan:

1. Modurile scrise de noi rulează pe serverul nostru.
2. Un client **nemodificat** (fără nimic instalat) poate intra.
3. Optimizarea e invizibilă pentru client.

Dacă oricare două sunt adevărate și a treia nu, produsul e rupt.

---

## Ce înseamnă „nemodificat", exact

Un client **Forge 1.16.5 normal**, cu modurile care au nevoie de client instalate normal. Fără:

- jar-uri noi pe care i le-am da noi,
- patch-uri pe client,
- alt launcher,
- alt protocol.

**Ce NU promitem:** că un client *vanilla* (fără Forge) intră pe un server Forge. Nu intră — Forge cere handshake-ul FML, iar asta e de la Forge, nu de la noi. Distincția e importantă și e sursa celei mai frecvente confuzii: „client nemodificat" înseamnă *nemodificat de noi*, nu *fără Forge*.

---

## Cele patru lucruri care nu se ating, niciodată

| # | Ce | De ce | Cum verificăm |
|---|---|---|---|
| 1 | **Registrul de blocuri și itemuri** | ID-urile trebuie să fie identice cu ce așteaptă clientul; orice diferență ⇒ deconectare instant | hash al registrului la boot, comparat cu un baseline comis |
| 2 | **Protocolul de rețea** | pachetele, ordinea, versiunea | client de test care se conectează și parcurge login + spawn |
| 3 | **Formatul de salvare al lumii** | o lume salvată de noi trebuie să se deschidă în Forge pur | încărcare în Forge pur, fără eroare |
| 4 | **Semnătura modurilor** | modul nostru trebuie să fie un mod Forge normal, nu ceva special | `mods.toml` valid, încărcat de FML fără `--ignore` |

Dacă oricare dintre cele patru se schimbă, build-ul se oprește. Nu se „rezolvă mai târziu".

---

## Unde intră Rust, și unde nu are voie

Rust e **în spatele** serverului, niciodată în calea clientului.

```
client Forge normal
        │  protocol neschimbat
        ▼
server Forge + Bukkit  (CatServer)
        │  apel JNI, date primitive, batch
        ▼
   kernel Rust  ── oprit? ──> varianta Java (identică)
```

Clientul nu știe că există Rust. Nu primește pachete noi, nu primește handshake nou, nu i se cere nimic. Kernel-ul primește numere și întoarce numere. Atât.

**Consecința practică:** dacă mâine scoatem tot Rust-ul din proiect, clientul nu observă nicio diferență — doar serverul e ceva mai lent. Asta e testul care dovedește că optimizarea e invizibilă.

---

## „Modurile noastre sunt făcute pentru serverul nostru"

Aceasta e partea care cere cea mai multă disciplină, pentru că e ușor de încălcat din entuziasm.

Un mod scris de noi trebuie să fie un **mod Forge 1.16.5 obișnuit**:

- `mods.toml` cu `modId`, `version`, `displayName`, `dependencies`
- fără apeluri la clase care există doar în serverul nostru
- fără presupunerea că un kernel Rust e prezent
- fără cârlige în API-ul Bukkit
- dacă are nevoie de client, declară asta explicit în `mods.toml` (`displayTest` / `side`)

**Testul care dovedește că un mod al nostru e un mod normal:** îl pui pe un server Forge 1.16.5 **pur**, fără OxiHybrid. Trebuie să se încarce fără eroare. Dacă nu se încarcă, modul e cuplat de serverul nostru și trebuie refăcut.

De ce e important: dacă modurile noastre cer serverul nostru ca să funcționeze, atunci nu mai vindem „un server optimizat", ci „un server cu moduri captive". A doua variantă nu are rost pentru nimeni.

---

## Tabelul de test, în ordinea în care se rulează

| # | Test | Trecere | Stare |
|---|---|---|---|
| 1 | Modul nostru se încarcă pe Forge pur 1.16.5 | log fără excepție, modul apare în listă | blocat |
| 2 | Server OxiHybrid bootează cu modul + plugin | `/plugins` arată EssentialsX, log curat | blocat |
| 3 | Client Forge normal se conectează | login reușit, spawn, fără deconectare | blocat |
| 4 | Hash-ul registrului e identic cu baseline | hash egal | blocat |
| 5 | Kernel oprit ⇒ comportament identic | aceleași rezultate, doar mai lent | cod scris, netestat |
| 6 | Lume salvată de noi se deschide în Forge pur | încărcare fără eroare | blocat |
| 7 | Soak 30 min cu 20 boți + mod + plugin | zero crash, zero divergență de paritate | blocat |

Toate blocate din același motiv: **nu există un server care bootează** în mediul de lucru. Detalii în `docs/TOOLING-TESTED.md`.

---

## Ce se întâmplă dacă un mod cere client

Rămâne în Java și se declară explicit. **Nu** îl mutăm în Rust, **nu** îi cerem clientului nimic. Regula din `docs/ARHITECTURA.md` §2 spune deja: dacă un mod ar cere schimbări pe client, rămâne în Java. Nu se negociază pentru viteză.

Un mod care cere client e perfect legitim — jumătate din ecosistemul Forge așa funcționează. Ce nu e legitim e să ceri clientului *din cauza optimizării noastre*.
