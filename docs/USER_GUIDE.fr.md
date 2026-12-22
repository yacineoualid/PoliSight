# Guide de l'utilisateur

[English](USER_GUIDE.md)

PoliSight transforme les registres administratifs d'un dispositif de soutien
en un portrait documenté de ses bénéficiaires. Ce guide suit une étude, des
fichiers sources jusqu'au rapport, rôle par rôle. La méthode est décrite dans
`docs/METHOD.md` (en anglais).

## Ce que PoliSight vous apprend, et ce qu'il ne vous apprend pas

Il décrit une structure : quels groupes de bénéficiaires se ressemblent,
quels cas sont inhabituels, en quoi les cohortes d'entrée diffèrent, quels
thèmes portent les descriptions de projet.

- Une structure n'est pas un effet. Seul un constat qui nomme un plan d'évaluation énonce
  un effet de la politique, avec son intervalle et ses hypothèses ; aucune autre phrase
  d'un rapport ne doit être lue ainsi.
- Un segment est un groupe statistique, non une catégorie administrative. Il
  ne confère ni droit ni statut à ses membres.
- Un cas atypique est un cas à examiner. Ce n'est ni un soupçon ni un
  jugement porté sur l'unité.
- Chaque chiffre repose sur cinq unités au moins. Une cellule plus petite est
  affichée comme masquée, et une seconde l'est avec elle lorsque la première
  pourrait être retrouvée par soustraction.

## Se connecter

Votre administrateur vous remet un nom, un mot de passe et un rôle.
L'interface est disponible en français et en anglais (bascule en haut à
droite), en thème clair ou sombre. Une session dure huit heures.

## Analyste

1. **Créer une étude.** Études, Nouvelle étude. Choisissez le pack d'étude qui
   décrit vos sources et le répertoire, sur le serveur, qui contient les
   fichiers. Les fichiers ne sont jamais téléversés depuis le navigateur :
   demandez à votre administrateur où les déposer.
2. **Lancer une exécution.** L'exécution prépare les données (nettoyage,
   appariement, pseudonymisation), les analyse et écrit les rapports. Elle
   prend de quelques secondes à quelques minutes. Une exécution n'est jamais
   modifiée ensuite ; un nouveau jeu de fichiers ou une nouvelle version du
   pack donne une nouvelle exécution.
3. **Lire l'exécution.**
   - *Vue d'ensemble* : unités, nombre de segments retenu, stabilité,
     constats.
   - *Structure* : effectifs, profil de chaque segment sur les variables
     d'origine, tableau ayant servi à choisir le nombre de segments.
   - *Cas atypiques* : effectifs par segment et variables qui les
     distinguent. Les unités ne sont jamais listées.
   - *Dynamiques* : composition par cohorte d'entrée, et signal de survie
     pour les cohortes dont la fenêtre d'observation est complète.
   - *Texte* : thèmes des descriptions de projet, avec leur part par cohorte.
   - *Qualité des données* : journal de chaque transformation et de ce qui a
     été perdu à chaque étape.
   - *Constats et revue* : chaque constat avec ses filtres statistique, de
     robustesse et d'interprétabilité, et ses limites.
4. **Comparer deux exécutions** d'une étude (Comparer des exécutions) :
   structure retenue, cohortes, et degré d'accord des deux segmentations sur
   les unités qu'elles ont en commun.
5. **Demander des textes**, si votre organisation exploite un modèle local.
   Attendez d'abord la signature de l'expert : le modèle ne reçoit alors que
   des constats validés.

Le travail au niveau des unités (par exemple la file de revue des
appariements) se fait sur le serveur, en ligne de commande, jamais dans le
navigateur.

## Expert relecteur

Le quatrième filtre de la méthode est le vôtre : aucun constat n'est validé
sans vous.

1. Ouvrez l'exécution, onglet *Constats et revue*. Pour chaque constat, lisez
   l'énoncé, les trois filtres, les limites et les questions qui vous sont
   posées.
2. Décidez : **accepter**, **accepter avec amendement** (donner un nom au
   segment, ou ajouter un commentaire qui nuance le constat), **rejeter**, ou
   signaler un **artefact** des données. Un constat dont les filtres
   statistiques ont échoué ne peut pas être validé ; vous ne pouvez que
   confirmer son rejet.
3. **Signez la revue** lorsqu'aucun constat ne reste candidat. Une décision
   ultérieure retire la signature, et vous signez de nouveau.
4. Si des textes ont été rédigés par le modèle local, lisez chaque brouillon
   en regard de ses éléments de preuve, puis acceptez-le ou rejetez-le. Des
   contrôles automatiques ont déjà comparé chaque chiffre aux constats et
   refusé les formulations causales, mais un brouillon reste un brouillon
   tant que vous ne l'avez pas accepté.

