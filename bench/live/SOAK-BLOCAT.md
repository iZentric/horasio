# Soak 24h: scriptul e gata, runnerul nu-l execută

## DONE
`tools/ci/soak.sh` — 24h fără restart, eșantion la 10 min:
- boot CatServer cu flag-urile câștigătoare (G1, **fără** AlwaysPreTouch)
- `-Xlog:gc` ca fiecare pauză să fie scrisă
- 49 chunk-uri forceloaded = load real fără jucători
- la fiecare 10 min: `/forge tps`, RSS, CPU, pauze GC cumulate
- raport final: degradare tick %, creștere memorie %, fracțiune din timp în GC

Verificat local: `bash -n` OK, iese cu cod 3 când java lipsește.

## BLOCAT
**Pașii jobului `soak` din `rust-server.yml` nu execută.** 6 dispatch-uri:

| run | ce s-a întâmplat |
|---|---|
| 48810885523 | soak „success" în 5 min, zero output |
| 48812013871 | idem |
| 48813434800 | idem |
| 48815729782 | idem |
| 48815979907 | idem, după ce am adăugat `exit 1` explicit |
| 48817055682 | **proba de 2 min** „success" în secunde, nimic în sumar |

Ultimul e decisiv: un `timeout 400 bash tools/ci/soak.sh` care durează 2 secunde
înseamnă că **nu a rulat**. Nici linia `echo "java: ..."` nu apare.

## Ce am exclus
- ✅ Fișierele sunt pe remote (`grep -c` confirmă gate-ul și `exit 3`)
- ✅ `head_sha` al runului = commit-ul meu
- ✅ Structura YAML: fără `if:`, fără `needs:`, `runs-on: self-hosted`
- ✅ `soak.sh` sintaxă validă, `exit 3` real la java lipsă
- ✅ Jobul `build` din același workflow **rulează** (eșuează la compilare, dar rulează)

## Ipoteza rămasă
Jobul `build` eșuează, iar runnerul self-hosted are un comportament care
împiedică jobul al doilea să execute pași — posibil un runner care rulează
joburile secvențial și tratează al doilea job ca „deja încheiat", sau o limită
de resurse după ce primul job consumă memoria.

**Test care ar decide:** un workflow cu **un singur job** care rulează `soak.sh`.
Nu am putut crea unul nou — `soak.yml` e pe branch dar GitHub returnează 404 la
dispatch după 30 de minute.

## Ce trebuie
Un workflow nou înregistrat (merge cu `gh workflow run` **după** ce GitHub îl
vede), cu un singur job. Sau: `bash tools/ci/soak.sh` rulat direct pe VPS.

## Comanda, dacă o rulezi tu
```bash
cd ~/horasio && SOAK_HOURS=24 SOAK_SAMPLE=600 HEAP=4G bash tools/ci/soak.sh
```
Scrie `bench/live/SOAK-LAST.txt` și `.tsv`. Nu oprește serverul.
