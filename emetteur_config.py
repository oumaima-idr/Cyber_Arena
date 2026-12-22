"""CyberArena, séance 3. Un agent envoie un signe de vie toutes les 2 s."""
import argparse
import json
import socket
import time
from datetime import datetime, timezone

from ipaddress import IPv4Address


def port_udp(valeur):
    port = int(valeur)
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("Port attendu entre 1 et 65535")
    return port


INTERVALLE = 2
AGENTS = ("red-ubuntu", "red-kali", "blue-web", "blue-honey", "blue-app")


def envoyer(agent, destination, source=None):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        if source:
            sock.bind((source, 0))
        while True:
            utc = datetime.now(timezone.utc).isoformat(timespec="seconds")
            message = {"agent": agent, "utc": utc}
            donnees = json.dumps(message).encode("utf-8")
            # Un datagramme UDP transporte un message JSON entier.
            try:
                sock.sendto(donnees, destination)
            except OSError as exc:
                if not source:
                    raise
                print("Envoi UDP impossible", exc, flush=True)
            port = sock.getsockname()[1]
            if __name__ == "__main__": print(f"Heartbeat envoyé | {agent} | port source {port} | {utc}", flush=True)
            time.sleep(INTERVALLE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("agent", nargs="?", default="red-ubuntu", choices=AGENTS)
    parser.add_argument("--host", type=IPv4Address, default="127.0.0.1",
                        help="IPv4 de SOC-CTRL (par défaut 127.0.0.1)")
    parser.add_argument("--port", type=port_udp, default=9001,
                        help="Port UDP du contrôleur (par défaut 9001)")
    args = parser.parse_args()
    if args.host.is_unspecified or args.host.is_multicast or int(args.host) == 4294967295:
        parser.error("Indique une adresse IPv4 individuelle pour SOC-CTRL.")
    destination = (str(args.host), args.port)
    print(f"Destination UDP {args.host}:{args.port}", flush=True)
    try:
        envoyer(args.agent, destination)
    except KeyboardInterrupt:
        print("\nÉmetteur arrêté.")
    except OSError as erreur:
        raise SystemExit(f"Erreur UDP | {erreur}")
