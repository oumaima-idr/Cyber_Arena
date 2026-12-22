"""SOC-CTRL envoie une demande et vérifie la réponse."""
import argparse
import json
import socket
import uuid
from common import IP, PORTS, contexte, envoyer, recevoir

def appeler(agent, methode, params):
    ident = uuid.uuid4().hex
    requete = {"jsonrpc": "2.0", "id": ident, "method": methode, "params": params}
    ctx = contexte()
    with socket.create_connection((IP[agent], PORTS[agent]), timeout=5, source_address=(IP["soc-ctrl"], 0)) as tcp:
        with ctx.wrap_socket(tcp, server_hostname=agent) as tls:
            envoyer(tls, requete)
            rep = recevoir(tls)
            if (not isinstance(rep, dict) or rep.get("jsonrpc") != "2.0"
                    or rep.get("id") != ident or ("result" in rep) == ("error" in rep)):
                raise ValueError("Réponse incohérente ou identifiant différent")
            print(tls.version(), agent, "vérifié | id confirmé", ident)
            return rep

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent", required=True, choices=PORTS)
    parser.add_argument("--method", default="status")
    parser.add_argument("--params", default="{}")
    args = parser.parse_args()
    try:
        rep = appeler(args.agent, args.method, json.loads(args.params))
        print(json.dumps(rep, indent=2, ensure_ascii=False))
        if "error" in rep:
            raise SystemExit(2)
    except (OSError, ValueError, RecursionError) as exc:
        raise SystemExit(f"Échange impossible : {exc}")
