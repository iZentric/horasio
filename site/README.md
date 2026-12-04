# site/

Pagina publică de status.

- `index.html` — sursa de adevăr, servită de Vercel.
- Live: https://oxihybrid-status.vercel.app
- Proiect Vercel: `oxihybrid-status` / `prj_q3KdcPI19ttMBT1V86rlNYVvzpjI`
- Deploy: `dpl_DiYuT59MX46HCVjhSik5pRiqsKyK` (READY, promoted to production)

## De ce nu e generată dinamic

Nu are ce să genereze: nu există încă numere. O pagină care ar lua date din
Supabase ar afișa un tabel gol, ceea ce arată ca o eroare, nu ca o stare.
Se trece la citire din `oxihybrid_runs` când există prima rulare reală.

## Cum se actualizează

Se editează `index.html`, apoi se face un deploy nou. Setările proiectului:
`framework: eleventy`, `outputDirectory: "."`, `buildCommand: "echo static"` —
Vercel tratează asta ca sit static, fără pas de build.
