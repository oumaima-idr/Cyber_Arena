"""CyberArena • Récepteur UDP avec tableau dynamique, Python 3.7+."""
import sys
import errno
import json
import socket
import time
from datetime import datetime, timezone

import argparse
from ipaddress import IPv4Address


def port_udp(valeur):
    port = int(valeur)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port attendu entre 1 et 65535")
    return port


SEUIL = 6
AGENTS = ("red-ubuntu", "red-kali", "blue-web", "blue-honey", "blue-app")


def lire_agent(donnees):
    if len(donnees) > 1024:
        raise ValueError("message trop long")
    message = json.loads(donnees.decode("utf-8"))
    if not isinstance(message, dict) or message.get("agent") not in AGENTS:
        raise ValueError("agent inconnu ou absent")
    utc = message.get("utc")
    if not isinstance(utc, str) or not utc.endswith("+00:00"):
        raise ValueError("horodatage UTC attendu au format de l'émetteur")
    datetime.fromisoformat(utc)
    # Le nom annoncé ne prouve pas l'identité de l'émetteur.
    return message["agent"]


def etat(delai):
    return "ONLINE" if delai < SEUIL else "OFFLINE"


COULEURS = {"ONLINE": 92, "OFFLINE": 91, "ATTENTE": 93}
TERMINAL = sys.stdout.isatty()


def couleur(texte, numero):
    if TERMINAL:
        return f"\033[{numero}m{texte}\033[0m"
    return texte


def afficher(presences, ignores, adresse):
    maintenant = time.monotonic()
    bilan = dict.fromkeys(COULEURS, 0)
    lignes = []
    for nom in AGENTS:
        if nom in presences:
            ip, port, heure, arrivee = presences[nom]
            delai = maintenant - arrivee
            statut = etat(delai)
            silence = f"{int(delai * 10) / 10:.1f}s"
        else:
            statut = "ATTENTE"
            ip = port = heure = silence = "-"

        bilan[statut] += 1
        badge = couleur(f"{statut:<7}", COULEURS[statut])
        lignes.append(f"{nom:<11} {badge} {ip:<10} {port:>5}  {heure:>8} {silence:>7}")

    titre = couleur("SOC-CTRL  /  CyberArena", 96)
    resume = "   ".join(f"{bilan[s]} {s}" for s in COULEURS)
    tableau = [
        f"{titre}     UDP {adresse[0]}:{adresse[1]}",
        resume, "",
        "AGENT       ÉTAT    IP SOURCE   PORT  REÇU UTC SILENCE",
        "─" * 54, *lignes, "─" * 54,
        f"Seuil {SEUIL} s   |   Messages ignorés {ignores}   |   Ctrl+C"
    ]
    # Revenir en haut de l'écran et effacer les restes du tableau précédent.
    debut, fin = ("\033[2J\033[H", "") if TERMINAL else ("", "\n")
    print(debut + "\n".join(tableau) + fin, end="", flush=True)


def surveiller(adresse, sources=None):
    presences = {}
    ignores = 0
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind(adresse)
        sock.settimeout(0.25)  # Garder le tableau vivant même en cas de silence.
        prochain_affichage = 0
        while True:
            try:
                donnees, (ip, port) = sock.recvfrom(1025)
                agent = lire_agent(donnees)
                if sources and sources.get(agent) != ip:
                    raise ValueError("Source inattendue")
                # L'heure UTC sert à l'affichage, l'horloge monotone au délai.
                heure = datetime.now(timezone.utc).strftime("%H:%M:%S")
                presences[agent] = (ip, port, heure, time.monotonic())
            except socket.timeout:
                pass
            except (ValueError, RecursionError):
                ignores += 1

            if time.monotonic() >= prochain_affichage:
                afficher(presences, ignores, adresse)
                prochain_affichage = time.monotonic() + 0.25


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", type=IPv4Address, default="127.0.0.1",
                        help="IPv4 locale d'écoute (par défaut 127.0.0.1)")
    parser.add_argument("--port", type=port_udp, default=9001,
                        help="Port UDP du contrôleur (par défaut 9001)")
    args = parser.parse_args()
    try:
        if TERMINAL:
            print("\033[?1049h\033[?25l", end="", flush=True)
        surveiller((str(args.bind), args.port))
    except KeyboardInterrupt:
        pass
    except OSError as erreur:
        if erreur.errno == errno.EADDRINUSE:
            raise SystemExit(f"Adresse UDP {args.bind}:{args.port} déjà utilisée.")
        if erreur.errno == errno.EADDRNOTAVAIL:
            raise SystemExit(f"L'adresse {args.bind} doit appartenir au contrôleur.")
        raise SystemExit(f"Erreur UDP | {erreur}")
    finally:
        if TERMINAL:
            print("\033[?25h\033[?1049l", end="", flush=True)
