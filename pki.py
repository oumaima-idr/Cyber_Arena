"""Certificats mTLS pour un laboratoire privé. Nécessite OpenSSL 3."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from common import PORTS

BASE = Path.home() / ".cyberarena"
CA = BASE / "CA"
RACINE = CA / "ca.crt"
SECRET = CA / "ca.key"
ALGO = ["-newkey","ec","-pkeyopt","ec_paramgen_curve:prime256v1","-nodes"]

def ssl(*args):
    p = subprocess.run(["openssl", *args], capture_output=True)
    if p.returncode:
        raise ValueError(p.stderr.decode(errors="replace"))
    return p.stdout

def empreinte(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def nouveau(p):
    if p.exists():
        raise ValueError(f"{p} existe déjà. Aucune rotation automatique.")

def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("autorite")
    for action in ("demande","signer","installer"):
        a = actions.add_parser(action)
        a.add_argument("nom", choices=[*PORTS,"soc-ctrl"])
        if action == "signer":
            a.add_argument("csr", type=Path)
            a.add_argument("sha256")
        if action == "installer":
            a.add_argument("ca", type=Path)
            a.add_argument("sha256")
            a.add_argument("certificat", type=Path)
    arg = parser.parse_args()
    CA.mkdir(mode=0o700, parents=True, exist_ok=True)
    if arg.action == "autorite":
        nouveau(RACINE)
        nouveau(SECRET)
        ssl("req","-x509",*ALGO,"-days","365","-subj","/CN=CyberArena-Lab",
            "-addext","basicConstraints=critical,CA:TRUE,pathlen:0",
            "-addext","keyUsage=critical,keyCertSign,cRLSign","-keyout",SECRET,"-out",RACINE)
        print(RACINE, "SHA256", empreinte(RACINE))
        return
    nom = arg.nom
    dossier = BASE / nom.upper()
    dossier.mkdir(mode=0o700, exist_ok=True)
    cle = dossier / (nom+".key")
    csr = dossier / (nom+".csr")
    cert = dossier / (nom+".crt")
    usage, but = ("clientAuth","sslclient") if nom == "soc-ctrl" else ("serverAuth","sslserver")
    if arg.action == "demande":
        nouveau(cle)
        nouveau(csr)
        ssl("req","-new",*ALGO,"-subj","/CN="+nom,"-keyout",cle,"-out",csr)
        print(csr, "SHA256", empreinte(csr))
    elif arg.action == "signer":
        sortie = CA / (nom+".crt")
        nouveau(sortie)
        with tempfile.TemporaryDirectory() as tmp:
            fichier = Path(tmp)/"requete.csr"
            fichier.write_bytes(arg.csr.read_bytes())
            if empreinte(fichier) != arg.sha256.lower():
                raise ValueError("Empreinte CSR différente")
            sujet = ssl("req","-in",fichier,"-noout","-subject","-nameopt","RFC2253").decode()
            if sujet.partition("=")[2].strip() != "CN="+nom:
                raise ValueError("Nom CSR incohérent")
            ext = Path(tmp)/"extensions.cnf"
            ext.write_text("basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\n"
                           f"extendedKeyUsage={usage}\nsubjectAltName=DNS:{nom}\n")
            ssl("x509","-req","-in",fichier,"-CA",RACINE,"-CAkey",SECRET,
                "-set_serial","0x"+os.urandom(16).hex(),"-days","90","-extfile",ext,"-out",sortie)
        print(sortie, "et", RACINE, "SHA256 CA", empreinte(RACINE))
    else:
        nouveau(cert)
        with tempfile.TemporaryDirectory() as tmp:
            ca, crt = Path(tmp)/"ca.crt", Path(tmp)/"cert.crt"
            ca.write_bytes(arg.ca.read_bytes())
            crt.write_bytes(arg.certificat.read_bytes())
            if empreinte(ca) != arg.sha256.lower() or (RACINE.exists() and RACINE.read_bytes()!=ca.read_bytes()):
                raise ValueError("Autorité différente")
            ssl("verify","-CAfile",ca,"-purpose",but,"-verify_hostname",nom,crt)
            if ssl("pkey","-in",cle,"-pubout") != ssl("x509","-in",crt,"-pubkey","-noout"):
                raise ValueError("Certificat et clé différents")
            if not RACINE.exists():
                RACINE.write_bytes(ca.read_bytes())
            cert.write_bytes(crt.read_bytes())
        print("Certificat installé", nom)

if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
