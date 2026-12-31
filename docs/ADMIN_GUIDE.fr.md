# Guide de l'administrateur

[English](ADMIN_GUIDE.md)

Ce guide installe PoliSight sur un serveur du réseau de l'organisation, avec
ou sans accès à internet, et indique comment l'exploiter. Il suppose Linux et
Docker Engine avec le module Compose. Une section, en fin de guide, couvre
l'installation sans Docker.

PoliSight n'a jamais besoin d'internet pour fonctionner. Rien, dans le
logiciel, n'appelle un service hébergé, un point de télémétrie ou un réseau
de diffusion de contenu, et il ne télécharge rien. Aucun poids de modèle n'est
livré.

## 1. Ce qui s'exécute

| Élément | Où | Contenu |
|---|---|---|
| conteneur `app` | port 8000, publié sur `127.0.0.1` seulement | l'application web, l'exécuteur de tâches, le moteur |
| conteneur `db` | réseau interne, aucun port publié | comptes, études, tâches, journal d'audit (PostgreSQL 17) |
| volume `home` | `/var/lib/polisight` dans `app` | exécutions, exports, et le coffre de chaque exécution |
| volume `db` | données de PostgreSQL | |
| répertoire des données | monté en lecture seule sur `/data` dans `app` | les fichiers sources des études |

Le conteneur `app` s'exécute sous un utilisateur sans privilège, avec un
système de fichiers en lecture seule et sans aucune capacité Linux. La base
n'est joignable que par l'application.

## 2. Installer sur une machine connectée

```bash
git clone https://github.com/yacineoualid/PoliSight.git && cd PoliSight
```

Écrivez le mot de passe de la base dans un fichier que vous seul pouvez lire.
Le répertoire est ignoré par git.

```bash
mkdir -p secrets && (umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(32))" > secrets/db_password.txt)
```

Indiquez le répertoire qui contient les fichiers sources, puis démarrez. Le
premier démarrage construit l'image.

```bash
export POLISIGHT_DATA_DIR=/srv/polisight-data
```

```bash
docker compose up -d --build
```

Créez le premier administrateur. Le mot de passe est demandé à l'écran
(12 caractères au moins) et ne passe jamais en argument.

```bash
docker compose exec app polisight admin create-user --home /var/lib/polisight --username admin --role administrator
```

Vérifiez l'installation. La commande affiche une ligne par contrôle, puis
`PASS`.

```bash
python3 tools/smoke_test.py --base-url http://127.0.0.1:8000 --no-login
```

Pour voir le produit sur des données synthétiques avant toute étude réelle,
chargez la démonstration au lieu de créer l'administrateur à la main. Elle
crée quatre comptes (`admin`, `analyst`, `reviewer`, `decider`), affiche une
seule fois leur mot de passe commun, génère des données synthétiques et
exécute une première étude. Réservez-la à une instance d'essai.

```bash
docker compose exec app polisight demo --prepare-only --home /var/lib/polisight --packs /opt/polisight/packs
```

## 3. Installer sur un serveur sans accès à internet

Sur une machine connectée de même architecture, construisez le lot :

```bash
cd web && npm ci && npm run build && cd ..
```

```bash
python tools/build_offline_bundle.py --out dist-offline --version 0.1.0
```

Transportez `dist-offline/` jusqu'au serveur sur un support autorisé. Sur le
serveur :

```bash
cd dist-offline && sha256sum -c --quiet SHA256SUMS && echo "bundle intact"
```

```bash
docker load -i images.tar
```

Suivez ensuite la section 2 à partir de l'étape du mot de passe, dans le
répertoire du lot, avec la version de l'image et sans `--build` :

```bash
POLISIGHT_VERSION=0.1.0 docker compose up -d
```

Le lot contient les deux images de conteneur, les paquets Python verrouillés,
le paquet de PoliSight avec l'interface construite, le fichier Compose, les
packs d'étude et la documentation. Il ne contient ni donnée, ni secret, ni
modèle.

## 4. Servir le réseau de l'organisation

L'application est publiée sur `127.0.0.1`. Placez devant elle le serveur
mandataire inverse de l'organisation, avec un certificat de l'autorité
interne, et démarrez l'application avec des cookies sécurisés en ajoutant
ceci au service `app` dans un fichier `compose.override.yaml` :

```yaml
services:
  app:
    command: ["serve", "--home", "/var/lib/polisight", "--packs", "/opt/polisight/packs",
              "--data-root", "/data", "--host", "0.0.0.0", "--port", "8000", "--secure-cookies"]
```

