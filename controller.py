"""CyberArena • concurrence. Lancement local direct ou pilotage via vm.py."""
import argparse
import json
import signal
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from queue import Queue
from threading import Event, Lock, Semaphore
from time import perf_counter

ICI = Path(__file__).resolve().parent
from common import CONFIG, PORTS
from rpc_cli import appeler


@contextmanager
def agents_locaux():
    """Comme verifier.py, on arrête uniquement les serveurs créés ici."""
    enfants = []
    try:
        for nom in PORTS:
            p = subprocess.Popen(
                [sys.executable, "-u", str(ICI / "agent.py"), "--agent", nom],
                stdout=subprocess.PIPE, text=True)
            enfants.append(p)
            if "en écoute" not in p.stdout.readline():
                raise RuntimeError(f"{nom} indisponible. Vérifie le port {PORTS[nom]} et les certificats.")
        yield
    finally:
        for p in enfants:
            if p.poll() is None:
                p.terminate()
            p.wait()
            p.stdout.close()


def comparer(arret, pause):
    """Même travail, nombre de threads différent. Attente pédagogique côté client."""
    def statut(nom):
        if arret.wait(pause):
            return False
        rep = appeler(nom, "status", {})
        attendu = {"name": nom, "role": nom.split("-")[0], "status": "OK"}
        return rep.get("result") == attendu

    for n in (1, 2, 5):
        if arret.is_set():
            return
        debut = perf_counter()
        succes = 0
        with ThreadPoolExecutor(max_workers=n) as pool:
            # 1. Tout soumettre AVANT d'attendre les résultats.
            taches = {pool.submit(statut, nom): nom for nom in PORTS}
            # 2. Récupérer les réponses disponibles en premier.
            for future in as_completed(taches):
                try:
                    succes += future.result()
                except (OSError, ValueError) as exc:
                    print(taches[future], exc)
        print(f"{n} worker(s) | {succes}/5 statuts OK | {perf_counter()-debut:.2f} s")
        if succes != 5 and not arret.is_set():
            raise RuntimeError("Un statut manque. Vérifie les messages précédents.")


def campagne(arret, pause):
    """Six simulations RPC Red. Cinq workers, deux places pour les scénarios."""
    places = Semaphore(CONFIG["simultanes"])
    verrou = Lock()
    file = Queue()
    actifs = pic = 0
    bilan = {"OK": 0, "ERREUR": 0, "ANNULE": 0}
    (ICI / "results").mkdir(exist_ok=True)
    chemin = ICI / "results" / datetime.now().strftime("resultats_%Y%m%d_%H%M%S_%f.jsonl")

    def scenario(numero, nom):
        nonlocal actifs, pic
        with places:
            if arret.is_set():
                return "ANNULE", None
            with verrou:
                actifs += 1
                pic = max(pic, actifs)
                print(f"Essai {numero} | {nom} | actifs {actifs}", flush=True)
            try:
                # Cette attente fait partie de la simulation, hors du verrou.
                if arret.wait(pause):
                    return "ANNULE", None
                rep = appeler(nom, "run_test", {"scenario": "http_normal", "timeout": 3})
                resultat = rep.get("result", {})
                ok = resultat.get("simulation") is True and resultat.get("validation") == "OK"
                return ("OK" if ok else "ERREUR"), rep
            finally:
                with verrou:
                    actifs -= 1

    def enregistrer():
        # Un seul consommateur possède le fichier. None annonce la fin.
        while True:
            ligne = file.get()
            if ligne is None:
                return
            sortie.write(json.dumps(ligne, ensure_ascii=False) + "\n")

    with chemin.open("x", encoding="utf-8") as sortie:
        with ThreadPoolExecutor(max_workers=1) as ecriture:
            journal = ecriture.submit(enregistrer)
            try:
                with ThreadPoolExecutor(max_workers=CONFIG["workers"]) as pool:
                    noms = ["red-kali", "red-ubuntu"] * 3
                    taches = {pool.submit(scenario, i, nom): (i, nom)
                              for i, nom in enumerate(noms, 1)}
                    for future in as_completed(taches):
                        numero, nom = taches[future]
                        try:
                            etat, detail = future.result()
                        except Exception as exc:
                            etat, detail = "ERREUR", str(exc)
                        bilan[etat] += 1
                        file.put(dict(essai=numero, agent=nom, etat=etat, detail=detail))
            finally:
                file.put(None)
                journal.result()
    print("Pic de scénarios actifs :", pic, "| Bilan :", bilan)
    print("Journal :", chemin)
    import csv
    with chemin.open(encoding="utf-8") as entree, chemin.with_suffix(".csv").open("x", newline="", encoding="utf-8") as flux:
        writer = csv.writer(flux)
        writer.writerow(["essai","agent","etat","id_rpc"])
        for ligne in entree:
            obj = json.loads(ligne)
            detail = obj["detail"]
            writer.writerow([obj["essai"],obj["agent"],obj["etat"],detail.get("id") if isinstance(detail,dict) else ""])
    if pic > CONFIG["simultanes"] or bilan["ERREUR"]:
        raise RuntimeError("Contrôle échoué. Consulte le journal.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["comparer", "campagne"])
    parser.add_argument("--pause", type=float, default=1, help="attente simulée en secondes")
    args = parser.parse_args()
    if not 0 <= args.pause <= 10:
        parser.error("Pause entre 0 et 10 secondes.")
    arret = Event()
    signal.signal(signal.SIGINT, lambda *_: arret.set())
    try:
        with agents_locaux():
            print(f"5 agents locaux | pause simulée par tâche : {args.pause} s", flush=True)
            if args.mode == "comparer":
                comparer(arret, args.pause)
            else:
                campagne(arret, args.pause)
    except (RuntimeError, OSError) as exc:
        sys.exit(str(exc))
    if arret.is_set():
        sys.exit("Arrêt coopératif terminé.")
