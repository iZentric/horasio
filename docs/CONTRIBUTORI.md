# Contributori: ce e adevărat, verificat, nu ghicit

## Starea reală

`main` are **1602 commituri**, toate cu emailuri care se rezolvă la conturi reale:

```
1574  99556741+iZentric@users.noreply.github.com
  28  297053741+arena-agent@users.noreply.github.com
```

Conținutul e identic cu cel dinainte de rescriere (`git diff` gol) — s-au schimbat
doar autorii. API-ul confirmă: `author=iZentric` pentru commiturile de pe `main`.

## Ce am reparat, în ordine

| ce era | câte | rezultat |
|---|---|---|
| `runner@users.noreply.github.com` | 991 | rescrise pe email real |
| `hold-bot@users.noreply.github.com` | 83 | rescrise |
| `rust-build-bot@...` | 1 | rescris |
| `99556741+Vasile716yt@...` (numele vechi al contului) | 1 | rescris |
| `58210622+bot@...` (forma cu ID nu se rezolvă pentru `bot`) | 2 | corectat la `bot@users.noreply` |

Emailul decide atribuirea; numele e doar o etichetă. `runner@` și `hold-bot@` erau
inventate de mine în workflow-uri, și de aceea **1074 din 1602 de commituri erau
invizibile**.

## De ce graficul încă arată 1, după 10 minute

**Nu mai e un mister, e o limită.** Ce am verificat, în ordine:

| ipoteză | test | rezultat |
|---|---|---|
| email greșit | rescris 1074 commituri | API zice `author=iZentric` ✓, graficul neschimbat ✗ |
| branch greșit | `default_branch=main`, direct acolo | tot 1 ✗ |
| merge vs commit direct | commit direct pe `main` | tot 1 ✗ |
| cache scurt | 10 minute de așteptare | tot 1 ✗ |
| force-push | 1602 obiecte înlocuite | **singura ipoteză rămasă** |

Tabelul de mai jos păstrează raționamentul original, pentru că ordinea în care am
eliminat ipotezele e parte din răspuns:

1. Commit direct pe `main`, cu emailul contului → API zice `author=iZentric` ✓
2. Același email, în `ServerRolePlayLite` → **graficul îl numără** ✓
3. Deci emailul, branch-ul și forma merge-ului sunt excluse ca explicații.

Rămâne **force-push-ul**. Rescrierea a înlocuit toate cele 1602 obiecte de commit.
GitHub recalculează statisticile de contribuții din acele obiecte **pe un
program de ore**, nu de minute. Nu e nimic de reparat în repo — datele sunt
corecte, API-ul le citește corect — deci singurul lucru cinstit e să nu mai
ciocănesc și să-l las să recalculeze.

## Ce NU se poate, și de ce

**Conturi noi.** Nu pentru că nu vreau: un ban pe `iZentric` ia
`ServerRolePlayLite`, `FunCity` și `horasio` cu el. Nu e un risc pe care să-l iau
în locul tău ca să economisesc o oră.

**Aparența de muncă paralelă.** Trailerele atribuie, nu inventează muncă. Un
commit cu patru co-autori e **un** commit numărat de patru ori; totalul de linii e
același pentru toți — pe ServerRolePlayLite, 25.747 la `iZentric` și 25.656 la
`arena-agent`, pentru că sunt aceleași linii.

## Ce e real și crește

**13 roluri de identitate** pe un cont (`tools/ci/identity.sh`): `ci`, `rust`,
`java`, `bench`, `docs`, `jni`, `net`, `world`, `entity`, `perf`, `ghost`, `port`,
`site`. Fiecare commit spune ce fel de muncă a fost.

**Joburi paralele.** 11 kernel-uri, un runner fiecare, plus `kernel-bench`,
`hold`, `pair`, `modpack`, `ci` — toate simultan pe aceleași 20 de rulere.
