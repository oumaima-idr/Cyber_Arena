"""CyberArena • Simulation HTTP de BLUE-WEB pour le TP local."""
import argparse
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROUTES = {
    "/": (200, "Bienvenue sur CyberArena"),
    "/interdit": (403, "Accès refusé"),
    "/maintenance": (503, "Service temporairement indisponible"),
    "/lent": (200, "Réponse retardée de 3 secondes"),
}


class BlueWeb(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def repondre(self, avec_corps):
        chemin = self.path.split("?", 1)[0]
        code, texte = ROUTES.get(chemin, (404, "Ressource introuvable"))
        if chemin == "/lent":
            time.sleep(3)
        corps = texte.encode("utf-8")
        try:
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(corps)))
            self.send_header("Connection", "close")
            self.end_headers()
            if avec_corps:
                self.wfile.write(corps)
        except (BrokenPipeError, ConnectionResetError):
            # Le client peut abandonner avant la réponse de /lent.
            self.close_connection = True

    def do_GET(self):
        self.repondre(True)

    def do_HEAD(self):
        self.repondre(False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bind", default="127.0.0.1", help="IPv4 locale")
    parser.add_argument("--port", type=int, default=8080)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port attendu entre 1 et 65535")
    try:
        with ThreadingHTTPServer((args.bind, args.port), BlueWeb) as serveur:
            print(f"BLUE-WEB | http://{args.bind}:{args.port} | Ctrl+C pour arrêter", flush=True)
            serveur.serve_forever()
    except KeyboardInterrupt:
        print("Serveur arrêté.")
    except OSError as erreur:
        raise SystemExit(f"Erreur du serveur | {erreur}")