Ne publiez pas le port 8000 sur une adresse routable sans TLS : les sessions
circuleraient en clair.

## 5. Connexions sortantes

PoliSight n'ouvre aucune connexion sortante, sauf vers le serveur de modèle
local s'il en est configuré un (section 8). Cela est vérifié à chaque
modification : toute la chaîne de traitement s'exécute avec les connexions
sortantes bloquées.

L'architecture ne repose pas sur cette seule promesse. Le conteneur `db` n'a
aucune route vers l'extérieur. Le conteneur `app` est placé sur un réseau en
pont parce qu'il publie un port ; Docker lui laisserait donc joindre d'autres
machines. Sur un serveur qui n'est pas déjà isolé, interdisez le trafic
sortant du pont Docker au pare-feu de l'hôte, en n'autorisant que l'adresse du
serveur de modèle s'il existe. Avec nftables, par exemple, rejetez les paquets
transférés dont l'interface d'entrée est le pont `polisight_frontend` et dont
la destination n'est pas cette adresse.

## 6. Données et études

Les fichiers sources arrivent sur le serveur de deux façons :

- **Depuis le répertoire des données.** Un analyste désigne un pack d'étude et un
  sous-répertoire de `/data` ; un chemin situé en dehors est refusé.
- **Par le navigateur.** Un analyste envoie des fichiers lorsqu'il crée une étude étape par
  étape. Ils sont écrits tels quels sous `home` (`uploads/draft-N`), lisibles par le seul
  compte de service, et ne sont jamais renvoyés. Leur type et leur taille (200 Mo au plus)
  sont vérifiés, et le journal d'audit garde leur empreinte.

Les fichiers envoyés sont des données brutes, avec des identifiants. Dans Administration,
*Fichiers envoyés* liste leurs noms, tailles et dates, jamais leur contenu, et permet de les
supprimer une fois faites les exécutions nécessaires. Une étude dont les fichiers ont été
supprimés garde ses exécutions mais ne peut plus en lancer. Pour refuser les envois, ajoutez
`--no-upload` à la commande `serve` (la section 4 montre où). Un proxy inverse a sa propre
limite de taille des requêtes ; avec nginx, réglez `client_max_body_size 200m`.

Les études créées dans le navigateur sont des packs d'étude comme les autres, sous `home`
(`packs/<name>/pack.yaml`). Ils contiennent des déclarations et des noms de colonnes, aucune
donnée.

Chaque exécution écrit dans son propre répertoire sous `home`
(`runs/study-N/run-M`) et possède son propre coffre (`vaults/study-N/run-M`).
Le coffre contient, chiffrée, la correspondance entre les pseudonymes et les
identifiants d'origine, avec sa clé. Pour une séparation plus stricte, montez
`vaults/` depuis un autre volume, lisible par le seul compte de service, et
sauvegardez-le à part des exécutions.

La taille minimale de cellule est de cinq et s'applique à chaque tableau,
graphique, export et entrée de modèle. C'est une propriété du pack d'étude
(`privacy.min_cell`) ; il est permis de la relever, et refusé de la descendre
sous cinq.

## 7. Comptes, rôles et journal d'audit

| Rôle | Peut |
|---|---|
| administrateur | gérer les comptes, lire le journal d'audit, configurer le serveur de modèle, lister et supprimer les fichiers envoyés ; ne voit aucun contenu d'étude |
| analyste | créer des études (envoi de fichiers compris), des plans et des exécutions, travailler sur les documents et les contributions, décider des noms non rapprochés, lire les résultats agrégés et le journal de préparation, comparer des exécutions, demander des brouillons, télécharger les rapports |
| expert relecteur | nommer, accepter, amender ou rejeter chaque constat, signer la revue d'une exécution, accepter ou rejeter les textes proposés, télécharger les rapports |
| décideur | lire les constats validés, les textes acceptés et les rapports des exécutions dont un expert a signé la revue |

Cinq échecs de connexion verrouillent un nom pendant cinq minutes. Modifier
un compte ferme ses sessions.

