# PoliSight

[English](README.md)

**Voir qui un dispositif public atteint réellement, à partir des registres
qu'il tient déjà, sans qu'aucune donnée ne sorte des murs.**

PoliSight transforme les registres administratifs d'un dispositif public de
soutien en un portrait documenté de ses bénéficiaires : qui ils sont, comment
ils se regroupent, quels cas sont atypiques, comment les cohortes d'entrée
évoluent. Chaque résultat est un constat qu'un expert relit avant qu'un
décideur ne le voie. Il s'exécute sur les machines de l'organisation.

![Vue d'ensemble d'une exécution : unités, segments, constats et limites de l'analyse](docs/images/overview.png)

*Toutes les captures d'écran montrent des données synthétiques produites par
les générateurs fournis avec le projet. Elles sont prises dans l'interface en
anglais, sauf la vue du décideur.*

## Sommaire

- [Pourquoi PoliSight](#pourquoi-polisight)
- [Ce qu'il ne fait pas](#ce-quil-ne-fait-pas)
- [Fonctionnalités](#fonctionnalités)
- [Le parcours d'une étude](#le-parcours-dune-étude)
- [Le voir en deux minutes](#le-voir-en-deux-minutes)
- [Installer sur un serveur](#installer-sur-un-serveur)
- [La ligne de commande, pas à pas](#la-ligne-de-commande-pas-à-pas)
- [Garanties et tests qui les vérifient](#garanties-et-tests-qui-les-vérifient)
- [Documentation](#documentation)
- [État du projet](#état-du-projet)
- [Contribuer](#contribuer) et [Licence](#licence)

## Pourquoi PoliSight

Un dispositif de soutien récent est le plus souvent suivi par des comptages :
dossiers reçus, labels accordés, montants versés. Son effet ne peut pas
encore être mesuré, parce que les résultats ne sont pas observés, qu'il
n'existe pas de groupe de comparaison et que le dispositif change encore.
Pourtant, les registres qu'il remplit chaque jour en disent déjà beaucoup sur
ceux qui y entrent, et personne ne les lit dans leur ensemble.

PoliSight met en œuvre la méthode d'une thèse de doctorat sur l'apprentissage
non supervisé pour l'évaluation des politiques publiques, appliquée d'abord
au label start-up algérien (`docs/METHOD.md`). Ses objectifs :

- **Décrire avant de juger.** Donner à l'administration un portrait structuré
  de ses bénéficiaires (segments, cas atypiques, cohortes, thèmes des textes
  libres) tant qu'une évaluation d'impact n'est pas encore possible.
- **Rendre chaque résultat vérifiable.** Un résultat est un *constat* qui
  passe quatre filtres : statistique, robustesse, interprétabilité et revue
  d'expert. Rien n'atteint un décideur sans la décision d'un relecteur nommé.
- **Garder les données chez soi.** Sur site, sans service hébergé, sans
  télémétrie, et sans aucun chiffre qui repose sur moins de cinq unités.
- **Être réutilisable.** Tout ce qui est propre à une politique se trouve
  dans un pack d'étude déclaratif. Un nouveau dispositif demande un nouveau
  pack et aucun changement du moteur.
- **Préparer l'étape suivante.** Dire ce qu'exigerait une évaluation d'impact
  ultérieure, et ce dont l'étude dispose déjà.

## Ce qu'il ne fait pas

- Il ne présente jamais une description comme un effet. Un effet n'est rapporté
  que si un plan d'évaluation déclaré l'a produit, avec ses hypothèses, ses
  diagnostics et son intervalle, et seul un relecteur peut le valider.
- Il ne note, ne classe ni n'étiquette aucune unité. Aucune unité n'est
  qualifiée de fraude ou d'échec. Un cas atypique est un cas à examiner.
- Ses segments ne sont pas des catégories administratives et n'ont pas
  vocation à devenir des règles d'éligibilité.
- Il n'a besoin d'aucun modèle de langue. S'il en utilise un, celui-ci
  fonctionne sur le réseau de l'organisation et ne fait que proposer des
  brouillons.

## Fonctionnalités

### Une préparation des données que l'on peut auditer

- Lit les registres tels qu'ils sont (Excel, CSV), avec les en-têtes, les
  règles de nettoyage et les tables de correspondance déclarés dans le pack
  d'étude.
- Apparie les sources entre elles et rend compte de la qualité de
  l'appariement.
- Remplace les identifiants directs par des pseudonymes. La table de
  correspondance est chiffrée et conservée dans un coffre, à l'écart de
  l'analyse.
- Écrit un journal de chaque transformation, un audit de qualité et un
  dictionnaire des variables, pour que chaque chiffre puisse être retracé.

### Analyse

- **Segments** : k-moyennes, classification hiérarchique de Ward et mélanges
  gaussiens, comparés sur des indices de qualité et sur leur stabilité au
  rééchantillonnage.
- **Cas atypiques** : signalés seulement lorsque deux détecteurs sur trois
  s'accordent.
- **Cohortes** : comment la composition des entrants change dans le temps.
- **Texte** : thèmes des descriptions libres (dans le cas de la thèse, en
  français et en arabe).

![Onglet Structure : parts des segments, silhouette et stabilité](docs/images/structure.png)

![Onglet Dynamiques : composition des cohortes d'entrée dans le temps](docs/images/dynamics.png)

### Constats et revue d'expert

Chaque résultat est enregistré comme un constat, avec ses éléments de preuve
et ses quatre filtres. Il reste candidat tant qu'un relecteur ne l'a pas
nommé, accepté, accepté avec amendement ou rejeté, puis n'a pas signé la
revue de l'exécution.

![Constats et revue : un relecteur décide de chaque constat](docs/images/review.png)

### Ce que reçoit un décideur

Les constats validés et les textes acceptés, et rien d'autre, en français ou
en anglais.

![Vue du décideur, en français, après signature de la revue](docs/images/decision-maker-fr.png)

### Contrôle de divulgation

Tout ce qui quitte le magasin d'analyse (tableaux, graphiques, exports,
rapports, entrées d'un modèle de langue) franchit un contrôle : taille
minimale de cellule de cinq et masquage complémentaire. Les exports sont
accompagnés d'un manifeste qui donne l'empreinte de chaque fichier.

### Rapports

Des rapports déterministes en français et en anglais, en HTML, Word et PDF :
la même exécution donne les mêmes fichiers, à l'octet près. Après la
signature, un rapport relu ne contient que ce que le relecteur a accepté.

### Application web

- Quatre rôles, chacun avec sa zone :

  | Rôle | Accès |
  |---|---|
  | administrateur | comptes, journal d'audit, serveur de modèle, fichiers envoyés (noms et tailles) ; aucun contenu d'étude |
  | analyste | études, plans, exécutions, résultats agrégés, journal de préparation, documents, contributions, rapports |
  | relecteur | nomme, accepte, amende ou rejette chaque constat, signe la revue, accepte ou rejette les textes proposés |
  | décideur | constats validés, textes acceptés et rapports des exécutions signées |

- Aucun écran ne montre de ligne individuelle, et une cellule de moins de
  cinq unités est masquée.
- Comparaison d'exécutions, pour voir ce qui a changé entre deux exécutions
  d'une étude.
- Un journal d'audit, en ajout seul, de chaque accès.
- Interface en français et en anglais. Elle ne charge rien depuis un autre
  hôte.

### Une étude sans écrire de fichier

Un analyste peut créer une étude dans le navigateur : décrire la politique, envoyer les
fichiers, dire ce qu'est chaque colonne, écrire les questions, vérifier sur les données. Le
résultat est un pack d'étude ordinaire.

- Les colonnes qui nomment ou numérotent quelqu'un sont repérées d'abord. Avant cela, aucune
  valeur n'est montrée ; ensuite, seulement celles que partagent cinq lignes ou plus.
- Le moment où chaque colonne a été relevée (avant la politique, par elle, après elle) est
  demandé, jamais supposé.
- Le plan d'analyse, d'autres règles à simuler, les documents, le codage des contributions et
  les noms non rapprochés se travaillent aussi dans le navigateur.
- Le modèle local peut proposer des valeurs à partir d'un texte collé, et des rôles pour les
  colonnes. Rien n'est appliqué sans un clic.

![Colonnes d'un fichier : ce qui identifie quelqu'un, types, rôles et moment du relevé](docs/images/builder.png)

### Modèle de langue local (facultatif)

Si l'organisation exploite un modèle sur son propre réseau (Ollama, serveur
llama.cpp, vLLM), PoliSight peut lui demander de rédiger des enseignements,
des implications, des recommandations et des questions pour les experts. Le
modèle ne reçoit que des agrégats validés. Chaque chiffre de sa réponse est
vérifié par rapport aux éléments de preuve, chaque affirmation par rapport à
un constat, et toute formulation causale ou étiquetante est refusée. Le texte
reste un brouillon tant qu'un relecteur ne l'a pas accepté. Un serveur situé
hors du réseau est refusé. Voir `docs/LLM.md`.

Deux autres tâches lui donnent des textes, jamais les lignes d'un fichier : les réponses
tirées des documents, et le codage de réponses ouvertes (plus bas).

### Des effets, sous un plan verrouillé

Lorsque la politique et les données permettent un plan d'évaluation, PoliSight
estime des effets :

- **Expérience randomisée** : effet de l'affectation et du traitement reçu, avec
  strates, grappes, et un test de randomisation quand peu de grappes ont été tirées.
- **Appariement et pondération** : régression, pondération, estimation doublement
  robuste et appariement exact côte à côte, avec une analyse de sensibilité à ce
  qu'aucun fichier n'enregistre.
- **Différence de différences** : les unités entrées à une même date face à celles qui
  ne sont pas entrées, période par période, avec un test des tendances avant l'entrée
  et un bootstrap quand peu de grappes sont observées.
- **Entrées échelonnées** : des unités entrées à plusieurs dates, par un estimateur qui
  reste valable quand les effets diffèrent entre cohortes, contrôlé par un second.
- **Régression sur discontinuité** : les unités juste au-dessus et juste au-dessous du
  seuil d'une règle, avec des tests de tri autour du seuil et de la largeur de fenêtre.
- **Contrôle synthétique** : les lieux où s'applique une politique face à une moyenne
  pondérée d'autres lieux qui les suivaient auparavant, la même procédure étant répétée
  sur chaque autre lieu pour juger de ce que donnerait le hasard.
- **Série chronologique interrompue** : une série avant et après une date, avec ou sans
  série de comparaison ; chaque événement déclaré dans la fenêtre accompagne le résultat.

Le plan d'analyse est verrouillé avec une empreinte et une heure avant l'analyse des
résultats. Chaque effet dit ce qui est estimé, pour qui, son intervalle et ses
hypothèses. Un résultat qui échoue à un diagnostic décisif est montré comme **non
crédible** et personne ne peut l'accepter.

![Un effet sur le pack des écoles : estimation par période depuis l'entrée, intervalle et diagnostics](docs/images/effect.png)

### Ce que ferait une autre règle, et le rapport coût-résultat

- **Simulation d'un changement de règle** : les règles d'éligibilité sont déclarées
  comme des données. PoliSight dit combien d'unités entreraient et sortiraient, qui elles
  sont par groupe, et ce que cela coûterait, personne ne changeant ce qu'il fait.
- **Coût-efficacité et coûts-avantages** : les coûts déclarés, en prix constants et
  actualisés, sont rapportés à un effet qu'un relecteur a accepté. Quand l'effet n'est pas
  détecté, aucun coût par unité n'est donné. Quand l'effet est une hypothèse saisie, le
  résultat est un scénario et le dit.

Aucun taux d'actualisation, prix ou valeur n'est fourni d'office : chacun est déclaré avec
sa source et accompagne le résultat.

### Ce que disent les documents, et ce que disent les gens

- **Bibliothèque de documents** : lois, décrets, règlements et évaluations passées (PDF
  avec une couche de texte, Word, HTML, texte) sont conservés sur le serveur et cherchés
  par les mots, et par le sens quand le serveur de modèles fournit des plongements. Une
  réponse cite les documents, avec l'article et la page. Chaque citation est retrouvée
  dans le texte, chaque chiffre aussi. Quand rien n'appuie une réponse, c'est « Non trouvé
  dans les documents ».
- **Réponses ouvertes, entretiens, contributions** : les coordonnées sont retirées, une
  personne approuve une grille de codage, et le modèle local code chaque contribution avec
  cette liste fermée. Une personne code un échantillon tiré au sort sans voir les codes du
  modèle. Un thème sur lequel les deux ne s'accordent pas assez est **non crédible** ; sans
  l'échantillon, il reste candidat.

Les thèmes sont des nombres de contributions, sous la règle de la cellule minimale. Aucune
contribution n'est citée dans un constat, un rapport ou un export.

### Quel plan d'évaluation les données permettent

Le conseil sur les plans d'évaluation juge chaque plan d'après une table de règles :
possible, possible sous conditions ou impossible, avec la raison et les données qui
changeraient la réponse. Pour une étude qui dispose d'un registre de bénéficiaires, il
indique aussi ce qui est prêt pour une évaluation : des segments pour stratifier, un
calendrier de cohortes, un vivier de comparaison, un résultat observé après l'entrée.

![Conseil sur les plans d'évaluation, pack des écoles : verdict et raison pour chaque plan](docs/images/advisor.png)

Le cas de la thèse n'a pas de vivier de comparaison : le conseil y énumère ce qui
manque, et aucun effet n'est estimé.

### Des rapports par question évaluative, et le suivi des recommandations

- **Rapport par question** : pour une étude qui déclare des questions évaluatives, le rapport
  les suit. Il commence par les réponses en bref, tirées des seuls résultats acceptés, puis
  donne la politique et sa théorie du changement, la matrice d'évaluation et, pour chaque
  question, le plan d'évaluation, les résultats et ce qui ne peut pas être conclu. Les
  questions restées sans réponse sont listées avec les données qui en permettraient une.
- **Dans l'application**, un décideur ouvre une étude sur ses questions : ce qui a une
  réponse, ce qui attend un relecteur, ce que les données ne peuvent pas dire.
- **Suivi des recommandations** : responsable, échéance, état, et chaque changement avec son
  auteur. La liste s'exporte. PoliSight n'envoie ni message ni rappel.

### Extensions

Une méthode que PoliSight ne fournit pas peut être ajoutée sous forme de paquet Python, sans
toucher à PoliSight. Le conseil la mentionne, jamais au-delà de « possible sous conditions ».
`docs/PLUGINS.md` (en anglais) explique comment, avec un exemple complet.

### Packs d'étude

Tout ce qui est propre à une politique se trouve dans un pack d'étude
(`packs/`) : sources, en-têtes, règles de nettoyage, tables de
correspondance, appariement, variables. Un pack est déclaratif et ne contient
aucun code. Six sont fournis :

| Pack | Unités | Sources | Texte |
|---|---|---|---|
| `dz_startup_label` (le cas de la thèse) | entreprises | quatre registres Excel | français et arabe |
| `training_jobseekers` (un second cas, fictif) | personnes | fichiers CSV, avec une liste d'attente comme vivier de comparaison | anglais |
| `clean_air_regulation` (fictif, phase 2) | lieux, sans liste de bénéficiaires | statistiques de type publié par district et par année, une série mensuelle, un décret | anglais |
| `study_grant_threshold` (fictif, phase 2) | candidats des deux côtés d'un seuil de revenu | un fichier CSV de candidatures | aucun |
| `school_meals_rollout` (fictif, phase 2) | écoles observées chaque année, districts entrant en trois vagues | fichiers CSV : relevés par école et par année, réponses à une consultation | anglais |
| `reminder_letter_trial` (fictif, phase 2) | contribuables tirés au sort pour recevoir une lettre | un fichier CSV, le registre de l'essai | aucun |

Le second pack existe pour montrer, et pour tester, qu'un nouveau cas ne
demande aucun changement du moteur. Les autres relèvent de la phase 2, qui
fait de PoliSight une boîte à outils générale d'évaluation des politiques
publiques (`docs/SPEC_PHASE2.md`) : une politique sans liste de bénéficiaires,
une règle à seuil, un déploiement par phases, un essai randomisé. Pour chacun, le
conseil sur les plans d'évaluation indique quels plans les données permettent et
quelles questions restent sans réponse. `packs/reminder_letter_trial/README.md` va
des données synthétiques à un effet rapporté, commande par commande.

```bash
polisight advise --pack packs/school_meals_rollout --run /tmp/polisight-meals/run
```

### Conditionnement

- Une image de conteneur et un fichier Compose : l'application et sa base
  PostgreSQL, publiées sur la machine locale seulement.
- Un lot hors ligne pour les serveurs sans accès à internet
  (`tools/build_offline_bundle.py`).
- `polisight demo` pour une seule machine, avec SQLite et des données
  synthétiques.
- Des dépendances verrouillées avec leurs empreintes, et un contrôle des
  licences (`tools/check_licences.py`).

## Le parcours d'une étude

```text
 registres ──► préparation ──► analyse ──► constats ──► contrôle de ──► rapports et exports
 (Excel, CSV)  journal         segments    quatre       divulgation     HTML, Word, PDF
               appariement     atypiques   filtres      (cellule ≥ 5)   français et anglais
               pseudonymes     cohortes       │
                               thèmes         ▼
                                        revue d'expert ──► signature ──► vue du décideur

 Zone A : niveau unité        Zone B : résultats agrégés     Zone C : ce qui peut sortir
 (moteur seul, aucun écran)   (analyste, relecteur)          (décideur, exports)
```

## Le voir en deux minutes

Avec Python 3.11 à 3.13 et Node 20 ou plus récent, sur des données
synthétiques uniquement :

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
exécute une première étude et sert l'application sur
`http://127.0.0.1:8000`. Connectez-vous comme `reviewer` pour décider des
constats et signer la revue, puis comme `decider` pour voir ce que reçoit un
décideur. Tout se trouve sous `~/.polisight-demo` ; supprimez ce répertoire
pour recommencer.

Pour voir des effets estimés sous un plan verrouillé, lancez la démonstration sur le
pack des écoles (dans son propre répertoire), ouvrez l'onglet *Conseil sur les plans
d'évaluation* comme `analyst` et verrouillez le plan :

```bash
polisight demo --home ~/.polisight-meals --pack school_meals_rollout --units 300
```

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

La pile comprend l'application et sa base PostgreSQL, publiées sur cette
machine seulement. `docs/ADMIN_GUIDE.fr.md` couvre TLS, l'installation sur un
serveur sans accès à internet, les sauvegardes, les mises à niveau et le
journal d'audit. `docs/USER_GUIDE.fr.md` suit une étude rôle par rôle.

## La ligne de commande, pas à pas

Tout ce que fait l'application web est aussi une commande.

```bash
pip install -e ".[dev]"
```

```bash
polisight synth --pack dz_startup_label --out /tmp/polisight-demo/data
```

```bash
polisight prepare --pack packs/dz_startup_label --data /tmp/polisight-demo/data --out /tmp/polisight-demo/run --vault /tmp/polisight-demo/vault --audit
```

```bash
polisight analyse --pack packs/dz_startup_label --run /tmp/polisight-demo/run
```

```bash
polisight report --pack packs/dz_startup_label --run /tmp/polisight-demo/run
```

Le répertoire d'exécution contient le journal de chaque transformation,
l'audit de qualité, le dictionnaire des variables, la table d'étude
pseudonymisée et les matrices d'analyse, puis les résultats agrégés
(`results/`) et les constats avec leurs quatre filtres (`findings.json`).
`exports/` contient ce qui peut quitter le magasin d'analyse : les tableaux
qui ont franchi le contrôle de divulgation, les constats, les rapports et un
manifeste. Le coffre contient la table de correspondance chiffrée et sa clé ;
conservez-le à l'écart du répertoire d'exécution.

Des brouillons rédigés par un modèle local, essayés ici avec le serveur
factice fourni avec le projet (première commande dans un terminal, seconde
dans un autre) :

```bash
polisight llm stub --port 11435
```

```bash
polisight llm draft --pack packs/dz_startup_label --run /tmp/polisight-demo/run --base-url http://127.0.0.1:11435/v1 --model stub --include-candidates
```

Des effets sous un plan verrouillé : `packs/reminder_letter_trial/README.md` et
`packs/school_meals_rollout/README.md` donnent les commandes, des données synthétiques
jusqu'au rapport. Questions aux documents : `packs/clean_air_regulation/README.md`. Codage
de réponses ouvertes : `packs/school_meals_rollout/README.md`. La lecture des PDF demande
l'extra `library` (`pip install -e ".[library]"`) ; l'image du conteneur l'a déjà.

Pour servir l'application sur une instance à vous plutôt que sur la
démonstration :

```bash
polisight admin create-user --home /tmp/polisight-home --username admin --role administrator
```

```bash
polisight serve --home /tmp/polisight-home --packs packs --data-root /tmp/polisight-demo
```

### Données réelles

Les données réelles restent hors de ce dépôt, toujours. Indiquez leur
répertoire avec `--data`. Les commandes n'affichent que des résultats
agrégés : effectifs, indices, réussite ou échec.

## Garanties et tests qui les vérifient

Chaque promesse est un test exécuté à chaque changement.

| Garantie | Vérification |
|---|---|
| Le mode réplication donne les mêmes résultats que le script inchangé de la thèse | `pytest -m oracle` |
| Deux exécutions donnent des artefacts identiques, rapports compris | `pytest -m determinism` |
| Aucune cellule de moins de cinq dans un export ou une entrée de modèle | `pytest -m disclosure` |
| Le texte généré est contrôlé, et aucune requête ne quitte le réseau | `pytest -m guardrails` |
| Toute la chaîne fonctionne avec les connexions sortantes bloquées | `pytest -m no_egress` |
| Rôles, zones, revue et journal d'audit | `pytest tests/test_web.py` |
| L'interface fonctionne de bout en bout, en anglais et en français | `pytest -m e2e` |
| Un second cas ne demande aucun changement du moteur | `pytest -m generality` |
| Les estimateurs d'impact concordent avec des bibliothèques publiées, dans un travail de CI à part | `pytest tests/test_oracle_impact.py` |
| Les estimateurs d'impact retrouvent des effets plantés, et leurs intervalles tiennent leur promesse | `pytest -m recovery`, `pytest -m coverage` |
| Une hypothèse violée de façon visible rend le résultat non crédible | `pytest -m diagnostics` |
| Pas d'effet sans plan verrouillé, liste de contrôle et relecteur | `pytest -m impact` |
| Simulations et coûts concordent avec des chiffres calculés à part, et n'utilisent que des effets acceptés | `pytest -m "simulation or economics"` |
| Le rapport suit les questions, et ne cite en bref que des résultats acceptés | `pytest tests/test_questions.py` |
| L'historique d'une recommandation ne peut pas être réécrit | `pytest tests/test_followup.py` |
| Une extension est trouvée, conseillée et exécutée sans changer le moteur | `pytest tests/test_plugins.py` |
| Pas de codage sans grille approuvée, accord mesuré, aucune citation dans un export | `pytest -m qualitative` |
| Les réponses citent des mots présents dans les documents, ou disent que rien n'a été trouvé | `pytest tests/test_library.py` |
| Une étude créée dans le navigateur, l'envoi de fichiers, l'éditeur de plan, le codage d'un échantillon ; aucun nom dans le journal d'audit | `pytest tests/test_builder.py tests/test_workbench.py` |
| Démonstration, version du schéma, fichier Compose, fichiers open source | `pytest -m packaging` |
| Aucun fichier de données hors des répertoires réservés aux données synthétiques et aux agrégats publics | `python tools/check_data_files.py` |

## Documentation

| | Français | English |
|---|---|---|
| Guide de l'utilisateur, rôle par rôle | [USER_GUIDE.fr.md](docs/USER_GUIDE.fr.md) | [USER_GUIDE.md](docs/USER_GUIDE.md) |
| Guide de l'administrateur | [ADMIN_GUIDE.fr.md](docs/ADMIN_GUIDE.fr.md) | [ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) |
| La méthode | | [METHOD.md](docs/METHOD.md) |
| Spécification | | [SPEC.md](docs/SPEC.md), [SPEC_PHASE2.md](docs/SPEC_PHASE2.md) |
| Modèle de langue local | | [LLM.md](docs/LLM.md) |
| Ajouter une méthode par une extension | | [PLUGINS.md](docs/PLUGINS.md) |
| Dépendances et licences | | [DEPENDENCIES.md](docs/DEPENDENCIES.md) |
| État d'avancement | | [PROGRESS.md](docs/PROGRESS.md) |
| Changements | | [CHANGELOG.md](CHANGELOG.md) |

## État du projet

Les jalons des deux spécifications (`docs/SPEC.md`, section 11, et
`docs/SPEC_PHASE2.md`, section 16) sont construits. Aucune version n'est encore publiée. La
réplication sur les données de la thèse reste à rapporter par l'auteur, de même qu'un
passage du banc d'évaluation sur un vrai modèle. `docs/PROGRESS.md` indique où en est le
travail.

## Contribuer

Voir `CONTRIBUTING.md` et `CODE_OF_CONDUCT.md`. Ne joignez jamais de données
réelles à un signalement. Les failles de sécurité se signalent en privé
(`SECURITY.md`). Pour citer le logiciel : `CITATION.cff`.

Les captures d'écran sont régénérées avec `web/e2e/screenshots.cjs` à partir
de deux instances de démonstration ; l'en-tête du script donne les commandes.

## Licence

Code : MIT (`LICENSE`). Documentation : CC BY 4.0. Le contenu de
`reference/replication_package/` conserve son propre fichier de licence.
