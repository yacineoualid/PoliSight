# PoliSight

[English](README.md)

PoliSight transforme les registres administratifs d'un dispositif public de
soutien en un portrait documenté de ses bénéficiaires : qui ils sont, comment
ils se regroupent, quels cas sont atypiques, comment les cohortes d'entrée
évoluent. Il met en œuvre la méthode d'une thèse de doctorat sur
l'apprentissage non supervisé pour l'évaluation des politiques publiques
(`docs/METHOD.md`).

Il s'exécute sur les machines de l'organisation. Aucune donnée ne quitte le
réseau.

PoliSight décrit une structure. Il n'estime pas l'effet causal d'une
politique, il ne note ni n'étiquette aucune unité, et ses segments ne sont pas
des catégories administratives.

## État du projet

Les sept jalons de la spécification (`docs/SPEC.md`, section 11) sont
construits : le moteur de préparation des données, deux dossiers d'étude, des
générateurs de données synthétiques, l'analyse (segmentation, cas atypiques,
cohortes, thèmes) et son registre de constats, le contrôle de divulgation,
les rapports en français et en anglais (HTML, Word, PDF), une couche
facultative de modèle de langue local, l'application web avec rôles, revue
d'expert, comparaison d'exécutions et journal d'audit, le conditionnement
(image de conteneur, fichier Compose, lot hors ligne), et un module séparé
qui prépare une évaluation d'impact. Aucune version n'est encore publiée, et
la réplication sur les données de la thèse reste à rapporter par l'auteur.

## Le voir en deux minutes

Avec Python 3.11 à 3.13 et Node 20 ou plus, sur données synthétiques
uniquement :

```bash
pip install -e ".[web]"
```

```bash
cd web && npm ci && npm run build && cd ..
```

```bash
polisight demo
```

La commande écrit des données synthétiques, crée quatre comptes (`admin`,
`analyst`, `reviewer`, `decider`), affiche leur mot de passe une seule fois,
exécute une première étude et sert l'application sur `http://127.0.0.1:8000`.
L'interface est disponible en français et en anglais. Connectez-vous comme
`reviewer` pour statuer sur les constats et signer la revue, puis comme
`decider` pour voir ce que reçoit un décideur. Tout se trouve sous
`~/.polisight-demo` ; supprimez ce répertoire pour recommencer.

## Installer sur un serveur

```bash
mkdir -p secrets && (umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(32))" > secrets/db_password.txt)
```

```bash
POLISIGHT_DATA_DIR=/srv/polisight-data docker compose up -d --build
```

```bash
docker compose exec app polisight admin create-user --home /var/lib/polisight --username admin --role administrator
```

L'ensemble comprend l'application et sa base PostgreSQL, publiées sur cette
machine seulement. Le guide de l'administrateur (`docs/ADMIN_GUIDE.md`, en
anglais) couvre TLS, l'installation sur un serveur sans accès à internet, les
sauvegardes, les mises à niveau et le journal d'audit. Le guide de
l'utilisateur (`docs/USER_GUIDE.md`, en anglais) suit une étude rôle par rôle.

## Ce que voit chaque rôle

| Rôle | Accès |
|---|---|
| administrateur | comptes, journal d'audit, serveur de modèle ; aucun contenu d'étude |
| analyste | études, exécutions, résultats agrégés, journal de préparation, comparaison, rapports |
| relecteur | nomme, accepte, amende ou rejette chaque constat, signe la revue, accepte ou rejette les textes proposés |
| décideur | constats validés, textes acceptés et rapports des exécutions signées |

Aucun écran ne montre de ligne individuelle. Aucun chiffre ne repose sur moins
de cinq unités : une cellule plus petite est masquée.

## Modèle de langue local (facultatif)

Les rapports n'ont besoin d'aucun modèle de langue. Si l'organisation en
exploite un sur son réseau (Ollama, serveur llama.cpp, vLLM), PoliSight peut
lui demander de rédiger des propositions à partir des constats validés. Le
modèle ne reçoit que des agrégats. Ses réponses sont contrôlées et restent des
brouillons tant qu'un relecteur ne les a pas acceptées. Un serveur situé hors
du réseau est refusé. Voir `docs/LLM.md`.

## Préparer une évaluation d'impact

L'analyse de PoliSight ne formule aucune affirmation causale. Un module
séparé indique ce qu'exigerait une évaluation d'impact ultérieure et ce dont
l'étude dispose déjà : des segments pour stratifier, un calendrier de
cohortes, un vivier de comparaison, un résultat observé après l'entrée.

```bash
polisight counterfactual --pack packs/training_jobseekers --run /tmp/polisight-training/run --data /tmp/polisight-training/data
```

Lorsqu'un dossier d'étude déclare un vivier de comparaison (des candidats non
entrés, par exemple) et un résultat observé après l'entrée pour les deux
groupes, le module calcule aussi une comparaison appariée et, si le même
résultat est connu avant l'entrée, une différence de différences. Chaque
chiffre est accompagné des hypothèses dont il dépend, qu'aucune de ces
données ne permet de vérifier. La sortie est écrite à part, sous son propre
libellé, et n'entre jamais dans les constats, les rapports ni les entrées
d'un modèle de langue. Le cas de la thèse n'a pas de vivier de comparaison :
le module y énumère ce qui manque et ne produit aucune estimation.

## Données réelles

Les données réelles restent hors de ce dépôt, toujours. Les commandes
n'affichent que des résultats agrégés : effectifs, indices, réussite ou échec.

## Dossiers d'étude

Tout ce qui est propre à une politique se trouve dans un dossier d'étude
(`packs/`) : sources, en-têtes, règles de nettoyage, tables de correspondance,
appariement, variables. Le moteur n'en contient rien. Deux dossiers sont
fournis : `dz_startup_label`, le cas de la thèse (entreprises, registres
Excel, textes en français et en arabe), et `training_jobseekers`, un second
cas fictif (personnes, fichiers CSV, textes en anglais) qui montre qu'un
nouveau cas demande un nouveau dossier et aucun changement du moteur.

## Contribuer

Voir `CONTRIBUTING.md` et `CODE_OF_CONDUCT.md`. Ne joignez jamais de données
réelles à un signalement. Les failles de sécurité se signalent en privé
(`SECURITY.md`). Pour citer le logiciel : `CITATION.cff`.

## Licence

Code : MIT (`LICENSE`). Documentation : CC BY 4.0. Le contenu de
`reference/replication_package/` conserve son propre fichier de licence.
