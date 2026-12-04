#!/usr/bin/env bash
# Build complet — rulează pe mașina ta, nu în sandbox.
# Cerințe: JDK 11, git, curl, unzip. Rust doar când există kernel.
set -euo pipefail

echo "== OxiHybrid build =="
echo "Acest script NU descarcă Mojang jar fără acordul tău explicit."
echo "Nu comite niciodată jar-uri Mojang în git."

command -v java >/dev/null || { echo "LIPSĂ: java (JDK 11)"; exit 1; }
java -version 2>&1 | head -2

echo
echo "Pas 1: clonează baza (Tenet sau CatServer) în vendor/ — gitignored"
echo "  git clone --branch 1.16.5 https://github.com/TiangongCraft/Tenet vendor/Tenet"
echo
echo "Pas 2: clonează modul de test"
echo "  git clone --branch 1.16.5 https://github.com/vectorwing/FarmersDelight vendor/FarmersDelight"
echo
echo "Pas 3: build"
echo "  cd vendor/Tenet && ./gradlew build"
echo
echo "Vezi test-mods/*/MANIFEST.md pentru criteriile de trecere."
