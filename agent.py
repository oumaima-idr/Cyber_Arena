"""Agent RPC de laboratoire, local par défaut."""
import argparse
import socket
from common import IP, PORTS, contexte, envoyer, recevoir

def erreur(ident, code, message):
    return {"jsonrpc": "2.0", "id": ident, "error": {"code": code, "message": message}}

def traiter(agent, req):
    # Sous-ensemble pédagogique : objet unique, id texte obligatoire.
    if (not isinstance(req, dict) or req.get("jsonrpc") != "2.0"
            or not isinstance(req.get("id"), str) or not 1 <= len(req["id"]) <= 64
            or not isinstance(req.get("method"), str)):
        return erreur(None, -32600, "Requête invalide")
    ident = req["id"]
    methode = req["method"]
    params = req.get("params", {})
    role = agent.split("-")[0]
    autorisees = {"red": {"status", "run_test"}, "blue": {"status", "get_alerts"}}
    if methode not in autorisees[role]:
        return erreur(ident, -32601, "Méthode indisponible")
    if methode == "run_test":
        if (not isinstance(params, dict) or set(params) != {"scenario", "timeout"}
                or params["scenario"] != "http_normal"
                or type(params["timeout"]) is not int or not 1 <= params["timeout"] <= 10):
            return erreur(ident, -32602, "Attendu : http_normal et timeout entier de 1 à 10")
        # Simulation explicite : aucun trafic HTTP envoyé.
        resultat = {"simulation": True, "scenario": "http_normal", "validation": "OK"}
    elif params != {}:
        return erreur(ident, -32602, "Aucun paramètre attendu")
    elif methode == "status":
        resultat = {"name": agent, "role": role, "status": "OK"}
    else:
        resultat = {"simulation": True, "alerts": []}
    return {"jsonrpc": "2.0", "id": ident, "result": resultat}

def servir(agent):
    ctx = contexte(agent)
    with socket.create_server((IP[agent], PORTS[agent])) as serveur:
        import threading
        import emetteur_config as udp
        from common import CONFIG
        udp.INTERVALLE = CONFIG["intervalle"]
        threading.Thread(target=udp.envoyer, args=(agent, (IP["soc-ctrl"], CONFIG["udp"]), IP[agent]), daemon=True).start()
        print(agent, "en écoute sur", serveur.getsockname(), flush=True)
        while True:
            client, pair = serveur.accept()
            if pair[0] != IP["soc-ctrl"]:
                client.close()
                continue
            try:
                with client:
                    client.settimeout(5)
                    with ctx.wrap_socket(client, server_side=True) as tls:
                        if ("DNS", "soc-ctrl") not in tls.getpeercert().get("subjectAltName", ()):
                            print("Identité refusée")
                            continue
                        try:
                            reponse = traiter(agent, recevoir(tls))
                        except (ValueError, RecursionError):
                            reponse = erreur(None, -32700, "Message illisible")
                        envoyer(tls, reponse)
                        print(agent, "soc-ctrl", reponse["id"], reponse.get("error", "OK"), flush=True)
            except OSError as exc:
                print("Échange interrompu", exc, flush=True)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True, choices=PORTS)
    try:
        servir(parser.parse_args().agent)
    except KeyboardInterrupt:
        print("Arrêt")
    except OSError as exc:
        raise SystemExit(f"Démarrage impossible : {exc}")
