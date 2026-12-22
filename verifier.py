"""Démarre cinq processus temporaires puis arrête uniquement ceux du test."""
import subprocess
import sys
from pathlib import Path
from common import PORTS
from rpc_cli import appeler

def verifier(condition, titre):
    if not condition:
        raise RuntimeError(titre)
    print("OK |", titre)

def tester():
    for nom in PORTS:
        resultat = appeler(nom, "status", {})["result"]
        verifier(resultat == {"name": nom, "role": nom.split("-")[0], "status": "OK"}, nom)
    for nom, methode, params, code in [
        ("blue-web", "run_test", {}, -32601),
        ("red-kali", "get_alerts", {}, -32601),
        ("blue-app", "inconnue", {}, -32601),
        ("red-ubuntu", "run_test", {"scenario": "http_normal", "timeout": -10}, -32602)
    ]:
        verifier(appeler(nom, methode, params)["error"]["code"] == code, f"{nom} {methode} {code}")
    verifier(appeler("red-ubuntu", "run_test", {"scenario": "http_normal", "timeout": 3})
             ["result"]["simulation"] is True, "simulation Red après refus")
    verifier(appeler("blue-web", "get_alerts", {})["result"]["simulation"] is True,
             "simulation Blue après refus")
    print("11/11 contrôles réussis")

if __name__ == "__main__":
    processus = []
    try:
        for nom in PORTS:
            p = subprocess.Popen([sys.executable, "-u", str(Path(__file__).with_name("agent.py")),
                                  "--agent", nom], stdout=subprocess.PIPE, text=True)
            processus.append(p)
            if "en écoute" not in p.stdout.readline():
                raise SystemExit(f"Impossible de lancer {nom}. Vérifie le port et les certificats.")
        tester()
    finally:
        for p in processus:
            if p.poll() is None:
                p.terminate()
            p.wait()
