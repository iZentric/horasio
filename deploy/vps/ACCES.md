# Ce îmi trebuie ca să lucrez pe VPS — și ce NU trebuie

**Starea, spusă directă:** din sandboxul în care rulez, **nu am acces la VPS-ul
tău**. Am acces la GitHub (repo, actions, PR-uri) și la câteva registre de
pachete. Nu am cheie SSH, nu am IP-ul, nu am userul. Deci nu am putut rula
`deploy/vps/install.sh` nicăieri încă; scriptul e scris, verificat sintactic și
gata de rulat în momentul în care există acces.

Sunt două căi. Alege una.

---

## Calea A (recomandată): runner GitHub pe VPS

Nu am nevoie de nicio parolă și de nicio cheie. Tu înregistrezi mașina ca
runner, eu rulez joburi pe ea prin GitHub.

### Pe VPS, ca utilizatorul `oxihybrid` (nu root, nu al prietenului)

```bash
# 1. utilizatorul nostru, separat
useradd --system --create-home --home-dir /var/lib/oxihybrid \
        --shell /usr/sbin/nologin oxihybrid

# 2. runner-ul, ca EL, nu ca root
sudo -u oxihybrid bash -c '
  cd ~ && mkdir -p actions-runner && cd actions-runner
  curl -fsSL -o r.tgz \
    https://github.com/actions/runner/releases/latest/download/actions-runner-linux-x64.tar.gz
  tar xzf r.tgz && rm r.tgz
'
```

Token-ul îl iei din GitHub: **Settings → Actions → Runners → New self-hosted
runner** (sau `gh api -X POST repos/iZentric/horasio/actions/runners/registration-token`).

```bash
sudo -u oxihybrid bash -c '
  cd ~/actions-runner
  ./config.sh --url https://github.com/iZentric/horasio \
              --token <TOKEN> --labels oxi-vps --unattended
'

# 3. ca serviciu, cu limite — nu ca să poată mânca mașina
sudo ./svc.sh install oxihybrid
sudo ./svc.sh start
```

Apoi, în unitatea `actions.runner.*.service`, adaugă exact limitele din
`install.sh` (MemoryMax, CPUQuota, Nice, IO idle). Un runner fără limite pe
calculatorul altcuiva e chiar lucrul pe care ai cerut să nu-l facem.

### Ce câștig

- zero credențiale în chat;
- revocabil dintr-un click (ștergi runner-ul din GitHub, gata);
- rulează în sandboxul GitHub, deci aceleași verificări, dar pe mașină reală;
- pot porni serverul, boți, profil `spark`, tot.

---

## Calea B: SSH cu cheie dedicată

Dacă preferi SSH, am nevoie de **trei lucruri**, și de niciun al patrulea:

1. `user@host` (un cont **nou**, `oxihybrid`, cu `sudo` doar pentru
   `systemctl start oxihybrid-test` — nu root);
2. portul SSH dacă nu e 22;
3. **cheia publică** pe care o adaugi în `~oxihybrid/.ssh/authorized_keys`.
   Publică, nu privată. Nu-mi trimite niciodată o parolă sau o cheie privată.

Ce **nu** vreau și nu voi cere: parola de root, cheia privată a altcuiva,
acces la panoul Pterodactyl, sau token-ul API al panoului.

**Limita căii B:** cheia privată ar trebui să stea în sandbox, iar sandboxul nu
păstrează ce e în afara directorului proiectului — deci accesul ar trebui
re-generat la fiecare sesiune. Calea A nu are problema asta.

---

## Ce fac prima dată când am acces

1. `bash deploy/vps/install.sh` — refuză să ruleze dacă nu poate dovedi izolarea.
2. Copiez jar-ul, pornesc serviciul, verific `Done` în jurnal.
3. Rulez profilul cu boți (`spark`, 20 de boți, 5 minute) — **asta deblochează
   tot restul**: fără el, alegerea kernelurilor e presupunere.
4. Îți dau **IP-ul și comanda de tunel** — adică exact ce ai cerut: un mod de a
   intra, fără să ating niciun port al serverelor existente.

## Ce am nevoie în GitHub

Nimic schimbat. Am deja: push pe branch, rulare de workflow-uri prin push,
citire de joburi, anotări și artefacte. Dacă vrei să merg mai repede, util ar fi:

- **Actions → General → Workflow permissions: Read and write** (ca să pot
  publica artefacte și, mai târziu, release-uri cu jar-ul construit);
- opțional, un **environment** numit `vps` cu approval, dacă vrei să aprobi tu
  fiecare rulare care atinge mașina.

Altfel, nimic. Nu blochează nimic din ce fac acum.
