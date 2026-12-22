# CyberArena | Guide d’équipe

Deux modes sont disponibles. **demo.py** exécute le TP sur une seule machine. **vm.py** relie un contrôleur et cinq agents sur le réseau privé du laboratoire. Il faut le même code et la même configuration réseau sur les six machines. Chaque identité garde sa propre clé privée.

## 1. Premier lancement

Sous Linux ou WSL, ouvrir un terminal à la racine du projet extrait. Prévoir Python 3.10 ou plus récent, OpenSSL 3 et Git pour les mises à jour. Aucun paquet pip supplémentaire. Sur Ubuntu, si nécessaire, utiliser `sudo apt update && sudo apt install python3 openssl git`. Exécuter ensuite les scripts avec le compte habituel.

    python3 --version
    openssl version
    python3 demo.py
    python3 vm.py plan

La démo crée ses propres certificats temporaires. Elle doit afficher 11/11, 14/14, un journal de campagne et 8/8. Les résultats restent dans results/. Les quatre codes HTTP attendus sont 200, 403, 404 et 503. Le serveur HTTP de test reste volontairement local. Les scripts historiques lancés directement peuvent chercher ../Seance_5. Utiliser les deux points d’entrée ci-dessus pour une installation autonome.

## 2. Confirmer le plan avant le déploiement

Ces adresses proviennent du guide du projet. Sur chaque VM, comparer la sortie de `ip -br -4 addr` à la ligne correspondante. Oumaima centralise les corrections dans **config/reseau.json**, puis tous récupèrent la même version. Les ports et délais communs aux deux modes restent dans config/local.json. La commande plan valide le format et les doublons. Elle ne teste pas le réseau.

| Machine | IP prévue | Réception | Rôle |
|---|---|---|---|
| soc-ctrl | 192.168.56.10 | UDP 9001 | Contrôleur |
| red-kali | 10.10.10.10 | TCP 9443 | Agent Red |
| red-ubuntu | 10.10.10.11 | TCP 9444 | Agent Red |
| blue-web | 172.16.10.10 | TCP 9445 | Agent Blue |
| blue-honey | 172.16.10.20 | TCP 9446 | Agent Blue |
| blue-app | 172.16.20.10 | TCP 9447 | Agent Blue |

Utiliser les IP des interfaces du laboratoire. Le contrôleur doit posséder son IP, ce qui n’est pas automatique sous WSL. Prévoir des routes aller et retour sans traduction d’adresse entre ces interfaces. Sur le pare-feu du laboratoire, limiter TCP à soc-ctrl vers le port de chaque agent et UDP aux cinq agents vers soc-ctrl sur 9001. Synchroniser les horloges. BLUE-CLIENT et SOC-WAZUH ne lancent aucun de ces cinq agents.

## 3. Certificats du laboratoire

Désigner une personne responsable de la signature sur un poste de confiance séparé. Les commandes suivantes créent une nouvelle autorité pour ce TP. Si votre équipe possède déjà une autorité, convenir d’une seule chaîne de confiance avant de commencer. Aucun secret ne va dans Git. Ne jamais transférer un fichier .key, ni le dossier ~/.cyberarena complet.

### A. Responsable de la signature, une seule fois

    python3 pki.py autorite

Conserver la clé de signature sur ce poste. Communiquer l’empreinte SHA256 du fichier ca.crt aux six responsables par un canal de confiance, par exemple de vive voix. Utiliser les fichiers publics tels quels sans copier-coller leur contenu.

### B. Sur chaque machine, y compris soc-ctrl

Exemple pour blue-web. Remplacer blue-web par le nom exact de sa ligne du tableau. Garder le même compte Linux pour l’installation et l’exécution.

    python3 pki.py demande blue-web

Transmettre uniquement le fichier .csr indiqué au responsable de la signature. Lui confirmer séparément le nom de la machine et l’empreinte affichée. Si la commande signale un fichier existant, conserver la clé et retrouver la demande dans ~/.cyberarena/BLUE-WEB/. Afficher son empreinte avec `sha256sum ~/.cyberarena/BLUE-WEB/blue-web.csr`.

