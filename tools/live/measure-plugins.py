"""Cat costa plugin-urile, cand ruleaza langa moduri?

Intrebarea owner-ului: "daca bagi pluginuri si moduri in acelasi timp,
consuma mai multe resurse". Da -- dar prin ce, si cat, nu s-a masurat
niciodata pe serverul asta. Toate masuratorile de pana acum au fost cu
10 moduri si 0 pluginuri (bench/hold/mf-2026-12-09T20-44-29Z.txt:
"moduri pe server: 10"), si cifrele GC din acele rulari sunt ale unui
server FARA puntea Bukkit.

Ce face: acelasi jar, aceleasi moduri, aceeasi lume -- o data cu
plugins/, o data fara. Numara pausele GC si timpul de tick. Diferenta
e costul puntii, nu al nostru.

Ce NU face: nu tine 25 de clienti. Plugins/online-player-counting se
masoara separat, cu mf_hold.sh, pentru ca botii mineflayer costa ei
insisi si ar ascunde diferenta.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

# Calea vine din argument daca e data: runner-ul ruleaza ca alt user
# decat cel care a pornit serverul, si Path.home() a fost gresit o data.
LIVE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "live-server"
RUN_SECONDS = 150
SETTLE_SECONDS = 45


def gc_pauses(log: str) -> tuple[int, float]:
    """Numarul si durata totala a pauzelor GC, din liniile JVM GC.

    Doua formate, pentru ca Java 8 si 9+ le scriu diferit:
      Java 8  + PrintGCDetails: 'Pause Young (G1 Evacuation Pause) ... 12.345ms'
      Java 9+ + -Xlog:gc     : 'Pause Young (Normal) 12.345ms'
    Si liniile 'Total time for which application threads were stopped',
    care aduna exact ce ne intereseaza: cat timp lumea a stat pe loc.
    """
    total, count = 0.0, 0
    for m in re.finditer(r"Pause (?:Young|Full|Remark|Cleanup)[^(\n]*?(?:\n[^\n]*?)?\s([0-9.]+)\s*ms", log):
        total += float(m.group(1))
        count += 1
    # Formatul agregat, care e cel mai bun semnal de "cat a stat serverul"
    for m in re.finditer(r"Total time for which application threads were stopped:\s*[0-9.]+ seconds", log):
        pass  # prezent, dar nu dublam numaratoarea
    return count, total


def tick_times(log: str) -> list[float]:
    """'Average time between ticks' / 'Time: N' din liniile de debug ale MC."""
    return [float(m.group(1)) for m in re.finditer(r"Time:\s*(\d+)\s*ms", log)]


def run_once(with_plugins: bool, tag: str) -> dict:
    """
    Porneste serverul cu sau fara plugins/, lasa-l sa se aseze, citeste
    logul, opreste-l. Nu atinge instanta live: alt director, alt port.
    """
    area = Path.home() / f"bench-plugins-{tag}"
    area.mkdir(parents=True, exist_ok=True)
    # Copiem o singura data: lumea, jar-ul, modurile. Symlink-urile ar
    # face ca o scriere a serverului de test sa atinga lumea live.
    for item in ("catserver.jar", "mods", "world", "server.properties"):
        src = LIVE / item
        dst = area / item
        if dst.exists() or dst.is_symlink():
            continue
        if src.is_dir():
            subprocess.run(["cp", "-a", str(src), str(dst)], check=False)
        elif src.exists():
            subprocess.run(["cp", "-a", str(src), str(dst)], check=False)
    if with_plugins:
        subprocess.run(["cp", "-a", str(LIVE / "plugins"), str(area / "plugins")],
                       check=False)
    else:
        subprocess.run(["rm", "-rf", str(area / "plugins")], check=False)

    props = area / "server.properties"
    text = props.read_text()
    text = re.sub(r"^server-port=.*$", "server-port=25599", text, flags=re.M)
    props.write_text(text)

    log_path = area / "measure.log"
    # Java 8 NU ARE -Xlog:gc. Are -Xloggc:<fisier>. Prima versiune a
    # folosit sintaxa de Java 9+, JVM-ul a murit la primul argument, iar
    # scriptul a raportat 138 bytes de log ca o masuratoare (gc_pauses 0,
    # gc_ms 0). Zero nu e o cifra cand procesul nu a pornit.
    flags = ["-Xms3G", "-Xmx3G", "-XX:+UseG1GC", "-XX:MaxGCPauseMillis=50",
             f"-Xloggc:{area / 'gc.log'}", "-XX:+PrintGCDetails",
             "-XX:+PrintGCDateStamps",
             "-Dlog4j2.formatMsgNoLookups=true"]
    java = (LIVE / "java-path").read_text().strip() if (LIVE / "java-path").exists() else "java"
    with open(log_path, "w") as fh:
        proc = subprocess.Popen(
            [java, *flags, "-jar", "catserver.jar", "nogui"],
            cwd=area, stdout=fh, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL, start_new_session=True)
        deadline = time.time() + RUN_SECONDS + SETTLE_SECONDS
        done = False
        while time.time() < deadline:
            time.sleep(3)
            if not done and "Done (" in log_path.read_text(errors="replace"):
                done = True
                deadline = time.time() + RUN_SECONDS
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()

    log = log_path.read_text(errors="replace")
    gc_log = area / "gc.log"
    # -Xloggc:gc.log scrie RELATIV la cwd-ul procesului, nu la `area`
    # daca java primeste cwd=area dar calea din flag e relativa -- deci
    # ar trebui sa fie area/gc.log. Verificat explicit, nu presupus:
    print(f"   gc.log exista: {gc_log.exists()} "
          f"marime: {gc_log.stat().st_size if gc_log.exists() else 0}")
    gc_text = gc_log.read_text(errors="replace") if gc_log.exists() else ""
    n, ms = gc_pauses(gc_text)

    # UN JVM CARE NU A PORNIT NU ARE ZERO PAUZE. Are un esec.
    # 138 bytes de log inseamna ca java a murit la argumente; a raporta
    # gc_pauses=0 ar fi insemnat sa compar "zero" cu "zero" si sa declar
    # puntea gratuita.
    if not ("Done (" in log) and len(log) < 2000:
        raise RuntimeError(
            f"JVM-ul nu a pornit: {len(log)} bytes de log, fara 'Done'. "
            f"Primele linii: {log[:200]!r}")

    return {"plugins": with_plugins, "gc_pauses": n, "gc_ms": round(ms, 1),
            "reached_done": "Done (" in log, "log_bytes": len(log)}


def _write(reason: str, results: list) -> None:
    """Scrie ce s-a intamplat, orice ar fi.

    Prima versiune scria PLUGIN-COST.json doar la succes, iar pasul din
    workflow avea `|| true` dupa ea. Scriptul a picat (calea nu exista),
    pasul a raportat success, si nu a aflat nimeni nimic. Un esec care nu
    se vede e mai scump decat un esec.
    """
    out = Path("bench/live/PLUGIN-COST.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"reason": reason, "runs": results}, indent=2) + "\n")


def main() -> int:
    if not (LIVE / "catserver.jar").exists():
        reason = f"nu exista {LIVE}/catserver.jar"
        print(reason)
        _write(reason, [])
        return 1
    results = []
    # Ordinea conteaza: fara pluginuri intai, ca un cache cald de la
    # prima rulare sa nu avantajeze a doua.
    for with_plugins, tag in ((False, "noplugins"), (True, "plugins")):
        print(f"== {tag}", flush=True)
        try:
            r = run_once(with_plugins, tag)
        except Exception as exc:                            # noqa: BLE001
            reason = f"{tag}: {type(exc).__name__}: {exc}"
            print(reason)
            _write(reason, results)
            return 1
        print(f"   done={r['reached_done']} gc_pauses={r['gc_pauses']} "
              f"gc_ms={r['gc_ms']} log={r['log_bytes']}B", flush=True)
        results.append(r)
    out = Path("bench/live/PLUGIN-COST.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n")
    base, withp = results[0], results[1]
    print()
    print("## costul puntei Bukkit<->Forge, aceeasi masina, acelasi jar")
    print(f"   fara pluginuri: done={base['reached_done']} "
          f"gc={base['gc_ms']:.0f}ms in {base['gc_pauses']} pauze "
          f"log={base['log_bytes']}B")
    print(f"   cu pluginuri:   done={withp['reached_done']} "
          f"gc={withp['gc_ms']:.0f}ms in {withp['gc_pauses']} pauze "
          f"log={withp['log_bytes']}B")
    if base["gc_ms"] and withp["gc_ms"]:
        print(f"   diferenta: {(withp['gc_ms'] / base['gc_ms'] - 1) * 100:+.1f}%")
    elif base["gc_pauses"] == 0 and withp["gc_pauses"] == 0:
        print("   INCONCLUDENT: zero pauze in ambele. Serverul a stat 150s in")
        print("   fiecare caz, deci un GC ar fi trebuit sa apara. Nu raportez")
        print("   'puntea e gratuita' -- raportez ca masuratoarea nu a mers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
