# Serverul de test live — cum intri și ce urmărești

**Ce e:** un server Arclight 1.16.5 (Forge + Bukkit) pornit pe runner-ul tău
`vps-mc-horasio`, ținut sus o oră, cu consumul raportat la fiecare 15 secunde.

## Cum îl pornești

Editează `.github/live-server-request.json` și fă push:

```json
{ "minutes": 60, "heap": "1500M", "port": 41999 }
```

Run-ul apare la **Actions → `live server (join it, watch it)`**. Nu se pornește
singur: fișierul e un buton, nu un cron.

## Unde vezi adresa și consumul

**În run, în panoul de sumar** (`GITHUB_STEP_SUMMARY`) apar, pe măsură ce se
măsoară:

- **Join:** `IP:41999` — adresa publică a mașinii, descoperită de script
- timpul de pornire până la `Done (…)`
- tabel cu `t | RSS | peak RSS | threads`, la fiecare 15 secunde
- câte intrări/ieșiri au fost

Adresa e scrisă în sumar **imediat ce e adevărată**, nu la final — altfel ai
aștepta o oră ca să afli unde să intri.

## Ce trebuie să fie deschis pe mașină

Portul **41999/tcp** trebuie să fie accesibil din exterior. Dacă ești în spatele
unui firewall (inclusiv `ufw`), deschide-l **doar pe portul ăsta**:

```bash
sudo ufw allow 41999/tcp
```

Dacă nu vrei să deschizi nimic, folosește tunelul din `deploy/vps/tunnel.sh` și
intră pe `127.0.0.1:25599` din calculatorul tău.

## Ce urmărești, concret

| Ce vezi | Ce înseamnă |
|---|---|
| RSS la repaus ~1,7–1,8 GB | G1 pe un heap de 1,5 GB, măsurat de trei ori la fel |
| RSS care sare când intri | lumile se încarcă pentru tine; e normal, nu e „optimizare stricată" |
| `Threads` care crește și nu scade | candidați la scurgeri — merită privit între două rulări |
| timp de pornire 90–300 s | Arclight descarcă Forge la prima rulare; a doua e mai rapid |

## Ce **nu** măsoară

TPS și MSPT real. Un jucător care se plimbă nu e un test de sarcină. Pentru
asta trebuie boți și un profil `spark` — pasul următor din `docs/HOTPATHS.md`.
Numerele de aici sunt „cât costă un server cu tine pe el", nu „cât duce la 100
de jucători".