### C. Responsable de la signature, pour chaque demande

Placer le fichier reçu à côté de pki.py temporairement. Remplacer EMPREINTE_CSR par les 64 caractères confirmés par le propriétaire. Vérifier son identité avant de signer.

    python3 pki.py signer blue-web blue-web.csr EMPREINTE_CSR

Renvoyer les deux fichiers publics indiqués, ca.crt et blue-web.crt. Répéter pour soc-ctrl et les autres agents. Le certificat soc-ctrl a l’usage client et les cinq autres ont l’usage serveur. Les certificats des machines durent 90 jours et l’autorité 365 jours. L’outil refuse d’écraser les fichiers existants. Le renouvellement est à organiser séparément.

### D. Sur la machine propriétaire de la demande

Déposer les deux fichiers reçus dans le dossier du projet temporairement. Remplacer EMPREINTE_CA par l’empreinte confirmée à l’étape A.

    python3 pki.py installer blue-web ca.crt EMPREINTE_CA blue-web.crt

Le script vérifie la chaîne, le nom, l’usage et la correspondance de la clé. Il installe les certificats dans ~/.cyberarena/. Pour le contrôleur, la commande est `python3 pki.py installer soc-ctrl ca.crt EMPREINTE_CA soc-ctrl.crt` après sa propre demande et signature.

## 4. Tester d’abord deux VM

Sur soc-ctrl, laisser ce terminal ouvert.

    python3 vm.py presence

Sur blue-web, lancer uniquement son agent.

    python3 vm.py agent blue-web

Sur soc-ctrl, dans un deuxième terminal à la racine du dépôt, lancer la vérification authentifiée.

    python3 vm.py status blue-web

Attendre ONLINE et OK blue-web. Le signal UDP indique une présence déclarée, filtrée par IP. Seul le statut RPC vérifie l’identité par mTLS. Pour vérifier la détection de perte, arrêter cet agent avec Ctrl+C, attendre plus de six secondes et le relancer. Si besoin, vérifier la configuration des deux machines avant de poursuivre.

## 5. Ajouter les quatre autres agents

Chaque ligne se lance sur la VM portant le même nom. Laisser les terminaux ouverts.

    python3 vm.py agent red-kali
    python3 vm.py agent red-ubuntu
    python3 vm.py agent blue-honey
    python3 vm.py agent blue-app

Sur soc-ctrl, attendre 5 ONLINE puis lancer les commandes ci-dessous dans le deuxième terminal.

    python3 vm.py verifier
    python3 vm.py campagne

Attendre 11/11 contrôles et six essais OK. La campagne échange de vraies requêtes RPC chiffrées avec les deux agents Red et simule le scénario http_normal. Les agents Blue renvoient une liste d’alertes simulée. Ces résultats ne prouvent ni une détection ni un blocage. La collecte Wazuh/Suricata et les mesures avant/après restent à intégrer. Les CSV et JSONL de campagne vont dans results/ sur soc-ctrl. Ctrl+C interrompt la campagne ou arrête le service du terminal concerné.

## Diagnostic

| Symptôme | Vérification |
|---|---|
| Cannot assign requested address | Vérifier que l’IP configurée appartient à cette VM. |
| Address already in use | Vérifier qu’aucun autre agent ou récepteur n’occupe ce port. |
| Absence de signal UDP | Vérifier la source, le routage, UDP 9001 et le terminal presence. |
| Délai RPC dépassé | Vérifier le démarrage de l’agent et la règle TCP correspondante. |
| Certificat refusé | Vérifier le nom, l’autorité, la date et le compte Linux. Conserver la vérification TLS active. |

## Partage

Publier le contenu extrait sur un dépôt GitHub privé, avec .gitignore. Vérifier les fichiers indexés avant le premier commit. Les coéquipiers clonent le dépôt puis lancent les commandes de leur rôle. Pour mettre à jour une copie propre, utiliser git pull --ff-only. La configuration privée des certificats reste dans le dossier personnel. Les anciens utilitaires de migration integrer_s8.py et preparer_s9.py et le tableau UDP historique ont été écartés de cette distribution. Le tableau actif est recepteur_config.py.
