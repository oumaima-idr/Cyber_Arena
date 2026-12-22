"""Contrôles locaux séparés des simulations RPC Red et Blue."""
import csv
import importlib.util
import json
import socket
import threading
import time
from datetime import datetime
from http.server import ThreadingHTTPServer
from common import CONFIG, PORTS
from controller import ICI, agents_locaux
from rpc_cli import appeler
import recepteur_config as udp
from client_http_integ import tester

def presence(sock):
    recus = {}
    udp.SEUIL = CONFIG["seuil"]
    fin = time.monotonic() + CONFIG["seuil"]
    sock.settimeout(0.25)
    while len(recus) < len(PORTS) and time.monotonic() < fin:
        try:
            donnees = sock.recv(1025)
            nom = udp.lire_agent(donnees)
            if nom in PORTS:
                recus[nom] = time.monotonic()
        except (socket.timeout, ValueError, TypeError):
            continue
    return {nom: udp.etat(time.monotonic()-instant) for nom,instant in recus.items()}

def http_local():
    src = ICI / "tests/serveur_http_non_integ.py"
    spec = importlib.util.spec_from_file_location("web_tp", src)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    # Le système réserve un port libre pour ne pas interroger un autre service.
    with ThreadingHTTPServer(("127.0.0.1", 0), module.BlueWeb) as serveur:
        thread = threading.Thread(target=serveur.serve_forever, daemon=True)
        thread.start()
        try:
            for chemin, code in [("/",200),("/interdit",403),("/inconnu",404),("/maintenance",503)]:
                rep = tester("127.0.0.1", serveur.server_port, chemin, timeout=3)
                yield chemin, code, rep["status_code"]
        finally:
            serveur.shutdown()
            thread.join()

def main():
    lignes = []
    def noter(test, nom, attendu, obtenu):
        ok = obtenu == attendu
        lignes.append(dict(test=test,nom=nom,attendu=attendu,obtenu=obtenu,ok=ok))
        print("OK" if ok else "ÉCHEC", test, nom, obtenu)

    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(("127.0.0.1", CONFIG["udp"]))
        with agents_locaux():
            vus = presence(sock)
            for nom in PORTS:
                noter("UDP", nom, "ONLINE", vus.get(nom,"ATTENTE"))
                rep = appeler(nom,"status",{}).get("result",{})
                noter("RPC", nom, nom, rep.get("name") if rep.get("status")=="OK" else "ERREUR")
    for chemin, code, obtenu in http_local():
        noter("HTTP local", chemin, code, obtenu)
    dest = ICI/"results"/datetime.now().strftime("controle_%Y%m%d_%H%M%S_%f.csv")
    with dest.open("x", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(lignes[0]))
        w.writeheader()
        w.writerows(lignes)
    total = sum(x["ok"] for x in lignes)
    print(f"{total}/14 contrôles locaux réussis | {dest.name}")
    if total != 14:
        raise SystemExit(1)

if __name__ == "__main__":
    main()
