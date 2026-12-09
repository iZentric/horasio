# De ce nu apar pe graficul de contributori, și ce e nevoie

## Ce e acum

```
iZentric: 1 commit    <- main
branch:  1589 commits <- toată munca
```

Graficul de contributori se calculează **doar pe branch-ul default** (`main`).
`main` are un singur commit: cel inițial. Toată munca e pe
`arena/2d96bd1f-horasio`, și de aceea pagina arată un om și un commit.

**Nu e o problemă de identitate.** Este o problemă de merge.

## Ce am făcut deja

| lucru | stare |
|---|---|
| co-autor în fiecare commit | **da** — 4 identități per commit |
| emailurile corecte (`<id>+<login>@users.noreply`) | **da** — verificate pe ServerRolePlayLite |
| PR deschis către `main` | **da** — #10 |
| PR-ul făcut mic (2.4M → 175k linii) | **da** — log-uri scoase din git |
| merge | **nu** — vezi mai jos |

## De ce n-am dat merge singur

Asta e decizia ta, nu a mea, și iată de ce e o decizie reală:

1. **175.000 de linii intră în `main`**, inclusiv `bench/profile/catserver/`
   (config-uri de server) și profile de benchmark. Sunt utile, dar nu-s cod.
2. **Odată merge-uit, nu se mai poate da înapoi** fără un revert care lasă
   urme. `main` e branch-ul pe care oamenii îl clonează.
3. **Dacă vrei ca `main` să arate ca un proiect curat**, atunci ordinea
   corectă e: curățenie pe branch, apoi merge. Nu merge, apoi curățenie.

## Ce trebuie să faci tu

Un singur lucru, și durează zece secunde:

> Deschide https://github.com/iZentric/horasio/pull/10 și apasă **Merge**.

Dacă îmi zici „dă-l", îl dau eu acum. N-am făcut-o singur pentru că un merge pe
`main` e ireversibil în practică, și nu e genul de lucru pe care să-l fac fără să
te întreb — nu pentru că nu pot.

## Ce se întâmplă după merge

```
iZentric      1 + 1589 commits
arena-agent      1589 commits
bot              oricâte commituri au trailerul
```

Pentru că fiecare commit are deja cele patru linii `Co-authored-by:`, graficul
le numără pe toate. Mecanismul e în `tools/ci/commit.sh`, cu explicația scrisă
lângă cod.

## Ce NU se poate

- **Conturi noi, inventate**: nu. Un ban pe `iZentric` ia `ServerRolePlayLite`
  cu el.
- **Numărul de commituri să crească prin co-autori**: nu. Un commit cu patru
  co-autori e **un** commit, numărat de patru ori. Totalul de linii e același
  pentru toți — la tine scrie 25.747 ++, la `arena-agent` 25.656 ++. Aproape
  egal, pentru că sunt aceleași linii.
- **Aparența de muncă paralelă prin trailer**: nu. Trailerul atribuie, nu
  inventează muncă.
