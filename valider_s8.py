"""Validation locale CyberArena. Lancer à côté de controller.py sous WSL."""
import csv
import json
import select
import subprocess
import sys
import threading
from contextlib import ExitStack
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path
from runpy import run_path

ICI = Path(__file__).resolve().parent
DOSSIER = ICI / "results"
RED = ("red-kali", "red-ubuntu")
ROUTES = {"/": 200, "/interdit": 403, "/inconnu": 404, "/maintenance": 503}
PARAMS = {"scenario": "http_normal", "timeout": 3}


def verifier(condition, message):
    if not condition:
        raise ValueError(message)


def lire_csv(fichier):
    with fichier.open(encoding="utf-8-sig", newline="") as flux:
        return list(csv.DictReader(flux))


def verifier_journaux():
    journaux = sorted(DOSSIER.glob("resultats_*.jsonl"))
    verifier(journaux, "Lance d’abord python3 controller.py campagne")
    journal = journaux[-1]
    print("Campagne examinée", journal.stem)
    lignes = lire_csv(journal.with_suffix(".csv"))
    objets = [json.loads(s) for s in journal.read_text(encoding="utf-8").splitlines()]
    index = {int(l["essai"]): l for l in lignes}
    numeros = set(range(1, 7))
    verifier(len(lignes) == len(objets) == 6 and set(index) == numeros
             and {o["essai"] for o in objets} == numeros, "Essais 1 à 6 attendus une seule fois")
    ids = set()
    for o in objets:
        n = o["essai"]
        l = index[n]
        d = o["detail"]
        r = d["result"]
        verifier(l["agent"] == o["agent"] == RED[(n-1) % 2]
                 and l["etat"] == o["etat"] == "OK"
                 and d["jsonrpc"] == "2.0" and d["id"] == l["id_rpc"]
                 and d["id"] and d["id"] not in ids
                 and r["simulation"] is True and r["scenario"] == "http_normal"
                 and r["validation"] == "OK", f"Essai {n} incohérent ou non réussi")
        ids.add(d["id"])
    print("6/6 simulations cohérentes entre CSV et JSONL")
    controles = sorted(DOSSIER.glob("controle_*.csv"))
    verifier(controles, "Lance d’abord python3 integration_locale.py")
    from common import PORTS
    attendus = {("UDP", a): "ONLINE" for a in PORTS}
    attendus.update({("RPC", a): a for a in PORTS})
    attendus.update({("HTTP local", p): str(c) for p, c in ROUTES.items()})
    for l in lire_csv(controles[-1]):
        cle = (l["test"], l["nom"])
        verifier(cle in attendus and l["ok"] == "True"
                 and l["attendu"] == l["obtenu"] == attendus.pop(cle),
                 f"Contrôle invalide ou répété {cle}")
    verifier(not attendus, f"Contrôles manquants {list(attendus)}")
    print("14/14 contrôles confirmés dans", controles[-1].name)


def agent_temporaire(nom):
    import agent
    from client_http_integ import tester
    port = int(sys.stdin.readline())
    original = agent.traiter

    def traiter_local(identite, requete):
        rep = original(identite, requete)
        if (rep.get("result", {}).get("simulation") is True
                and requete.get("method") == "run_test" and requete.get("params") == PARAMS):
            mesures = []
            for chemin in ROUTES:
                m = tester("127.0.0.1", port, chemin, timeout=3)
                mesures.append([chemin, m["status_code"], m["duration_ms"], m["error"]])
            rep["result"] = {"mesures": mesures, "simulation": False}
        return rep

    # Cette adaptation disparaît à la fin du processus enfant.
    agent.traiter = traiter_local
    agent.servir(nom)


def arreter(proc):
    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
    proc.stdout.close()


def mesurer():
    from rpc_cli import appeler
    classe = run_path(str(ICI / "tests/serveur_http_non_integ.py"))["BlueWeb"]
    lignes = []
    with ExitStack() as pile:
        web = pile.enter_context(ThreadingHTTPServer(("127.0.0.1", 0), classe))
        threading.Thread(target=web.serve_forever, daemon=True).start()
        pile.callback(web.shutdown)
        for nom in RED:
            proc = subprocess.Popen([sys.executable, "-u", str(Path(__file__).resolve()), nom],
                                    cwd=ICI, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                    text=True, encoding="utf-8")
            pile.callback(arreter, proc)
            with proc.stdin:
                print(web.server_port, file=proc.stdin)
            verifier(select.select([proc.stdout], [], [], 6)[0]
                     and "en écoute" in proc.stdout.readline(),
                     f"Démarrage impossible pour {nom}. Vérifie les ports et les certificats locaux.")
            rep = appeler(nom, "run_test", PARAMS)
            r = rep.get("result", {})
            verifier(r.get("simulation") is False and
                     [m[0] for m in r["mesures"]] == list(ROUTES), f"Mesures absentes pour {nom}")
            for chemin, code, duree, erreur in r["mesures"]:
                ok = code == ROUTES[chemin] and erreur is None
                lignes.append([nom, rep["id"], chemin, ROUTES[chemin], code, duree, erreur, ok])
                print("OK" if ok else "ÉCHEC", nom, chemin, code, duree, "ms")
    sortie = DOSSIER / datetime.now().strftime("http_local_%Y%m%d_%H%M%S_%f.csv")
    with sortie.open("x", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow("agent id_rpc chemin attendu obtenu duree_ms erreur ok".split())
        writer.writerows(lignes)
    total = sum(l[-1] for l in lignes)
    print(f"{total}/8 contrôles HTTP locaux réussis | {sortie}")
    return total == 8


if __name__ == "__main__":
    try:
        if sys.argv[1:] in ([a] for a in RED):
            agent_temporaire(sys.argv[1])
        else:
            verifier(len(sys.argv) == 1, "Utilisation : python3 valider_s8.py")
            verifier_journaux()
            sys.exit(0 if mesurer() else 1)
    except (OSError, ValueError, ImportError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Validation interrompue — {exc}")
