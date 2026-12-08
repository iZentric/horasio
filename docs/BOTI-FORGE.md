# Cum intră un bot pe un server Forge cu moduri

*Document pentru cineva care vrea să repete ce am făcut, sau să ne prindă în
minciună. Fiecare afirmație are un fișier în care poate fi verificată.*

## De ce e o problemă

Un server Minecraft cu moduri Forge nu primește orice client. La intrare,
serverul și clientul fac o discuție scurtă („handshake”) înainte de a începe
jocul: schimbă lista de moduri, versiunile canalelor de rețea ale fiecărui mod și
lista de registre. Dacă clientul nu știe să poarte discuția, serverul nu îl
consideră un client Forge, ci unul *vanilla*, și îl dă afară.

Mesajul exact, din sursa Forge 1.16.x
(`src/main/java/net/minecraftforge/fml/network/NetworkRegistry.java`):

```
Channels [...] rejected vanilla connections
This server has mods that require Forge to be installed on the client.
```

Asta au primit toți boții noștri — 100 din 100 — pe serverul real CatServer cu
cele 9 moduri. Nu era o limită a serverului. Era limita boților.

### De ce nimeni nu rezolvase asta

Pentru că fiecare bibliotecă de boți cunoscută (mineflayer, şi celelalte)
implementează **protocolul vanilla**, iar discuția Forge nu e în protocolul
vanilla. Nu e documentată ca protocol separat nicăieri; există doar în codul
Forge. De aceea „adaugă un mod pe server” e sfatul pe care îl primești pe
forumuri, și de aceea nimeni nu are cifre cu 300 de boți pe servere cu moduri.

## Ce face serverul, în ordine

Citit din: `.../fml/network/NetworkInitialization.java`,
`FMLHandshakeMessages.java`, `FMLHandshakeHandler.java`.

1. **Login Start.** Clientul își trimite numele. Ca să anunțe că știe Forge, în
   adresa de server pe care o trimite la handshake pune marcajul `\0FML\0`
   (**înainte** de Login Start; un client fără el e vanilla din start).
2. **S2CModList** (id `1`, pe canalul `fml:handshake`). Serverul trimite:
   numele modurilor, canalele de rețea cu versiunile lor, și registrele.
3. **C2SModListReply** (id `2`). Clientul răspunde cu aceleași trei liste. Aici
   serverul verifică: `NetworkRegistry.validateServerChannels(...)`. Dacă
   versiunile nu se potrivesc, răspunsul e
   `Connection closed - mismatched mod channel list`.
4. **S2CRegistry** (id `3`), unul pentru fiecare registru (în cazul nostru 3).
   Clientul confirmă fiecare cu **C2SAcknowledge** (id `99`, corp gol).
5. **Login Success.** De aici încolo e joc normal.

### Capcana care a costat două ore

Un bot nu are jarurile, deci nu poate *calcula* versiunile canalelor. Dacă le
inventează, e refuzat — corect, pentru că exact asta face un client incompatibil.
Soluția care trece verificarea prin construcție: **trimite înapoi versiunile pe
care serverul ți le-a publicat el însuși** în S2CModList. Serverul le acceptă
pentru că sunt ale lui.

A doua capcană: fiecare mesaj FML de login e împachetat ca
`canal (string) + index (varint) + id mesaj (varint) + corp`. Trimis fără
plic, serverul citește primul câmp al corpului ca id de mesaj și răspunde cu
„mesaj necunoscut”. Id-urile nu sunt în ordinea din enum, sunt cele din
`NetworkInitialization`: **99, 1, 2, 3, 4**.

## Ce avem acum

| fișier | ce face |
| --- | --- |
| `tools/ci/fml_handshake.py` | client Forge autonom: intră, scrie verdict JSON, exit 0 = a intrat |
| `tools/ci/fake_fml_server.py` | server Forge fals, care refuză *pe nume*: vanilla / versiuni greșite / acceptat |
| `tools/ci/loadbot.py --fml` | aceeași discuție, în fiecare bot din cei 300 |
| `bench/verify_fml_handshake.py` | 16 verificări, inclusiv „fără `--fml` nu intră nimeni” |

Testul nu e o afirmație: `verify_fml_handshake.py` verifică și cazurile care
trebuie să **eșueze** (client vanilla, client care minte versiunile), pentru că
un test care nu poate picа nu dovedește nimic.

## Ce nu dovedește

- Nu dovedește că un **client real** Forge intră: ăla e testat separat, cu
  jarurile originale, în `owner-pack.yml` (un client headless atașat ca
  artefact). Aici e vorba de boți.
- Nu dovedește că modurile se **comportă** corect în joc: handshake-ul e doar
  ușa. Ce se întâmplă după (emotecraft, voice chat, supplementaries) se vede la
  joc, nu în log.
- Nu dovedește nimic despre performanță. Aici doar intrăm; viteza e în
  `bench/lineup/*/raw.csv`.
