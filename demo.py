"""Démonstration isolée avec certificats temporaires."""
import os, subprocess, sys, tempfile
from pathlib import Path
R = Path(__file__).resolve().parent
AGENTS = ("red-kali", "red-ubuntu", "blue-web", "blue-honey", "blue-app")
def commande(*args):
    p = subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError(p.stdout[-1400:])
    return p.stdout

def certificats(base):
    ca = base / "CA"
    ca.mkdir()
    cle, crt = ca / "ca.key", ca / "ca.crt"
    algo = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes"]
    commande("openssl", "req", "-x509", *algo, "-days", "1", "-subj", "/CN=CyberArena-Test",
             "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign",
             "-keyout", cle, "-out", crt)
    for i, nom in enumerate((*AGENTS, "soc-ctrl"), 1):
        dossier = base / nom.upper()
        dossier.mkdir()
        csr, ext = dossier / "demande.csr", dossier / "extensions.cnf"
        usage = "clientAuth" if nom == "soc-ctrl" else "serverAuth"
        ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                       f"extendedKeyUsage={usage}\nsubjectAltName=DNS:{nom}\n")
        commande("openssl", "req", "-new", *algo, "-subj", "/CN="+nom,
                 "-keyout", dossier / (nom+".key"), "-out", csr)
        commande("openssl", "x509", "-req", "-in", csr, "-CA", crt, "-CAkey", cle,
                 "-set_serial", str(i), "-days", "1", "-extfile", ext, "-out", dossier / (nom+".crt"))

def demo():
    os.umask(0o077)
    for dossier in ("results", "logs"):
        (R / dossier).mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        certificats(Path(temp))
        os.environ["CYBERARENA_PKI_DEMO"] = temp
        for args, marques in [
            (["verifier.py"], ["11/11"]),
            (["integration_locale.py"], ["14/14"]),
            (["controller.py", "campagne", "--pause", "0.2"], ["'OK': 6", "'ERREUR': 0", "'ANNULE': 0"]),
            (["valider_s8.py"], ["6/6", "14/14", "8/8"])]:
            sortie = commande(sys.executable, *args)
            if not all(m in sortie for m in marques):
                raise RuntimeError(sortie[-1200:])
            print("OK", args[0], "|", sortie.strip().splitlines()[-1], flush=True)
    print("Démonstration locale validée")

if __name__ == "__main__":
    os.chdir(R)
    try:
        demo()
    except (OSError, RuntimeError) as exc:
        sys.exit(str(exc))
