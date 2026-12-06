# Pornirea pe VPS-ul prietenului, fără să atingem Pterodactyl

**Pe scurt:** serverul nostru de test rulează ca un **utilizator separat**, într-un
**director ascuns al lui**, pe un **port de loopback** (nu e vizibil din
internet), cu **memorie limitată de systemd** și prioritate mică. Nu atinge
`/etc/pterodactyl`, `/var/lib/pterodactyl`, niciun docker, niciun port al
serverelor existente.

## Ce trebuie rulat, în ordine

### 1. Pe VPS, o singură dată, ca root

```bash
bash deploy/vps/install.sh
```

Scriptul **refuză să ruleze** dacă nu poate dovedi izolarea. Scrie doar în:

```
/var/lib/oxihybrid/.local/share/oxihybrid/     <- tot proiectul, ascuns într-un dot-director
/etc/systemd/system/oxihybrid-test.service     <- singurul fișier din afara lui
```

### 2. Jar-ul

```bash
cp arclight-forge-1.16.5-1.0.25.jar /var/lib/oxihybrid/.local/share/oxihybrid/server/arclight.jar
chown oxihybrid:oxihybrid /var/lib/oxihybrid/.local/share/oxihybrid/server/arclight.jar
```

### 3. Pornire

```bash
systemctl start oxihybrid-test
journalctl -u oxihybrid-test -f
```

### 4. Intrarea ta, de pe calculatorul tău

```bash
OXI_VPS=user@ip bash deploy/vps/tunnel.sh
```

Îți dă comanda exactă. Pe scurt:

```bash
ssh -N -L 25599:127.0.0.1:41737 user@ip
```

Apoi în Minecraft: `127.0.0.1:25599`.

## De ce așa, și nu „deschide un port"

Pentru că serverul stă pe calculatorul altcuiva. Un port deschis pe IP-ul lui
este un port deschis **pe IP-ul lui** — dacă serverul nostru de test are o
problemă, problema apare la el în scanări și în blacklist-uri. Cu loopback +
tunel, IP-ul lui nu crește niciun port nou, iar accesul se închide când închizi
SSH-ul.

## Ce NU facem

| Nu | De ce |
|---|---|
| nu instalăm un JDK la nivel de sistem | un `apt upgrade` ar putea muta Java sub serverele lui. JDK-ul nostru stă în directorul nostru |
| nu folosim portul 25565 sau 25565-30000 | gama aceea e a jocurilor; un conflict ar fi al nostru, dar paguba ar fi a lui |
| nu rulăm ca root | un bug într-un mod n-ar trebui să fie un bug ca root |
| nu atingem `/srv`, `/var/www`, `/var/lib/pterodactyl` | daemonul lui scanează acele locuri |
| nu pornim nimic automat la boot | `systemctl start`, nu `enable`: un test server care pornește singur după un reboot al lui e exact genul de surpriză pe care nu i-o facem |

## Limitele, scrise

```
MemoryMax  = 3G      (unitatea systemd, nu o sugestie)
CPUQuota   = 150%
Nice       = 15
IO class   = idle
bind       = 127.0.0.1 numai
```

Dacă serverul nostru consumă prea mult, kernelul îl limitează pe el, nu pe
serverele prietenului.
