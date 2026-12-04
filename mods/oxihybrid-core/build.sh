#!/usr/bin/env bash
# Build pentru primul mod. Se rulează pe mașina proprietarului, unde există JDK.
#
# Acest script nu a fost rulat niciodată. Mediul care a produs modul nu are JDK
# și nici acces la maven.minecraftforge.net. Deci primul lui run ESTE testul.
# Nu îl prezint ca funcțional.
#
# Ce face, în ordine:
#   1. verifică JDK-ul (8 sau 11; altceva dă erori obscure în ForgeGradle)
#   2. rulează verificările care nu au nevoie de compilator
#   3. construiește jar-ul
#   4. verifică ce a ieșit în jar — nu că „a mers build-ul", ci că modul e pur
#
# Pasul 4 e cel care contează. Un build reușit nu dovedește că modul se încarcă
# pe un Forge pur. Asta se dovedește uitându-te în ce dependințe are jar-ul.

set -euo pipefail
cd "$(dirname "$0")/../.."

echo "== 1. toolchain =="
if ! command -v java >/dev/null 2>&1; then
    echo "EROARE: nu exista 'java' in PATH."
    echo "Instaleaza un JDK 8 sau 11 (nu 17+: ForgeGradle pentru 1.16.5 nu merge cu el)."
    exit 1
fi
java -version 2>&1 | sed 's/^/  /'

echo
echo "== 2. verificari fara compilator =="
python3 bench/verify_mod_structure.py
python3 bench/verify_mod_backend.py
python3 bench/verify_abi_contract.py

echo
echo "== 3. build =="
cd mods/oxihybrid-core
if [ -x ./gradlew ]; then
    ./gradlew build --no-daemon
else
    if ! command -v gradle >/dev/null 2>&1; then
        echo "EROARE: nu exista nici ./gradlew, nici 'gradle'."
        echo "Ruleaza intai: gradle wrapper --gradle-version 7.6.4"
        exit 1
    fi
    gradle build --no-daemon
fi

echo
echo "== 4. verificare jar (testul de puritate) =="
JAR=$(find build/libs -name '*.jar' ! -name '*-sources.jar' ! -name '*-javadoc.jar' | head -1)
if [ -z "$JAR" ]; then
    echo "EROARE: nu s-a produs niciun jar in build/libs/"
    exit 1
fi
echo "  jar: $JAR"

# mods.toml trebuie să fie în jar, altfel Forge ignoră fișierul complet.
if ! unzip -l "$JAR" | grep -q 'META-INF/mods.toml'; then
    echo "EROARE: jar-ul nu contine META-INF/mods.toml — Forge nu va vedea modul."
    exit 1
fi
echo "  OK: META-INF/mods.toml prezent"

# Testul de puritate: nicio clasă a serverului nostru în jar.
if unzip -l "$JAR" | grep -qiE 'catserver|tenet|oxihybrid/hybrid'; then
    echo "EROARE: jar-ul contine clase ale serverului hibrid."
    echo "Modul nu mai e pur si nu se va incarca pe un Forge simplu."
    exit 1
fi
echo "  OK: zero clase ale serverului hibrid"

# Partea nativă e opțională: dacă e, trebuie să aibă și manifestul.
if unzip -l "$JAR" | grep -qE '\.(so|dll|dylib)$'; then
    if ! unzip -l "$JAR" | grep -q 'oxihybrid-native.properties'; then
        echo "EROARE: jar-ul are biblioteca nativa dar nu are manifestul."
        echo "Modul ar incerca sa o incarce fara sa stie ce versiune e."
        exit 1
    fi
    echo "  OK: parte nativa prezenta, cu manifest de versiune"
else
    echo "  OK: fara parte nativa (modul ruleaza pe Java pur; e permis)"
fi

echo
echo "== gata =="
echo "Jar: $(pwd)/$JAR"
echo
echo "Testul care conteaza, si care NU se poate face aici:"
echo "  1. Pune jar-ul intr-un server Forge 1.16.5 curat, fara OxiHybrid."
echo "  2. Porneste serverul."
echo "  3. In log trebuie sa apara: '[OxiHybrid] Backend: nativ indisponibil (...)"
echo "     serverul ruleaza pe Java pur'"
echo "  4. Serverul trebuie sa ajunga la 'Done' si sa accepte un client normal."
echo
echo "Daca pasul 3 lipseste, modul nu s-a incarcat. Daca pasul 4 esueaza,"
echo "modul nu e pur — si atunci trebuie refacut, nu patch-uit."
