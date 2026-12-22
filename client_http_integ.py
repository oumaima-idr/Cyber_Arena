"""CyberArena • Mesurer une requête HTTP ou HTTPS vers le service du TP."""
import argparse
import http.client
import json
import math
import ssl
import time


def tester(host, port, chemin="/", methode="GET", timeout=5, https=False):
    """Renvoie un dictionnaire réutilisable par le futur contrôleur."""
    protocole = "HTTPS" if https else "HTTP"
    classe = http.client.HTTPSConnection if https else http.client.HTTPConnection
    connexion = classe(host, port, timeout=timeout)
    resultat = dict(host=host, port=port, protocol=protocole, method=methode,
                    path=chemin, status_code=None, reason=None, success=False,
                    body_bytes=0, error=None)
    debut = time.perf_counter()
    try:
        connexion.request(methode, chemin, headers={"Connection": "close"})
        reponse = connexion.getresponse()
        resultat["status_code"] = reponse.status
        resultat["reason"] = reponse.reason

        # Lire jusqu'à la fin sans conserver tout le contenu en mémoire.
        while True:
            bloc = reponse.read(65536)
            if not bloc:
                break
            resultat["body_bytes"] += len(bloc)
        if reponse.length:
            raise http.client.IncompleteRead(b"", reponse.length)
        resultat["success"] = 200 <= reponse.status < 300
    except ConnectionRefusedError:
        resultat["error"] = "Connexion refusée"
    except TimeoutError:
        resultat["error"] = "Délai dépassé"
    except ssl.SSLError as erreur:
        resultat["error"] = f"TLS | {erreur}"
    except http.client.HTTPException as erreur:
        resultat["error"] = f"Protocole HTTP | {erreur}"
    except OSError as erreur:
        resultat["error"] = f"Réseau | {erreur}"
    finally:
        # Durée jusqu'à la lecture complète ou jusqu'à l'erreur.
        resultat["duration_ms"] = round((time.perf_counter() - debut) * 1000, 2)
        connexion.close()
    return resultat


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default="127.0.0.1", help="Adresse du serveur")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--path", default="/", help="Chemin, par exemple /maintenance")
    parser.add_argument("--method", choices=["GET", "HEAD"], default="GET")
    parser.add_argument("--timeout", type=float, default=5, help="Délai par opération en secondes")
    parser.add_argument("--https", action="store_true", help="Serveur TLS avec certificat vérifiable")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("Port attendu entre 1 et 65535")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("Le délai doit être positif et fini")
    if not args.path.startswith("/") or not args.path.isascii() or any(
            ord(c) <= 32 or ord(c) == 127 for c in args.path):
        parser.error("Utilise un chemin URL encodé commençant par /")
    mesure = tester(args.host, args.port, args.path, args.method, args.timeout, args.https)
    print(json.dumps(mesure, ensure_ascii=False, indent=2))
