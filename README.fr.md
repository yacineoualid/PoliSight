# PoliSight

[English](README.md)

**Évaluer une politique publique avec les données que vous détenez déjà, sans qu'aucune ne
sorte des murs.**

PoliSight est une boîte à outils pour évaluer les politiques publiques. Vous décrivez la
politique, les données disponibles et les questions auxquelles répondre. Il dit à quelles
questions ces données peuvent répondre et par quelle méthode, estime des effets quand c'est
possible, et décrit qui la politique atteint quand il existe un registre de bénéficiaires. Un
relecteur se prononce sur chaque résultat avant qu'un décideur ne le voie. Tout s'exécute sur
les machines de l'organisation.

![Une étude lue par un décideur : chaque question d'évaluation, son état et les résultats qu'un relecteur a acceptés](docs/images/questions.png)

*Toutes les captures d'écran montrent des données synthétiques produites par les générateurs
fournis avec le projet. Elles sont prises dans l'interface en anglais, sauf une vue du
décideur.*

## Ce que vous pouvez lui demander

| Votre question | Ce que fait PoliSight |
|---|---|
| Qui la politique atteint-elle ? | Groupes de bénéficiaires semblables, cas atypiques, évolution d'une cohorte d'entrée à l'autre, thèmes des textes libres |
| Peut-on mesurer son effet avec nos données ? | Un verdict pour chaque plan d'évaluation, avec la raison et les données qui manquent |
| Est-elle efficace, et pour qui ? | Sept plans d'évaluation, de l'expérience randomisée à la série chronologique interrompue, sous un plan d'analyse verrouillé à l'avance |
| Que changerait une autre règle ? | Qui entrerait, qui sortirait, et ce que cela coûterait |
| Vaut-elle son coût ? | Coût-efficacité et coûts-avantages, à partir des coûts que vous déclarez |
| Que disent les lois et les rapports passés ? | Des réponses qui citent les documents, avec l'article et la page |
| Qu'en disent les gens ? | Les thèmes des réponses ouvertes, avec une mesure de la confiance à accorder au codage |
| Que faire ensuite ? | Un rapport par question, et des recommandations suivies avec un responsable et une date |

## Sommaire

