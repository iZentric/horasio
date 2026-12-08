# Boții intră, apoi dispar. De ce, și ce fac în continuare

*Documentul care îmi ține locul de memorie: nu vreau să rescriu de trei ori
aceeași teorie. Ce e **știut** are dovadă; ce e **ghicit** scrie ghicit.*

## Simptomul, exact

Opt rulări pe 2026-12-08, aceeași formă:

| rulare | a intrat | a rămas | timp pe tick |
| --- | --- | --- | --- |
| x | 300 | 0 | 0.148 ms |
| x | 300 | 5 | 0.150 ms |
| x | 300 | 30 | 1.332 ms |
| x | 300 | 30 | 2.557 ms |

Timpul de 0.148 ms e **cel mai bun număr din fișier**. A fost măsurat pe un
server gol, după ce boții au fost deconectați. Dacă l-aș pune în clasament, cel
mai prost server ar câștiga. De aceea pagina îl exclude și scrie de ce.

Deci nu e „serverul e prea lent să țină 300”. Serverul a ținut 300 la login. E
„boții nu mai răspund după login”.

## Știut, cu dovadă

1. **Un bot care ignoră keep-alive e dat afară în ~15 secunde.** De aceea
   `stayed` e 0 sau mic: `loadbot.py` nu răspunde la pachetul de keep-alive în
   faza de joc pe serverul real, deci serverul îl scoate.
2. **Codul de keep-alive există și funcționează când serverul întreabă
   corect**: pe serverul strict de test, `bench/verify_loadbot_survives.py` dă
   **21/21**, inclusiv 12 s necomprimat, 25 s de încălzire, burst de 8 MB. Deci
   nu e un bot care nu poate deloc.
3. **Login-ul se termină.** Toate rândurile au `joined=300`, iar serverul fals
   Forge arată negocierea FML completă (`mod list accepted`, `registry` x3,
   `LOGIN SUCCESS`).
4. **Pe serverul real, `joined=300` și `stayed=0` apar împreună.** Deci
   deconectarea se întâmplă *după* Login Success, în faza de joc.

## Ghicit (și cum se verifică)

**Ipoteza principală**: după un login Forge, id-ul pachetului de keep-alive în
faza de joc nu e cel vanilla pe care e scris botul. E exact aceeași clasă de bug
ca id-urile FML: ghicite din ordinea enum-ului, greșite, corectate doar citind
`NetworkInitialization.java`.

Cum se verifică, concret:
- `tools/ci/fake_fml_server.py` să trimită și un keep-alive ca în faza de joc,
  iar botul să răspundă → dacă răspunde, ipoteza e greșită și problema e în altă
  parte (ex. compresia, sau ordinea pachetelor);
- logul serverului real, dacă prindem o rulare cu `stayed>0`, arată dacă
  deconectarea e „timed out” sau „moved too quickly” sau altceva.

## Ce NU fac

- Nu declar „serverul ține 300” pe baza unui rând cu `stayed=0`.
- Nu pun în clasament un timp măsurat pe server gol.
- Nu inventez un număr de „capacitate” din media a două rulări care nu au ținut
  boții.

## De ce contează mai mult decât pare

Prioritatea ta nr. 1 e dublarea jucătorilor. Asta înseamnă două cifre: **câți
boți ține** și **cât de repede tick-uiește cu ei**. Prima e acum 0 sau 30 din
300 pe majoritatea rulărilor, iar a doua e măsurată pe un server gol. Până nu
repar asta, orice cifră de performanță pe care ți-o arăt e o cifră despre un
server fără jucători — adică exact genul de număr frumos și neadevărat pe care
proiectul ăsta există ca să nu-l producă.
