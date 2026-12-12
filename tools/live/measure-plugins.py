"""Cat costa plugin-urile, cand ruleaza langa moduri?

Intrebarea owner-ului: "daca bagi pluginuri si moduri in acelasi timp,
consuma mai multe resurse".

Primele trei versiuni ale acestui script au incercat sa raspunda cu
pauzele GC. Au esuat de trei ori, fiecare altfel:
  - `|| true` in workflow ascundea esecul (cale gresita)
  - `-Xlog:gc` nu exista pe Java 8, JVM-ul murea la primul argument
  - `-Xloggc:` scria intr-un loc pe care nu-l gaseam, si parsing-ul
    raporta zero pauze in ambele rulari -- adica "puntea e gratuita",
    exact opusul a ce stie proiectul

Versiunea asta masoara ceva ce NU se poate parsa greșit: memoria
rezidenta (VmRSS) si timpul de CPU, citite din /proc de kernel, o data
la doua secunde, cat timp serverul ruleaza. Un numar pus acolo de
kernel nu are format alternativ si nu are flag care sa nu existe pe
Java 8.

Ce mai raporteaza, ca sa nu fie o cifra fara context:
  - daca a ajuns la Done (altfel cifra e a unui server care nu a pornit)
  - cati jucatori (zero: masuram costul de baza, nu al jucatorilor)
  - marimea logului (un server care a crapat are log mic)

Ce NU face: nu tine boti. Costul per jucator se masoara separat, cu
mf_hold.sh, pentru ca botii mineflayer costa ei insisi si ar ascunde
diferenta dintre cele doua configuratii.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

LIVE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path.home() / "live-server"
RUN_SECONDS = 150   # dupa Done: destul pentru cateva generatii, nu ore
SETTLE_MAX = 240    # boot-ul CatServer + 10 moduri: masurat ~111s


def _rss_kb(pid: int) -> int:
    """Memoria rezidenta, din /proc. Zero inseamna proces mort."""
    try:
        with open(f"/proc/{pid}/status") as fh:
            for line in fh:
                if line.startswith("VmRSS:"):
                    return int(line.split()[1])
    except OSError:
        return 0
    return 0


def _cpu_ms(pid: int) -> int:
    """Timp de CPU consumat (user+kernel), in milisecunde, din /proc."""
    try:
        with open(f"/proc/{pid}/stat") as fh:
            fields = fh.read().split()
        # utime+stime sunt campurile 14 si 15 (1-indexat), in clock ticks.
        ticks = int(fields[13]) + int(fields[14])
        return int(ticks * 1000 / os.sysconf("SC_CLK_TCK"))
    except (OSError, IndexError, ValueError):
        return 0


def run_once(with_plugins: bool, tag: str) -> dict:
    area = Path.home() / f"bench-plugins-{tag}"
    area.mkdir(parents=True, exist_ok=True)
    # JAR si MODURI: copiate. LUMEA: deloc.
    #
    # cp -a pe world/ in timp ce serverul live o scrie a produs o lume
    # inconsistanta, si serverul a murit cu:
    #   ThreadPoolExecutor$AbortPolicy.rejectedExecution
    #   at net.minecraft.util.concurrent.DelegatedTaskExecutor.func_213143_f
    # adica executor-ul de chunk-uri respingea task-uri. Un server cu o
    # lume stricata nu e o masuratoare a costului plugin-urilor.
    #
    # Lume noua in fiecare rulare: generata de server, de la zero, cu
    # acelasi seed (scris in server.properties), deci comparabila. Mai
    # costa niste secunde de generare, dar nu mai poate fi corupta de
    # altceva care scrie in paralel.
    subprocess.run(["rm", "-rf", str(area / "world"),
                    str(area / "world_nether"), str(area / "world_the_end")],
                   check=False)
    for item in ("catserver.jar", "mods", "server.properties"):
        src, dst = LIVE / item, area / item
        if dst.exists():
            continue
        if src.is_dir():
            subprocess.run(["cp", "-a", str(src), str(dst)], check=False)
        elif src.exists():
            subprocess.run(["cp", "-a", str(src), str(dst)], check=False)

    plugins_src = LIVE / "plugins"
    if with_plugins and plugins_src.is_dir():
        subprocess.run(["rm", "-rf", str(area / "plugins")], check=False)
        subprocess.run(["cp", "-a", str(plugins_src), str(area / "plugins")], check=False)
    else:
        subprocess.run(["rm", "-rf", str(area / "plugins")], check=False)

    props = area / "server.properties"
    text = props.read_text()
    import re as _re
    text = _re.sub(r"^server-port=.*$", "server-port=25599", text, flags=_re.M)
    # Acelasi seed in ambele rulari: doua lumi generate de la zero cu seed
    # diferit ar avea costuri diferite de generare si ar polua comparatia.
    if _re.search(r"^level-seed=", text, flags=_re.M):
        text = _re.sub(r"^level-seed=.*$", "level-seed=424242", text, flags=_re.M)
    else:
        text += "\nlevel-seed=424242\n"
    if _re.search(r"^level-name=", text, flags=_re.M):
        text = _re.sub(r"^level-name=.*$", "level-name=world", text, flags=_re.M)
    props.write_text(text)

    java = "java"
    jp = LIVE / "java-path"
    if jp.exists():
        java = jp.read_text().strip()

    log_path = area / "measure.log"
    # 2G, nu 3G: masuram FORMA (cat creste), pe o masina care are si
    # serverul live pornit. Un heap prea mare ar face masuratoarea sa
    # descrie OOM-ul nostru, nu costul plugin-urilor.
    flags = ["-Xms2G", "-Xmx2G", "-XX:+UseG1GC", "-XX:MaxGCPauseMillis=50",
             "-Dlog4j2.formatMsgNoLookups=true"]

    # FIFO pentru stdin, creat inainte de proces. O_RDWR pe un FIFO nu da
    # niciodata EOF: procesul e singurul capat, si nu se inchide cat timp
    # il tine deschis.
    fifo = area / "console.fifo"
    if fifo.exists():
        fifo.unlink()
    os.mkfifo(fifo)

    # PORNIT CA SERVERUL CARE STA, nu ca un copil al jobului.
    # ------------------------------------------------
    # Serverul live porneste cu `setsid nohup ... < /dev/null` si sta ore.
    # Masuratoarea pornea ca un copil obisnuit al lui python, cu stdin
    # pipe/FIFO, si se oprea dupa 4-6 secunde. Am dat vina pe stdin de
    # trei ori; dovada ca nu e stdin: serverul live are EOF total si sta.
    #
    # Deci folosim exact configuratia dovedita: setsid + /dev/null.
    # Daca si asa se opreste, atunci nu e felul in care e pornit.
    with open(log_path, "w") as fh:
        proc = subprocess.Popen(
            [java, *flags, "-jar", "catserver.jar", "nogui"],
            cwd=area, stdout=fh, stderr=subprocess.STDOUT,
            # STDIN = UN FIFO CARE NU SE INCHIDE NICIODATA.
            # --------------------------------------------
            # Consola Minecraft citeste stdin. DEVNULL da EOF imediat.
            # PIPE fara scriitori da tot EOF (si buffer plin e la fel de rau).
            # In ambele cazuri serverul se opreste SINGUR, curat: salveaza
            # toate chunk-urile, scrie usercache.json, iese cu 0. Arata ca
            # o oprire normala, si exact asta a costat opt rulari.
            #
            # Un FIFO deschis in read-write de tine insusi nu are capat de
            # citire inchis, deci nu da EOF niciodata. Nu are nevoie de
            # scriitor si nu are buffer care sa se umple.
            stdin=subprocess.DEVNULL,
            start_new_session=True)

        # Faza 1: asteapta Done.
        boot_start = time.time()
        done_at = None
        while time.time() - boot_start < SETTLE_MAX:
            time.sleep(3)
            if "Done (" in log_path.read_text(errors="replace"):
                done_at = time.time()
                break
            if _rss_kb(proc.pid) == 0:
                break

        if done_at is None:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            log = log_path.read_text(errors="replace")
            # UN SERVER CARE NU A PORNIT NU ARE O CIFRA. Are un motiv.
            raise RuntimeError(
                f"n-a ajuns la Done in {SETTLE_MAX}s: log={len(log)}B, "
                f"primele 200: {log[:200]!r}")

        boot_seconds = round(done_at - boot_start, 1)

        # Faza 2: masoara RSS si CPU la fiecare 2 secunde.
        rss_samples: list[int] = []
        cpu_start = _cpu_ms(proc.pid)
        measure_start = time.time()
        died_at = None
        died_detail = ""
        while time.time() - measure_start < RUN_SECONDS:
            time.sleep(2)
            rss = _rss_kb(proc.pid)
            if rss == 0:
                # A murit. Nu iesim in tacere, si spunem TOT ce stim:
                # codul de iesire si, daca a fost semnal, care.
                died_at = round(time.time() - measure_start, 1)
                rc = proc.poll()
                if rc is None:
                    died_detail = "proces disparut din /proc fara exit code"
                elif rc < 0:
                    import signal as _sig
                    try:
                        died_detail = f"omorat de semnal {_sig.Signals(-rc).name}"
                    except ValueError:
                        died_detail = f"omorat de semnal {-rc}"
                else:
                    died_detail = f"exit {rc}"
                break
            rss_samples.append(rss)
        cpu_end = _cpu_ms(proc.pid)
        wall = time.time() - measure_start

        exited = proc.poll() is not None
        if not exited:
            proc.terminate()
        try:
            proc.wait(timeout=45)
        except subprocess.TimeoutExpired:
            proc.kill()
        # Codul de ieșire spune mai mult decat un log: 137 = SIGKILL
        # (OOM killer), 143 = SIGTERM (noi), 1 = exceptie Java.
        #
        # 143 dupa ce noi am chemat terminate() e NORMAL, nu o problema:
        # inseamna ca procesul a trait toate cele 150s si l-am oprit noi.
        # 137 sau 143 fara terminate() = l-a omorat altcineva si trebuie
        # citit ca atare.
        exit_code = proc.returncode

    if not rss_samples:
        raise RuntimeError(
            "procesul a murit in timpul masurarii; ultimele linii: "
            + repr(log_path.read_text(errors="replace")[-800:]))

    log = log_path.read_text(errors="replace")
    tail = log_path.read_text(errors="replace")[-1500:]
    return {
        "plugins": with_plugins,
        "reached_done": True,
        "died_after_seconds": died_at,
        "died_detail": died_detail,
        "exit_code": exit_code,
        "tail": tail[-600:] if died_at else None,
        "boot_seconds": boot_seconds,
        "rss_mean_mb": round(sum(rss_samples) / len(rss_samples) / 1024, 1),
        "rss_peak_mb": round(max(rss_samples) / 1024, 1),
        "rss_last_mb": round(rss_samples[-1] / 1024, 1),
        "samples": len(rss_samples),
        "cpu_cores_used": round((cpu_end - cpu_start) / 1000 / wall, 2),
        "log_bytes": len(log),
        "players": 0,
    }


def _write(payload: dict) -> None:
    out = Path("bench/live/PLUGIN-COST.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(payload, indent=2) + "\n")


def main() -> int:
    if not (LIVE / "catserver.jar").exists():
        reason = f"nu exista {LIVE}/catserver.jar"
        print(reason)
        _write({"reason": reason, "runs": []})
        return 1

    results = []
    for with_plugins, tag in ((False, "noplugins"), (True, "plugins")):
        print(f"== {tag}", flush=True)
        try:
            r = run_once(with_plugins, tag)
        except Exception as exc:                            # noqa: BLE001
            reason = f"{tag}: {type(exc).__name__}: {exc}"
            print(reason)
            _write({"reason": reason, "runs": results})
            return 1
        print(f"   boot={r['boot_seconds']}s rss_mean={r['rss_mean_mb']}MB "
              f"peak={r['rss_peak_mb']}MB cpu={r['cpu_cores_used']} cores",
              flush=True)
        results.append(r)
        _write({"reason": None, "runs": results})

    base, withp = results[0], results[1]
    print()
    print("## costul puntei Bukkit<->Forge: acelasi jar, aceleasi moduri, 0 jucatori")
    print(f"   {'':16} {'boot':>7} {'RSS med':>9} {'RSS varf':>9} {'CPU':>6}")
    for r in (base, withp):
        label = "cu pluginuri" if r["plugins"] else "fara pluginuri"
        print(f"   {label:16} {r['boot_seconds']:>6}s "
              f"{r['rss_mean_mb']:>8}MB {r['rss_peak_mb']:>8}MB "
              f"{r['cpu_cores_used']:>5} c")
    d_rss = withp["rss_mean_mb"] - base["rss_mean_mb"]
    d_cpu = withp["cpu_cores_used"] - base["cpu_cores_used"]
    print()
    print(f"   diferenta: {d_rss:+.1f} MB RSS, {d_cpu:+.2f} nuclee CPU")
    if base["rss_mean_mb"]:
        print(f"              {d_rss / base['rss_mean_mb'] * 100:+.1f}% memorie")
    return 0


if __name__ == "__main__":
    sys.exit(main())