Un effet (un constat qui nomme un plan d'évaluation) s'examine avec plus de soin. Lisez son
intervalle, ses diagnostics et ses hypothèses, puis répondez aux sept questions de la
liste de contrôle ; les réponses sont conservées et imprimées dans le rapport. Un
amendement restreint la lecture et ne change jamais un chiffre. Un résultat marqué
**non crédible** a échoué à un diagnostic décisif : il est montré, et personne ne peut
l'accepter.

Après la signature, les rapports sont réécrits à partir de vos décisions
(onglet *Rapports*, « Après l'examen expert ») : ils reprennent les noms
que vous avez donnés, laissent de côté ce que vous avez rejeté et portent les
textes que vous avez acceptés, signalés comme tels.

## Décideur

Vous voyez les exécutions dont un expert a signé la revue et, dans
celles-ci, les constats validés, les textes acceptés et les rapports après
revue. Rien de ce que vous voyez n'est provisoire, et rien n'est au niveau
des unités.

Un effet est toujours montré avec son plan d'évaluation, son intervalle et ses hypothèses.
« Aucun effet n'a été détecté » ne veut pas dire qu'il n'y en a pas : la phrase donne la
taille que l'étude aurait probablement vue.

Lisez chaque constat avec ses limites. Elles disent ce que les données ne
peuvent pas montrer : une fenêtre d'observation encore ouverte, une variable
renseignée pour une partie seulement des bénéficiaires, un groupe trop petit
pour être décrit.

## Préparer une évaluation d'impact (analyste, expert relecteur)

L'onglet *Conseil sur les plans d'évaluation* énumère tous les plans
d'évaluation que PoliSight connaît et indique, pour cette étude, si chacun
est possible, possible sous conditions ou impossible, avec la raison et les
données qui changeraient la réponse. Les verdicts viennent d'une table de
règles, non d'un modèle ; leurs seuils sont des conventions. Aucun effet n'y
est estimé. En dessous, *Analyses prévues* énumère les analyses que propose le pack
d'étude. **Verrouiller le plan et l'exécuter** enregistre le plan avec son empreinte et son
heure avant l'analyse des résultats, puis estime les effets ; un plan verrouillé ne peut
plus être modifié, et une exécution porte un seul plan.

Lorsqu'un plan compare des périodes ou des unités autour d'un seuil, l'effet est
accompagné d'un graphique :

- *Estimation par période depuis l'entrée* : avant l'entrée, les estimations devraient
  rester proches de zéro. Un test réussi des tendances antérieures ne prouve pas que les
  tendances seraient restées parallèles ;
- *Résultat autour du seuil* : le saut à la ligne est l'effet, pour les seules
  unités proches du seuil.
- *Lieux traités et leur comparaison pondérée* : avant la ligne verticale, les deux
  courbes devraient rester proches ; l'écart après elle est l'effet. La liste sous le
  graphique nomme les lieux de comparaison et leurs poids.
- *Série et sa projection selon la tendance antérieure* : l'écart après la ligne n'est
  l'effet que si rien d'autre n'a changé à cette date. Lisez les limites : elles
  énumèrent chaque événement déclaré dans la période.

Un intervalle qui va jusqu'à l'infini signifie que trop peu de lieux existent pour
exclure quoi que ce soit, non que l'effet est grand.

Une ligne « Pour comparaison seulement » donne d'autres estimations de la même quantité. Ce
ne sont pas des constats. Quand deux plans répondent à une même question, lisez-les
ensemble : s'ils diffèrent, une hypothèse au moins est en défaut.

Pour une étude qui dispose d'un registre de bénéficiaires, le même onglet se termine par
ce qui est prêt pour une évaluation : six conditions (des segments pour stratifier, un
calendrier de cohortes, un vivier de comparaison, un résultat après l'entrée, le même
résultat avant l'entrée, des participants ayant des unités comparables dans le vivier),
chacune remplie ou non, et un calendrier qui montre pour combien d'unités de chaque
cohorte le résultat est déjà observé. Il ne contient aucune estimation. Portez-le à ceux
qui concevraient l'évaluation.

## Changements de règle et rapport coût-résultat (analyste, expert relecteur)

Lorsque le pack d'étude déclare d'autres règles, un constat dit combien d'unités
entreraient et sortiraient, qui elles sont par groupe, et ce que cela coûterait. La
simulation est statique : personne ne change ce qu'il fait. Quand peu d'unités
changeraient de côté, leur nombre et les coûts qui le révéleraient ne sont pas divulgués.

Une analyse de coût utilise un effet qu'un relecteur a accepté. D'ici là, l'onglet
*Conseil sur les plans d'évaluation* indique qu'elle attend. Une fois l'effet accepté,
l'analyste ouvre cet onglet et choisit **Exécuter ce qui attendait**. Si le relecteur
revient ensuite sur son acceptation, le résultat de coût est montré comme non crédible.

Lisez un résultat de coût dans cet ordre :

- les chiffres saisis, chacun avec sa source : taux, prix, valeurs, seuils ;
- les hypothèses : l'effet est appliqué à toutes les unités atteintes, bien qu'il ait été
  estimé sur une partie d'entre elles ;
- l'intervalle, et la part des tirages où la conclusion est la même ;
- ce qui n'est pas valorisé. Ce n'est pas nul.

« Aucun coût par unité n'est donné » veut dire que l'effet n'a pas été détecté, non que la
politique ne coûte rien. Un résultat qui commence par « Scénario » repose sur un effet
saisi : il n'appuie aucune recommandation.

## Documents et réponses ouvertes (analyste, expert relecteur)

Dans cette version, l'analyste travaille sur les deux en ligne de commande ; les constats
sont examinés dans l'application comme tous les autres.

**Questions aux documents** (`polisight library`). Les documents que déclare le pack d'étude
sont lus à la préparation des données ; on peut en ajouter. Ce sont des textes de politique
publique : un fichier qui contient des données personnelles n'y a pas sa place. Une réponse
donne des énoncés, chacun avec les mots exacts du document et leur emplacement. L'analyste
garde les réponses qui méritent un examen.

Le relecteur compare l'énoncé avec les mots placés dessous. L'application a vérifié que ces
mots figurent dans le document et qu'aucun chiffre n'a été ajouté. Elle ne peut pas vérifier
qu'ils appuient l'énoncé. « Non trouvé dans les documents » veut dire que la recherche et le
modèle n'ont rien trouvé, non que rien n'est écrit : regardez les passages les plus proches,
et reposez la question avec les mots des documents.

**Réponses ouvertes** (`polisight qual`), dans cet ordre :

1. `propose` (facultatif) : le modèle ébauche une grille de codage à partir d'un échantillon.
   Réécrivez-la : un sujet par code, une définition dans vos propres mots.
2. `approve` : une personne approuve la grille en son nom. Une définition qui reprend une
   contribution est refusée, car les définitions sont imprimées.
3. `code` : le modèle donne à chaque contribution des codes de la liste, ou aucun.
4. `sample` : écrit dans un tableau 100 contributions tirées au sort. Une personne qui n'a
   pas vu les codes du modèle le remplit. Il en faut au moins 50.
5. `agreement` : compare les deux codages. Le kappa vaut 1 quand ils s'accordent toujours, et
   0 quand ils ne s'accordent pas plus que par hasard. Sous 0,60, le thème est non crédible.
6. `run --method qualitative.themes` : écrit les constats.

Si l'accord est faible, c'est le plus souvent que la définition n'est pas claire. Corrigez la
grille, approuvez-la, codez à nouveau et tirez un nouvel échantillon : l'ancien a servi à
corriger la grille, il ne dit donc plus ce qu'elle vaut.

Lire un thème : 22 % est une part des contributions, non de la population. Celles et ceux qui
répondent à une consultation ne sont pas un échantillon des personnes concernées. Un thème dont
l'accord n'est pas évalué reste candidat : un relecteur ne peut pas l'accepter, et peut signer
la revue sans lui.

L'analyste peut lire les contributions d'un code (`polisight qual read`). Elles sont écrites
dans un fichier sur le serveur, et cette lecture est notée. Les relecteurs et les décideurs ne
les voient pas, et aucune ne peut être citée.

## L'étude par question, et le suivi des recommandations (tous les rôles d'étude)

L'onglet *Questions* donne, pour chaque question évaluative, son état et les résultats qui y
répondent. Un décideur ne voit que les résultats acceptés, et voit aussi quand d'autres
attendent un relecteur. *Comment la question a été traitée* donne le plan d'évaluation, le
verdict du conseil et, quand aucune réponse n'est possible, les données qui en permettraient
une. L'onglet *Politique* montre ce que les évaluateurs ont déclaré, avec la théorie du
changement : des hypothèses, non des résultats.

**Les recommandations** sont suivies sur une page à part, dans le menu du haut :

- un analyste ou un relecteur choisit **Suivre** sur une recommandation du modèle local qu'un
  relecteur a acceptée, dans *Enseignements et recommandations* ;
- ou un relecteur en écrit une au même endroit. Elle doit reposer sur des résultats acceptés.
  Une phrase qui affirme un effet qu'aucun résultat accepté n'appuie est refusée, de même
  qu'une phrase qui étiquette des personnes.

Chaque rôle d'étude peut consigner un changement : état (proposée, acceptée, en cours,
réalisée, abandonnée), responsable, échéance, note. Abandonner une recommandation demande une
raison. Rien n'est effacé : chaque changement garde son auteur et son heure. Personne n'est
averti : consultez la liste, ou exportez-la.

Quand un résultat n'est plus accepté, les recommandations qui reposaient sur lui le disent.

## Rapports

Lorsque l'étude déclare des questions évaluatives, le rapport les suit, et son premier chapitre donne
les réponses en bref, tirées des seuls résultats acceptés.

Chaque exécution produit un rapport en français et en anglais, sous forme de
page web autonome, de document Word et, lorsque le serveur dispose de la
bibliothèque PDF, de PDF. L'annexe méthodologique indique les paramètres, les
versions des bibliothèques et l'empreinte des entrées, de sorte qu'une
exécution puisse être reproduite. Chaque téléchargement est journalisé.

## Obtenir de l'aide

Les questions d'accès et d'emplacement des données s'adressent à votre
administrateur. Pour signaler un problème du logiciel, voir `CONTRIBUTING.md`
(en anglais) ; ne joignez jamais de données réelles.
