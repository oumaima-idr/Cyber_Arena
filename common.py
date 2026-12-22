"""Transport partagé. Une ligne JSON par message, un appel par connexion."""
import json
import ssl
from pathlib import Path

import os
RACINE = Path(__file__).resolve().parent
BASE = Path(os.environ.get("CYBERARENA_PKI_DEMO", RACINE.parent / "Seance_5"))  # anciens TP en mode direct uniquement

CONFIG = json.loads((Path(__file__).resolve().parent / "config/local.json").read_text())
PORTS = CONFIG["ports"]
if (set(PORTS) != {"red-kali","red-ubuntu","blue-web","blue-honey","blue-app"}
        or len(set(PORTS.values())) != 5
        or any(type(p) is not int or not 1024 <= p <= 65535 for p in [*PORTS.values(), CONFIG["udp"]])
        or any(type(CONFIG[k]) is not int for k in ("simultanes","workers","intervalle","seuil"))
        or not 1 <= CONFIG["simultanes"] <= min(2, CONFIG["workers"]) <= 2
        or not 1 <= CONFIG["workers"] <= 5
        or not 1 <= CONFIG["intervalle"] < CONFIG["seuil"] <= 30):
    raise ValueError("Vérifie config/local.json")
LIMITE = 4096
IP = dict.fromkeys([*PORTS, "soc-ctrl"], "127.0.0.1")

def mode_vm():
    global BASE
    from ipaddress import IPv4Address, IPv4Network
    adresses = json.loads((RACINE / "config/reseau.json").read_text())
    plages = [IPv4Network(c) for c in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]
    if not isinstance(adresses, dict) or set(adresses) != set(IP):
        raise ValueError("Six identités attendues dans config/reseau.json")
    for nom, valeur in adresses.items():
        if not isinstance(valeur, str) or not any(IPv4Address(valeur) in p for p in plages):
            raise ValueError(f"IPv4 privée attendue pour {nom}")
    if len(set(adresses.values())) != len(adresses):
        raise ValueError("IP dupliquée")
    IP.update(adresses)
    BASE = Path.home() / ".cyberarena"


def contexte(agent=None):
    # Sans argument, nous sommes SOC-CTRL, le client TLS.
    nom = agent or "soc-ctrl"
    dossier = BASE / nom.upper()
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if agent else ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_verify_locations(cafile=BASE / "CA" / "ca.crt")
    ctx.load_cert_chain(dossier / (nom + ".crt"), dossier / (nom + ".key"))
    ctx.verify_mode = ssl.CERT_REQUIRED
    if not agent:
        ctx.check_hostname = True
        ctx.hostname_checks_common_name = False
    return ctx

def envoyer(tls, objet):
    ligne = json.dumps(objet, allow_nan=False).encode() + b"\n"
    if len(ligne) > LIMITE:
        raise ValueError("Message trop long")
    tls.sendall(ligne)

def recevoir(tls):
    with tls.makefile("rb") as flux:
        ligne = flux.readline(LIMITE + 1)
    if len(ligne) > LIMITE or not ligne.endswith(b"\n"):
        raise ValueError("Message absent, incomplet ou trop long")
    return json.loads(ligne.decode("utf-8"))
