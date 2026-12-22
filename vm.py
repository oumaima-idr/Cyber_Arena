"""Mode laboratoire. Ne démarre jamais de copies locales des agents distants."""
import argparse
import signal
import sys
from threading import Event
import common as c

def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=("plan","agent","presence","status","verifier","campagne"))
    cli.add_argument("nom", nargs="?", choices=list(c.PORTS))
    args = cli.parse_args()
    if (args.action in ("agent","status")) != bool(args.nom):
        cli.error("Préciser un agent uniquement pour agent ou status")
    c.mode_vm()
    if args.action == "plan":
        for nom, ip in c.IP.items():
            print(nom, ip, "TCP" if nom in c.PORTS else "UDP", c.PORTS.get(nom,c.CONFIG["udp"]))
        return
    if args.action == "agent":
        from agent import servir
        servir(args.nom)
    elif args.action == "presence":
        import recepteur_config as udp
        udp.SEUIL = c.CONFIG["seuil"]
        udp.surveiller((c.IP["soc-ctrl"], c.CONFIG["udp"]), c.IP)
    elif args.action == "status":
        from rpc_cli import appeler
        rep = appeler(args.nom, "status", {}).get("result")
        if rep != dict(name=args.nom, role=args.nom.split("-")[0], status="OK"):
            raise ValueError("Statut ou identité inattendu")
        print("OK", args.nom, c.IP[args.nom])
    elif args.action == "verifier":
        from verifier import tester
        tester()
    elif args.action == "campagne":
        from controller import campagne
        stop = Event()
        signal.signal(signal.SIGINT, lambda *_: stop.set())
        print("RPC sur VM • scénarios simulés")
        campagne(stop, 0.2)
        if stop.is_set():
            sys.exit(130)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, ValueError, RuntimeError, KeyError) as exc:
        sys.exit(f"Arrêt : {exc}. Vérifier config/reseau.json, le routage et ~/.cyberarena.")