Chaque connexion, refus, consultation, exécution, décision, export (avec
l'empreinte du fichier) et accès au coffre est inscrit au journal d'audit
(Administration, Journal d'audit). La base refuse de modifier ou de supprimer
ses lignes. Un administrateur de base de données pourrait néanmoins retirer
cette protection : si vos règles l'exigent, versez le journal dans un stockage
non réinscriptible au moyen d'un export planifié :

```bash
docker compose exec db psql -U polisight -c "\copy (select * from audit_log order by id) to stdout csv header" > audit-$(date +%F).csv
```

Le journal contient des identifiants et des effectifs. Il ne contient ni
texte de constat, ni commentaire, ni nom d'unité.

## 8. Serveur de modèle local (facultatif)

Les rapports n'ont besoin d'aucun modèle de langue. Si l'organisation en
exploite un (Ollama, serveur llama.cpp, vLLM) sur une machine de son réseau,
l'administrateur saisit son adresse et le nom local du modèle sous
Administration, Modèle de langue. PoliSight refuse une adresse qui n'est ni
privée ni locale, ainsi qu'un nom de modèle qui renvoie vers un service
hébergé. `docs/LLM.md` (en anglais) décrit la mise en place, y compris
l'installation des poids du modèle sans accès à internet. Le modèle reçoit des
constats agrégés validés, des passages de documents de politique publique, des
contributions sans coordonnées, et des résumés de colonnes (en-têtes, types,
effectifs, valeurs que partagent cinq lignes ou plus, jamais d'une colonne qui
identifie quelqu'un). Ses textes restent des brouillons tant qu'un expert ne les a
pas acceptés. Un second nom, pour un modèle de plongements, améliore la recherche
dans les documents ; il est facultatif.

Le serveur de modèle ne fait pas partie de l'ensemble Compose : il lui faut
un processeur graphique et ses propres règles d'exploitation, et ses poids
sont à obtenir par l'organisation.

## 9. Sauvegarde et restauration

Sauvegardez trois choses, ensemble : la base, le volume `home`, le secret.

```bash
docker compose exec db pg_dump -U polisight -Fc polisight > polisight-db-$(date +%F).dump
```

```bash
docker run --rm -v polisight_home:/home:ro -v "$PWD":/backup alpine tar czf /backup/polisight-home-$(date +%F).tgz -C /home .
```

La seconde archive contient les coffres : conservez-la chiffrée, avec la même
protection que les données sources. Pour restaurer, démarrez un ensemble
vide, restaurez la base avec `pg_restore`, puis décompressez l'archive dans
le volume `home`.

## 10. Mise à niveau

Chargez ou construisez la nouvelle image, puis `docker compose up -d`. La
base enregistre la version de son schéma. Un PoliSight plus récent applique
ses étapes de schéma au démarrage ; un PoliSight plus ancien refuse d'ouvrir
une base écrite par une version plus récente et le dit dans son journal, sans
rien modifier. Sauvegardez avant chaque mise à niveau.

Les exécutions sont immuables. Une mise à niveau ne réécrit jamais une
exécution terminée ; son manifeste nomme les versions qui l'ont produite.

## 11. Sans Docker

Sur une seule machine, avec Python 3.11 à 3.13 :

```bash
python3 -m venv /opt/polisight-venv && /opt/polisight-venv/bin/pip install --no-index --find-links wheelhouse --require-hashes -r requirements-runtime.lock
```

```bash
/opt/polisight-venv/bin/pip install --no-index --no-deps polisight-*.whl
```

```bash
/opt/polisight-venv/bin/polisight serve --home /var/lib/polisight --packs packs --data-root /srv/polisight-data
```

Sans `POLISIGHT_DATABASE_URL`, la base est un fichier SQLite dans le
répertoire de l'instance, ce qui suffit pour une machine et quelques
utilisateurs. Les rapports PDF ont besoin de la bibliothèque Pango fournie
par les paquets du système ; les rapports HTML et Word n'en ont pas besoin.

## 12. Réglages

| Variable ou option | Signification |
|---|---|
| `POLISIGHT_DATA_DIR` | répertoire de l'hôte monté en lecture seule sur `/data` |
| `POLISIGHT_BIND`, `POLISIGHT_PORT` | adresse et port publiés (par défaut `127.0.0.1`, `8000`) |
| `POLISIGHT_VERSION` | étiquette de l'image de l'application (par défaut `local`) |
| `POLISIGHT_DATABASE_URL` | adresse SQLAlchemy ; `{password}` est remplacé par le contenu du fichier désigné par `POLISIGHT_DATABASE_PASSWORD_FILE` |
| `POLISIGHT_PASSWORD` | mot de passe pour `admin create-user` et `demo` lorsqu'aucun terminal n'est attaché ; préférez la saisie à l'écran |
| `--secure-cookies` | marque le cookie de session `Secure` ; requis derrière TLS |
| `--data-root` | répertoires dans lesquels une étude peut désigner ses données |
| `--no-upload` | refuser les fichiers envoyés depuis le navigateur |

## 13. PoliSight sur l'ordinateur d'une personne

Un évaluateur peut utiliser PoliSight sans serveur, sur son ordinateur Windows : voir `docs/PERSONAL_GUIDE.md`.
Pour le service informatique :

- **Ce que fait le programme d'installation.** Il place un Python privé, les bibliothèques et l'application dans
  `%LOCALAPPDATA%\Programs\PoliSight`, pour cet utilisateur seulement, sans droits d'administrateur. Les études
  sont dans `%LOCALAPPDATA%\PoliSight` ; une mise à jour ou une suppression n'y touche jamais. Il n'ajoute ni
  service, ni tâche planifiée, ni règle de pare-feu.
- **Réseau.** Le programme n'écoute que sur `127.0.0.1`, ne répond qu'à ce nom et n'ouvre aucune connexion.
- **Modèle de langue.** Il est facultatif, et installé par un autre programme, `polisight setup`, après l'accord de
  la personne. Il télécharge 3,4 ou 5,2 Go, en HTTPS, depuis `github.com`, `release-assets.githubusercontent.com`,
  `registry.ollama.ai` et des adresses qui finissent par `.r2.cloudflarestorage.com`, vers lesquelles cette
  bibliothèque renvoie pour ses fichiers. Il utilise le serveur mandataire et les certificats de Windows. Il envoie
  le nom des fichiers et rien d'autre, et compare chacun à une empreinte enregistrée. Le moteur et le modèle vont
  dans `%LOCALAPPDATA%\PoliSight-model`, qu'il est inutile de sauvegarder et qui est supprimé avec PoliSight. Le
  moteur n'écoute que sur `127.0.0.1`, avec ses modèles en ligne désactivés : PoliSight le lit dans son journal, et
  ne l'utilise pas autrement. Si ces adresses sont fermées, préparez un dossier sur un autre ordinateur qui a
  PoliSight, et donnez-le à la personne :

```powershell
& "$env:LOCALAPPDATA\Programs\PoliSight\python\python.exe" -m polisight.cli setup --prepare D:\polisight-model
```

- **Origine.** Le programme d'installation est construit à partir du dépôt public, par la tâche `windows`. Le
  Python privé et chaque bibliothèque sont comparés à une empreinte enregistrée. Il n'est pas signé : comparez son
  empreinte SHA-256 à celle qui est publiée avec lui. Vous pouvez le signer pour votre propre usage.
- **Sans question**, pour un déploiement dans la session de l'utilisateur :

```powershell
.\PoliSight-<version>-windows-x64.exe /VERYSILENT /CURRENTUSER
```

- **Chiffrement du disque.** Le coffre d'une étude protège les noms contre quelqu'un qui reçoit les résultats, non
  contre quelqu'un qui détient le disque : la clé est sur le même disque. BitLocker doit être activé. Pour le
  vérifier, dans un terminal ouvert en tant qu'administrateur :

```powershell
manage-bde -status C:
```

  La réponse attendue est « Protection activée ». Pour l'activer : Panneau de configuration, Chiffrement de lecteur
  BitLocker, Activer BitLocker, et gardez la clé de récupération loin de l'ordinateur.
- **Copies.** Incluez `%LOCALAPPDATA%\PoliSight` dans la sauvegarde de l'ordinateur, vers un emplacement chiffré.
  Ce dossier contient des données personnelles dès qu'une étude en contient.
- **Une seule personne analyse et relit.** Chaque rapport le dit. Pour une évaluation qui engage l'organisation,
  préférez le serveur, un compte pour une seconde personne sur le même ordinateur, ou une relecture depuis un autre
  ordinateur (`docs/PERSONAL_GUIDE.fr.md`).
- **Fichiers de relecture.** Sur un ordinateur personnel, PoliSight peut écrire un fichier de résultats publiés pour un
  collègue. Il ne contient aucune donnée, aucun nom de colonne et aucun effectif sous le minimum, et PoliSight ne
  l'envoie jamais. C'est la personne qui l'envoie : dites par quels moyens votre organisation l'autorise. La clé qui
  signe les réponses est dans le dossier `identity` du dossier de PoliSight. Une copie de ce dossier sur un autre
  ordinateur signe au même nom.