- [Pourquoi PoliSight](#pourquoi-polisight)
- [Ce qu'il ne fait pas](#ce-quil-ne-fait-pas)
- [Le parcours d'une étude](#le-parcours-dune-étude)
- [Fonctionnalités](#fonctionnalités)
- [Installer sur votre ordinateur](#installer-sur-votre-ordinateur)
- [Le voir en deux minutes](#le-voir-en-deux-minutes)
- [Installer sur un serveur](#installer-sur-un-serveur)
- [La ligne de commande, pas à pas](#la-ligne-de-commande-pas-à-pas)
- [Garanties et tests qui les vérifient](#garanties-et-tests-qui-les-vérifient)
- [Documentation](#documentation)
- [État du projet](#état-du-projet)
- [Contribuer](#contribuer) et [Licence](#licence)

## Pourquoi PoliSight

Les administrations détiennent beaucoup de données sur leurs politiques et s'en servent
rarement pour les évaluer. Les fichiers contiennent des données personnelles et ne peuvent pas
sortir. Les méthodes demandent des spécialistes. Et une politique récente ne peut souvent pas
encore être évaluée : aucun résultat n'est observé, personne ne peut servir de comparaison,
les règles changent encore.

PoliSight est né d'une thèse de doctorat sur ce dernier cas : l'apprentissage non supervisé
pour l'évaluation des politiques publiques, appliqué au label start-up algérien
(`docs/METHOD.md`). Il est ensuite devenu une boîte à outils générale. Ses principes :

- **Dire ce qu'on ne peut pas savoir.** Quand les données ne permettent pas de répondre,
  l'étude le dit, avec ce qu'il faudrait. Une politique trop récente pour être évaluée peut
  déjà être décrite.
- **Choisir la méthode avant de voir le résultat.** Les effets sont estimés sous un plan
  verrouillé, avec son empreinte et son heure.
- **Rendre chaque résultat vérifiable.** Un résultat est un *constat*, avec ses éléments de
  preuve et ses limites. Rien n'atteint un décideur sans la décision d'un relecteur nommé.
- **Garder les données chez soi.** Sans service hébergé, sans télémétrie, et sans aucun
  chiffre qui repose sur moins de cinq unités.
- **Être réutilisable.** Tout ce qui est propre à une politique se trouve dans un pack
  d'étude. Une nouvelle politique demande un nouveau pack et aucun changement du moteur.

## Ce qu'il ne fait pas

- Il ne présente jamais une description comme un effet. Un effet n'est rapporté que si un plan
  d'évaluation déclaré l'a produit, avec ses hypothèses, ses diagnostics et son intervalle.
- Il ne cache pas un résultat qui échoue à ses contrôles. Ce résultat est montré comme **non
  crédible**, et personne ne peut l'accepter.
- Il ne note, ne classe ni n'étiquette aucune unité. Aucune unité n'est qualifiée de fraude ou
  d'échec. Un cas atypique est un cas à examiner.
- Ses segments ne sont pas des catégories administratives et n'ont pas vocation à devenir des
  règles d'éligibilité.
- Il n'a pas besoin d'un modèle de langue. S'il en utilise un, celui-ci fonctionne sur le
  réseau de l'organisation, ne fait que rédiger des brouillons ou proposer, et ne décide
  jamais quelle méthode est valable.

## Le parcours d'une étude

```text
 1 déclarer ──► 2 préparer ───► 3 conseiller ► 4 planifier ─► 5 analyser ──► 6 relire ───► 7 rapporter
 politique,     nettoyer,       quels plans    méthodes et    effets,        accepter,     par question,
 données,       rapprocher,     d'évaluation   résultats,     simulations,   amender ou    pour le
 questions      pseudonymiser   sont possibles puis verrou    coûts, textes  rejeter       décideur

 Zone A : niveau unité           Zone B : résultats agrégés       Zone C : ce qui peut sortir
 (moteur seul, aucune ligne      (analyste, relecteur)            (décideur, exports)
 affichée)
```

Quand il existe un registre de bénéficiaires, décrire qui la politique atteint ne demande aucun
plan : c'est fait à chaque exécution. Tout ce qui quitte la zone A respecte la taille minimale de
cellule de cinq.

## Fonctionnalités

### Créer une étude dans le navigateur

Un analyste décrit la politique, envoie les fichiers, dit ce qu'est chaque colonne, écrit les
questions et vérifie sur les données. Aucun fichier à écrire : le résultat est un pack d'étude
ordinaire.

- Les colonnes qui nomment ou numérotent quelqu'un sont repérées d'abord. Avant cela, aucune
  valeur n'est montrée ; ensuite, seulement celles que partagent cinq lignes ou plus.
- Le moment où chaque colonne a été relevée (avant la politique, par elle, après elle) est
  demandé, jamais supposé.
- Quand des fichiers sont rapprochés par le nom, une personne se prononce sur les noms restés
  sans correspondance.

![Colonnes d'un fichier : ce qui identifie quelqu'un, types, rôles et moment du relevé](docs/images/builder.png)

### Savoir ce que les données permettent

Le conseil sur les plans d'évaluation juge chaque plan d'après une table de règles : possible,
possible sous conditions ou impossible, avec la raison et les données qui changeraient la
réponse. Quand les données le permettent, il donne le plus petit effet détectable. Il énumère les
questions qui ne peuvent pas recevoir de réponse.

![Conseil sur les plans d'évaluation, pack des écoles : verdict et raison pour chaque plan](docs/images/advisor.png)

### Estimer des effets, sous un plan verrouillé

| Plan d'évaluation | Ce qui est comparé |
|---|---|
| Expérience randomisée | les unités tirées au sort et les autres ; strates, grappes et tirage mal respecté compris |
| Appariement et pondération | les participants et des non-participants semblables, par plusieurs estimateurs côte à côte, avec une analyse de sensibilité à ce qu'aucun fichier n'enregistre |
| Différence de différences | les unités entrées à une même date et celles qui ne sont pas entrées, avant et après |
| Entrées échelonnées | des unités entrées à plusieurs dates, par un estimateur qui reste valable quand les effets diffèrent entre cohortes |
| Régression sur discontinuité | les unités juste au-dessus et juste au-dessous du seuil d'une règle |
| Contrôle synthétique | les lieux où s'applique la politique et une moyenne pondérée d'autres lieux qui les suivaient auparavant |
| Série chronologique interrompue | une série après une date et ce qu'annonçait sa tendance antérieure |

Le plan d'analyse est écrit à l'écran, vérifié, puis verrouillé avant l'analyse des résultats. Pour
en changer, on le modifie dans une autre exécution, avec une raison, et les deux plans sont
conservés.

![Plan d'analyse : la question, la méthode avec le verdict du conseil, le résultat et les groupes](docs/images/plan.png)

Chaque effet dit ce qui est estimé, pour qui, son intervalle, ses hypothèses et ses diagnostics.
Quand aucun effet n'est détecté, il le dit et, quand c'est possible, donne la taille qui l'aurait
probablement été.

![Un effet sur le pack des écoles : estimation par période depuis l'entrée, intervalle et diagnostics](docs/images/effect.png)

### Tester une autre règle, et rapporter les coûts aux résultats

- **Simulation d'un changement de règle** : les règles d'éligibilité sont déclarées comme des
  données. PoliSight dit combien d'unités entreraient et sortiraient, qui elles sont par
  groupe, et ce que cela coûterait, personne ne changeant ce qu'il fait.
- **Coût-efficacité et coûts-avantages** : les coûts déclarés, en prix constants et actualisés,
  sont rapportés à un effet qu'un relecteur a accepté. Quand l'effet est une hypothèse saisie, le
  résultat est un scénario et le dit.

Aucun taux d'actualisation, prix ou valeur n'est fourni d'office : chacun est déclaré avec sa
source et accompagne le résultat.

### S'appuyer sur les documents, et sur ce que les gens écrivent

- **Documents** : lois, décrets, règlements et évaluations passées (PDF avec une couche de texte,
  Word, HTML, texte). Une réponse les cite, avec l'article et la page. Chaque citation et chaque
  chiffre sont retrouvés dans le texte. Quand rien n'appuie une réponse, c'est « Non trouvé dans
  les documents ».
- **Réponses ouvertes, entretiens, contributions** : les coordonnées sont retirées, une personne
  approuve une grille de codage, et un modèle local code chaque contribution avec cette liste
  fermée. Une personne code un échantillon tiré au sort sans voir ce que le modèle a donné. Un
  thème sur lequel les deux ne s'accordent pas assez est non crédible.

Les thèmes sont des nombres de contributions, non des parts d'une population. Aucune contribution
n'est citée dans un constat, un rapport ou un export. Les réponses et le codage demandent un modèle
local ; le reste de PoliSight n'en demande pas.

### Décrire qui la politique atteint

Pour une politique qui dispose d'un registre de bénéficiaires, avec la méthode de la thèse :

- **Segments** : k-moyennes, classification hiérarchique de Ward et mélanges gaussiens, comparés
  sur des indices de qualité et sur leur stabilité au rééchantillonnage.
- **Cas atypiques** : signalés seulement lorsque deux détecteurs sur trois s'accordent.
- **Cohortes** : comment la composition des entrants change dans le temps.
- **Texte** : thèmes des descriptions libres (dans le cas de la thèse, en français et en arabe).

![Vue d'ensemble d'une exécution : unités, segments, constats et limites de l'analyse](docs/images/overview.png)

![Onglet Structure : parts des segments, silhouette et stabilité](docs/images/structure.png)

![Onglet Dynamiques : composition des cohortes d'entrée dans le temps](docs/images/dynamics.png)

### Relire avant que quiconque s'y fie

Chaque résultat reste candidat tant qu'un relecteur ne l'a pas accepté, accepté avec amendement ou
rejeté, puis n'a pas signé la revue. Pour un effet, le relecteur répond d'abord à une liste de
contrôle : l'attribution décrite est-elle ce qui s'est vraiment passé, chaque hypothèse est-elle
plausible.

![Constats et revue : un relecteur décide de chaque constat](docs/images/review.png)

### Rapporter par question, et suivre

- **Rapport par question d'évaluation** : les réponses en bref, tirées des seuls résultats
  acceptés ; la politique et sa théorie du changement ; la matrice d'évaluation ; pour chaque
  question, la méthode, les résultats et ce qui ne peut pas être conclu. En français et en
  anglais, en HTML, Word et PDF.
- **Un texte pour chaque question** : la réponse en bref, ce qui a été observé, quelle confiance y
  accorder, ce qui ne peut pas être conclu, ce qu'il faut regarder ensuite. PoliSight l'écrit à partir
  des résultats acceptés, en français et en anglais, sans qu'aucun modèle soit nécessaire.
- **Des points à examiner** pour chaque type de politique : le recours, les comportements autour d'un
  seuil, l'entretien. L'évaluateur les coche, les commente, et choisit ce que montre le rapport.
- **Vue du décideur** : ce qui a une réponse, ce qui attend un relecteur, ce que les données ne
  peuvent pas dire. Les résultats et textes acceptés, et rien d'autre.
- **Recommandations** : responsable, échéance, état, et chaque changement avec son auteur.
  PoliSight n'envoie ni message ni rappel.

![Vue du décideur, en français, après signature de la revue](docs/images/decision-maker-fr.png)

### Utiliser un modèle de langue local, si vous le souhaitez

Si l'organisation exploite un modèle sur son propre réseau (Ollama, serveur llama.cpp, vLLM), il
peut formuler les textes des questions, rédiger des enseignements et des recommandations, répondre à
partir des documents, coder des réponses ouvertes, et proposer des valeurs à la création d'une étude.
Un serveur situé hors du réseau est refusé. Un modèle léger sur un ordinateur ordinaire suffit :
PoliSight a été essayé avec Gemma 4 E2B et E4B, sans carte graphique.

- Il reçoit des résultats agrégés acceptés, des passages de documents, des contributions sans
  coordonnées et des résumés de colonnes. Jamais une ligne d'un fichier.
- Chaque chiffre qu'il écrit est vérifié par rapport aux éléments de preuve, et chaque citation par
  rapport au texte. Une formulation qui affirme un effet non établi ou étiquette des personnes est
  refusée.
- PoliSight écrit la méthode et l'intervalle après chacune de ses phrases. Le modèle n'écrit jamais
  quelle confiance accorder à un résultat, ni ce qui ne peut pas être conclu.
- Ce qu'il rédige reste un brouillon tant qu'un relecteur ne l'a pas accepté, et ce qu'il propose
  attend un clic.
- Sur votre ordinateur, un assistant installe Gemma 4 après votre accord, l'y teste sur des textes inventés, et
  dit pour quels usages il est assez bon. PoliSight ne propose que ceux-là. Le reste de PoliSight ne télécharge
  jamais rien.

Voir `docs/LLM.md` (en anglais).

### Maîtriser qui voit quoi

| Rôle | Accès |
|---|---|
| administrateur | comptes, journal d'audit, serveur de modèle, fichiers envoyés (noms et tailles) ; aucun contenu d'étude |
| analyste | études, plans, exécutions, résultats agrégés, journal de préparation, documents, contributions, rapports |
| relecteur | nomme, accepte, amende ou rejette chaque constat, signe la revue, accepte ou rejette les textes proposés |
| décideur | constats validés, textes acceptés et rapports des exécutions signées |

- Les identifiants sont remplacés par des pseudonymes. La correspondance est chiffrée et
  conservée dans un coffre, à l'écart de l'analyse.
- Les tableaux, graphiques, exports et entrées de modèle franchissent un contrôle : taille minimale
  de cellule de cinq et masquage complémentaire.
- Chaque transformation figure dans un journal, et chaque accès dans un journal d'audit en ajout
  seul. La même exécution donne les mêmes rapports, à l'octet près.

### L'adapter à votre cas

**Les packs d'étude** (`packs/`) contiennent tout ce qui est propre à une politique : sources,
en-têtes, règles de nettoyage, rapprochements, variables, questions. Un pack est déclaratif et ne
contient aucun code. Six sont fournis, tous fictifs sauf le premier :

| Pack | Cas | Ce qu'il montre |
|---|---|---|
| `dz_startup_label` | label start-up, le cas de la thèse (ici sur données synthétiques) | description des bénéficiaires à partir de quatre registres Excel, textes en français et en arabe |
| `training_jobseekers` | formation de demandeurs d'emploi | appariement et différence de différences, avec une liste d'attente comme comparaison |
| `reminder_letter_trial` | lettre de rappel tirée au sort | expérience randomisée |
| `study_grant_threshold` | bourse sous un seuil de revenu | régression sur discontinuité, simulation d'un autre seuil, coût-efficacité |
| `school_meals_rollout` | repas scolaires déployés par district en trois vagues | entrées échelonnées, coûts-avantages, codage de réponses ouvertes |
| `clean_air_regulation` | réglementation de lieux, sans liste de bénéficiaires | différence de différences, contrôle synthétique, série chronologique, questions à un décret |

Le README d'un pack (en anglais) donne ses commandes, des données synthétiques au rapport.

**Les extensions** : une méthode que PoliSight ne fournit pas peut être ajoutée sous forme de paquet
Python. `docs/PLUGINS.md` (en anglais) explique comment, avec un exemple complet.

## Installer sur votre ordinateur

Pour un évaluateur, sans serveur : un programme d'installation pour Windows, sans droits d'administrateur, ou un
paquet pour Mac et Linux. Vous analysez et vous relisez, et chaque rapport dit que la même personne a fait les
deux. Les fichiers restent sur l'ordinateur. Un modèle de langue local peut être ajouté depuis une page, avec ou
sans accès à internet. [PERSONAL_GUIDE.fr.md](docs/PERSONAL_GUIDE.fr.md) donne les étapes.
Aucune version n'est encore publiée : en attendant, la tâche `windows` de ce dépôt conserve le dernier programme
d'installation.

## Le voir en deux minutes

Avec Python 3.11 à 3.13 et Node 20 ou plus récent, sur des données synthétiques uniquement :

```bash
pip install -e ".[web]"
```

```bash
cd web && npm ci && npm run build && cd ..
```

Puis une évaluation d'effets, sur le pack des écoles :

```bash
polisight demo --home ~/.polisight-meals --pack school_meals_rollout --units 300
```

La commande écrit des données synthétiques, crée quatre comptes (`admin`, `analyst`, `reviewer`,
`decider`), affiche leur mot de passe une seule fois, lance une première exécution et sert
l'application sur `http://127.0.0.1:8000`.

1. Comme `analyst`, ouvrez l'exécution, puis l'onglet *Plan d'analyse*, et verrouillez le plan.
2. Comme `reviewer`, ouvrez *Constats et revue*, décidez des résultats et signez la revue.
3. Comme `decider`, lisez l'étude question par question.

Pour la description d'une population, comme dans la thèse, arrêtez cette commande et lancez :

```bash
polisight demo
```

Comme `analyst`, *Nouvelle étude* permet aussi de créer une étude à partir d'un fichier à vous. Tout
se trouve sous `~/.polisight-meals` et `~/.polisight-demo` ; supprimez ces répertoires pour
recommencer.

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

Toutes les analyses peuvent se lancer en ligne de commande. La création guidée d'une étude, les
décisions sur les noms non rapprochés et le suivi des recommandations n'existent que dans
l'application web.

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
| Chaque question a son texte, aucun brouillon n'est montré avant d'être accepté, et un texte tombe avec ses résultats | `pytest -m readings` |
| Sur un ordinateur personnel, une seule personne analyse et relit, et chaque rapport le dit | `pytest -m personal` |
| Seul l'assistant télécharge, après un accord, depuis une liste fermée, et un modèle n'est proposé que pour les usages que son test permet | `pytest -m setup` |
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
| PoliSight sur votre ordinateur | [PERSONAL_GUIDE.fr.md](docs/PERSONAL_GUIDE.fr.md) | [PERSONAL_GUIDE.md](docs/PERSONAL_GUIDE.md) |
| Guide de l'administrateur | [ADMIN_GUIDE.fr.md](docs/ADMIN_GUIDE.fr.md) | [ADMIN_GUIDE.md](docs/ADMIN_GUIDE.md) |
| La méthode | | [METHOD.md](docs/METHOD.md) |
| Spécification | | [SPEC.md](docs/SPEC.md), [SPEC_PHASE2.md](docs/SPEC_PHASE2.md), [SPEC_PHASE3.md](docs/SPEC_PHASE3.md) |
| Textes par question : modèles de texte, échelle, points | | [TEXTS_BY_QUESTION.md](docs/TEXTS_BY_QUESTION.md) |
| Modèle de langue local | | [LLM.md](docs/LLM.md) |
| Ajouter une méthode par une extension | | [PLUGINS.md](docs/PLUGINS.md) |
| Dépendances et licences | | [DEPENDENCIES.md](docs/DEPENDENCIES.md) |
| État d'avancement | | [PROGRESS.md](docs/PROGRESS.md) |
| Changements | | [CHANGELOG.md](CHANGELOG.md) |

## État du projet

Tout ce qui est décrit ici est construit et testé, sur des données synthétiques. Aucune version
n'est encore publiée (le code est en `0.1.0.dev0`). Deux vérifications restent à faire avant une
première publication :

- la réplication sur les données réelles de la thèse, que seul son auteur peut lancer ;
- la couche de langue avec un grand modèle sur un serveur : elle n'a été essayée jusqu'ici qu'avec deux
  modèles légers (`docs/SPEC_PHASE3.md` donne les mesures).

`docs/PROGRESS.md` indique où en est le travail. Les trois spécifications sont `docs/SPEC.md`,
`docs/SPEC_PHASE2.md` et `docs/SPEC_PHASE3.md` (en anglais).

## Contribuer

Voir `CONTRIBUTING.md` et `CODE_OF_CONDUCT.md`. Ne joignez jamais de données
réelles à un signalement. Les failles de sécurité se signalent en privé
(`SECURITY.md`). Pour citer le logiciel : `CITATION.cff`.

Les captures d'écran sont régénérées avec `web/e2e/screenshots.cjs` à partir
de deux instances de démonstration ; l'en-tête du script donne les commandes.

## Licence

Code : MIT (`LICENSE`). Documentation : CC BY 4.0. Le contenu de
`reference/replication_package/` conserve son propre fichier de licence.
