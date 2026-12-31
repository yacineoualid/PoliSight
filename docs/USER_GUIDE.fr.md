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

1. **Créer une étude.** Études, Nouvelle étude. Deux façons :
   - *Décrire une politique et ajouter des fichiers* : étape par étape, sans écrire
     de fichier. Voir « Créer une étude dans le navigateur » plus bas ;
   - *À partir d'un pack d'étude* : choisissez le pack qui décrit vos sources et le
     répertoire, sur le serveur, qui contient les fichiers. Demandez à votre
     administrateur où les déposer.
2. **Lancer une exécution.** L'exécution prépare les données (nettoyage,
   appariement, pseudonymisation), les analyse et écrit les rapports. Elle
   prend de quelques secondes à quelques minutes. Une exécution n'est jamais
   modifiée ensuite ; un nouveau jeu de fichiers ou une nouvelle version du
   pack donne une nouvelle exécution.
3. **Suivre la prochaine étape.** Le menu de gauche contient toutes les pages de l'étude, dans l'ordre du travail :
   *Préparer*, *Résultats*, *Conclure*. Au-dessus, *Prochaine étape* dit quoi faire maintenant, sur chaque page :
   verrouiller le plan, relire les constats, signer la revue, lire les rapports. Si c'est à quelqu'un d'autre de le
   faire, son rôle est nommé. La page des études dit la même chose pour chaque exécution.
4. **Lire l'exécution.**
   - *Vue d'ensemble* : où en est l'étude, ce qu'elle demande et où en est chaque réponse, unités, nombre de
     segments retenu, limites.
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
5. **Comparer deux exécutions** d'une étude (Comparer des exécutions) :
   structure retenue, cohortes, et degré d'accord des deux segmentations sur
   les unités qu'elles ont en commun.
6. **Demander des textes**, si votre organisation exploite un modèle local.
   Attendez d'abord la signature de l'expert : le modèle ne reçoit alors que
   des constats validés. Sur un ordinateur sans carte graphique, cela prend des minutes : la
   page montre combien de requêtes sont faites et le temps restant. *Arrêter* met fin au
   travail après la requête en cours et garde ce qui est écrit.

Aucun écran ne montre la ligne d'une unité. Deux pages réservées aux analystes montrent
toutefois des noms ou des textes, et chaque ouverture est enregistrée : *Noms non rapprochés* et
*Contributions*.

## Créer une étude dans le navigateur (analyste)

Cinq étapes. Chacune est enregistrée quand vous passez à la suivante, et vous pouvez y revenir
plus tard : l'étude figure sous *Études en préparation*.

1. **Politique.** Son nom, ses dates, et comment il a été décidé qui la reçoit. C'est ce dernier
   champ qui rend une méthode d'évaluation possible ou non. Si votre organisation exploite un
   modèle local, vous pouvez coller un décret ou une circulaire : des valeurs sont proposées avec
   les mots qui les appuient, et rien n'est rempli avant que vous ne l'acceptiez.
2. **Fichiers.** Envoyez les données (CSV, Excel, Stata, SPSS, Parquet) et les textes de la politique (PDF, Word, HTML,
   texte), puis dites ce qu'est une ligne de chaque fichier : une unité du registre, un complément
   sur ces unités, une unité ou un lieu à une période, une réponse d'enquête, une contribution
   écrite. Si les en-têtes ne sont pas sur la première ligne, dites combien de lignes les précèdent.
3. **Colonnes.** *Lire les colonnes* donne leurs types et leurs effectifs, sans aucune valeur.
   - Cochez toute colonne qui nomme ou numérote une personne ou une organisation. Certaines sont
     cochées pour vous ; vérifiez-les toutes. Ces colonnes sont remplacées par un code.
   - Dites quand chaque colonne a été relevée : avant la politique, par elle ou après elle. Un
     résultat pris pour une caractéristique fausserait toute la suite : ce n'est donc jamais supposé.
   - *Montrer les valeurs fréquentes* aide ensuite pour les autres : seulement les valeurs que
     partagent cinq lignes ou plus, et des quartiles.
   - Le modèle local peut proposer des rôles. Vous les acceptez un par un.
   - Un complément est rattaché au registre par une clé commune, ou par des noms écrits de
     plusieurs façons.
4. **Questions.** Indicateurs, questions d'évaluation, théorie du changement. Si vous les avez : la
   règle qui dit qui est éligible, nécessaire pour en simuler une autre, et les coûts, nécessaires
   aux analyses de coût. Donnez chaque chiffre avec sa source.
5. **Vérifier et créer.** Les données sont préparées une fois, dans un espace qui est effacé, et
   vous voyez le décompte de ce qui a été fait. Créez ensuite l'étude et lancez une exécution.

Une étude créée ne se modifie pas. Pour changer ce qui a été déclaré, rouvrez-la sous *Déjà
créées*, corrigez et créez à nouveau : vous obtenez une autre étude, et les exécutions de la
première gardent leur sens.

## Préparer une évaluation avant les données (analyste)

Les choix qui permettent, ou non, de mesurer un effet se font avant le début d'une politique. En
créant une étude, choisissez *Je prépare l'évaluation, avant les données*. Cinq étapes, enregistrées
au fur et à mesure :

1. **Politique**, comme ci-dessus, sans dire comment elle serait attribuée.
2. **Données attendues.** Décrivez les fichiers tels que vous les attendez, même à grands traits :
   combien d'unités dans la politique et hors d'elle, combien de périodes, ce que chaque fichier
   enregistrera, qui le détient. *Copier dans une autre version* permet de comparer jusqu'à quatre
   façons de faire : un tirage au sort, des vagues, un seuil, tout le monde à la fois. Ce que vous
   laissez de côté compte comme absent.
3. **Questions**, comme ci-dessus. Un indicateur est rattaché à une information que contiendra un
   fichier attendu.
4. **Méthodes et taille.** Pour chaque question, les méthodes que ces données permettraient, selon la
   même table de règles qu'avec des données. Une méthode impossible dit ce qui changerait cela, et
   s'il est encore temps de l'obtenir. Saisissez ensuite ce sur quoi repose la taille : une part ou
   une dispersion, l'effet qui compterait pour la décision, combien participeront. **Chaque chiffre
   demande sa source, et PoliSight n'en propose aucun.** Il répond par le plus petit effet que cette
   étude pourrait détecter, et la taille nécessaire pour celui qui compte. Donnez un intervalle quand
   vous n'êtes pas sûr : les deux bouts sont montrés.
5. **Protocole.** Choisissez la version retenue. PoliSight énumère les données à demander, avec la
   question qui échoue sans chacune, et ce qui reste ouvert. Le document (Word, HTML, PDF) dit aussi
   ce que l'étude ne pourra pas conclure.

Deux questions de l'étape 4 se sautent facilement et comptent le plus quand des unités sont suivies
dans le temps : à quel point une unité se ressemble une période plus tard, et bien plus tard. Un
résultat qui dérive, comme un revenu, fait qu'une étude longue voit moins que ne le dit la formule
habituelle. Un fichier antérieur sur des unités semblables donne les deux chiffres.

*Sceller le protocole* enregistre son contenu avec son empreinte, son auteur et son heure. Il ne se
modifie plus : une modification est scellée à sa suite, avec sa raison. L'heure est celle de votre
ordinateur : pour prouver une date à autrui, déposez le document dans un registre public d'études.

**Quand les données arrivent**, choisissez *Ajouter les fichiers* à la dernière étape, et donnez à
chaque fichier le nom dans l'étude qu'il porte dans le plan. L'étude suit alors les étapes
habituelles. Son plan d'analyse part des analyses du protocole et doit toujours être verrouillé :
aucun effet n'est estimé sur un protocole seul. La page *Plan d'analyse* et le rapport disent ce qui
a changé depuis le protocole.

Tous les chiffres d'un plan sont des projections. Aucun ne figure parmi les résultats.

## Noms sans correspondance (analyste)

**Noms non rapprochés.** Quand des fichiers sont rattachés par le nom, les noms qui n'ont trouvé
aucune unité sont listés avec les plus proches. Choisissez l'unité que vous reconnaissez, ou dites
qu'il n'y en a pas. Vos décisions s'appliquent à la prochaine exécution de l'étude, où elles
peuvent encore être corrigées.

## Fichiers de Stata, de SPSS et Parquet (analyste)

PoliSight les lit tels quels, et dit ce qu'il a fait, colonne par colonne, quand vous choisissez *Lire les colonnes*.

- **Libellés.** Les mots du fichier pour une colonne sont proposés comme sa description. Les codes sont remplacés par
  leurs libellés. Dans une colonne de nombres où seuls quelques codes en ont un, les nombres restent, et la page
  demande : « sont-ce des valeurs manquantes ? ». Sinon, 98 pour « refus » compterait comme un âge.
- **Les valeurs manquantes** que le fichier déclare deviennent manquantes. La page et le journal disent combien.
- **Parquet.** Une colonne que cette version ne peut pas lire est nommée, et jamais donnée avec des valeurs fausses.
  Cela arrive avec une colonne de oui et de non qui a des cellules vides. Enregistrez le fichier en CSV pour l'utiliser.

Un fichier endommagé est refusé, et rien d'autre ne s'arrête.

## Emporter des tableaux et des graphiques

- **Un graphique** : PNG ou SVG, sous le graphique. L'image contient son titre, sa source et son état : accepté par
  un relecteur, non relu, ou non crédible. Celle d'un effet contient aussi sa méthode et son intervalle. Ils restent
  dans l'image quand vous la collez dans un document.
- **Un tableau** : Excel ou CSV, sous le tableau.
- **Tout** : sur la vue d'ensemble, *Tous les tableaux et résultats dans un fichier Excel*. Sa première feuille dit s'ils
  ont été relus. Le nom de chaque fichier le dit aussi.

Vous emportez ce que vous voyez à l'écran, et rien de plus. Chaque téléchargement est dans le journal d'audit.

## Dire comment la politique agit (analyste, expert relecteur)

La page *Politique et théorie du changement* dessine les étapes par lesquelles la politique est censée agir. Un effet
mesuré au bout ne dit pas par quelle étape il est passé. C'est pour cela que l'on place des éléments sur chaque lien.

- **L'analyste** ouvre *Placer un résultat ici* sur un lien, choisit un résultat qu'un relecteur a accepté (un effet, ce
  que dit un document, un thème des contributions), indique s'il est en faveur du lien, à son encontre ou sans conclure,
  et pourquoi, en une phrase. Un facteur extérieur à la politique reçoit des éléments de la même façon.
- **Le relecteur** l'accepte ou le rejette. L'état du lien ne change qu'à ce moment.

Un lien a l'un de cinq états, et aucune note :

- *Étayé par des éléments validés*
- *Des éléments validés vont à son encontre*
- *Des éléments validés vont dans les deux sens*
- *Examiné, sans conclusion*
- *Personne ne l'a examiné*

Les liens que personne n'a examinés viennent en tête du tableau : ils montrent où chercher ensuite.

PoliSight refuse quatre choses.

- « Aucun effet détecté » ne peut pas aller à l'encontre d'un lien : cela ne veut pas dire qu'il n'y en a pas.
- Un effet est celui de toute la politique. Il ne peut parler en faveur d'un lien, ou à son encontre, que si ce lien va
  directement de ce que fait la politique au résultat mesuré. Ailleurs, on peut le placer sans conclure.
- Le même résultat ne peut pas figurer sur tous les liens d'un chemin : ce que l'on observe au bout ne dit rien du milieu.
- Une phrase qui énonce un effet demande un résultat qui en mesure un.

Si un résultat change ou n'est plus accepté, l'élément qui repose sur lui tombe. Une question du type
*comment elle agit, étape par étape* tire son texte des liens : elle n'est jamais plus sûre que « avec des réserves »,
car aucune méthode n'a estimé un lien.

## Expert relecteur

Le quatrième filtre de la méthode est le vôtre : aucun constat n'est validé
sans vous.

1. Ouvrez l'exécution, page *Constats et revue*. Pour chaque constat, lisez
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
   tant que vous ne l'avez pas accepté. Les textes des questions évaluatives se décident dans
   la page *Questions* : voir « Le texte d'une question » plus bas.

Un effet (un constat qui nomme un plan d'évaluation) s'examine avec plus de soin. Lisez son
intervalle, ses diagnostics et ses hypothèses, puis répondez aux sept questions de la
liste de contrôle ; les réponses sont conservées et imprimées dans le rapport. Un
amendement restreint la lecture et ne change jamais un chiffre. Un résultat marqué
**non crédible** a échoué à un diagnostic décisif : il est montré, et personne ne peut
l'accepter.

Après la signature, les rapports sont réécrits à partir de vos décisions
(page *Rapports*, « Après l'examen expert ») : ils reprennent les noms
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

La page *Conseil sur les plans d'évaluation* énumère tous les plans
d'évaluation que PoliSight connaît et indique, pour cette étude, si chacun
est possible, possible sous conditions ou impossible, avec la raison et les
données qui changeraient la réponse. Les verdicts viennent d'une table de
règles, non d'un modèle ; leurs seuils sont des conventions. Aucun effet n'y
est estimé.

*Plus petit effet détectable* est une approximation. Pour la différence de
différences et les entrées échelonnées, il tient compte d'un résultat qui
change lentement d'une période à l'autre, comme le revenu ou l'emploi, d'après
les périodes qui précèdent le début. Avec une seule période avant, c'est une
borne haute.

La page *Plan d'analyse* part des analyses que propose l'étude, s'il y en a. Ajoutez-en,
changez-les ou retirez-en : la question, la méthode (avec le verdict du conseil à côté), les
résultats, les groupes à examiner séparément, les paramètres. *Vérifier le plan* dit ce qui
manque. **Verrouiller le plan et l'exécuter** enregistre le plan avec son empreinte et son heure
avant l'analyse des résultats, puis estime les effets. Un plan verrouillé ne peut plus être
modifié, et une exécution porte un seul plan. Pour changer d'avis, lancez une autre exécution,
choisissez *Modifie le plan d'une autre exécution* et donnez la raison : les deux plans sont
conservés.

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

Pour une étude qui dispose d'un registre de bénéficiaires, la même page se termine par
ce qui est prêt pour une évaluation : six conditions (des segments pour stratifier, un
calendrier de cohortes, un vivier de comparaison, un résultat après l'entrée, le même
résultat avant l'entrée, des participants ayant des unités comparables dans le vivier),
chacune remplie ou non, et un calendrier qui montre pour combien d'unités de chaque
cohorte le résultat est déjà observé. Il ne contient aucune estimation. Portez-le à ceux
qui concevraient l'évaluation.

## Changements de règle et rapport coût-résultat (analyste, expert relecteur)

Pour écrire une autre règle, ajoutez une analyse avec la méthode « Simulation d'un changement de
règle » dans la page *Plan d'analyse* : chaque condition est une variable, une comparaison et une
valeur.

Lorsque le pack d'étude déclare d'autres règles, un constat dit combien d'unités
entreraient et sortiraient, qui elles sont par groupe, et ce que cela coûterait. La
simulation est statique : personne ne change ce qu'il fait. Quand peu d'unités
changeraient de côté, leur nombre et les coûts qui le révéleraient ne sont pas divulgués.

Une analyse de coût utilise un effet qu'un relecteur a accepté. D'ici là, la page
*Plan d'analyse* indique qu'elle attend. Une fois l'effet accepté,
l'analyste ouvre cette page et choisit **Exécuter ce qui attendait**. Si le relecteur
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

Les deux se font aussi sur le serveur, avec `polisight library` et `polisight qual`.

**Onglet *Documents*.** Les documents que déclare l'étude sont lus à la préparation des
données ; on peut y en ajouter. Ce sont des textes de politique
publique : un fichier qui contient des données personnelles n'y a pas sa place. Une réponse
donne des énoncés, chacun avec les mots exacts du document et leur emplacement. L'analyste
garde les réponses qui méritent un examen : elles deviennent des constats.

Le relecteur compare l'énoncé avec les mots placés dessous. L'application a vérifié que ces
mots figurent dans le document et qu'aucun chiffre n'a été ajouté. Elle ne peut pas vérifier
qu'ils appuient l'énoncé. « Non trouvé dans les documents » veut dire que la recherche et le
modèle n'ont rien trouvé, non que rien n'est écrit : regardez les passages les plus proches,
et reposez la question avec les mots des documents.

**Onglet *Contributions***, pour les réponses ouvertes, dans cet ordre :

1. *Grille de codage*. Le modèle peut en ébaucher une à partir d'un échantillon. Réécrivez-la : un
   sujet par code, une définition dans vos propres mots. Vous l'approuvez en votre nom. Une
   définition qui reprend une contribution est refusée, car les définitions sont imprimées.
2. *Codage par le modèle local*. Il donne à chaque contribution des codes de la liste, ou aucun.
3. *Codage d'un échantillon par une personne*. 100 contributions tirées au sort sont montrées l'une
   après l'autre. Il en faut au moins 50. Tant que l'échantillon n'est pas terminé, l'application ne
   montre rien de ce que le modèle a donné.
4. *Accord entre les deux*. Le kappa vaut 1 quand les deux codages s'accordent toujours, et 0 quand ils ne
   s'accordent pas plus que par hasard. Sous 0,60, le thème est non crédible. Écrivez ensuite les
   thèmes comme constats.

Si l'accord est faible, c'est le plus souvent que la définition n'est pas claire. Corrigez la
grille, approuvez-la, codez à nouveau et tirez un nouvel échantillon : l'ancien a servi à
corriger la grille, il ne dit donc plus ce qu'elle vaut.

Lire un thème : 22 % est une part des contributions, non de la population. Celles et ceux qui
répondent à une consultation ne sont pas un échantillon des personnes concernées. Un thème dont
l'accord n'est pas évalué reste candidat : un relecteur ne peut pas l'accepter, et peut signer
la revue sans lui.

Une fois l'échantillon codé, l'analyste peut lire les contributions d'un code. Cette lecture est
enregistrée. Les relecteurs et les décideurs ne les voient pas, et aucune ne peut être citée.

## L'étude par question, et le suivi des recommandations (tous les rôles d'étude)

La page *Questions* donne, pour chaque question évaluative, son état et les résultats qui y
répondent. Un décideur ne voit que les résultats acceptés, et voit aussi quand d'autres
attendent un relecteur. *Comment la question a été traitée* donne le plan d'évaluation, le
verdict du conseil et, quand aucune réponse n'est possible, les données qui en permettraient
une. La page *Politique* montre ce que les évaluateurs ont déclaré, avec la théorie du
changement : des hypothèses, non des résultats.

### Le texte d'une question

Sous chaque question qui a une réponse acceptée, l'application donne un court texte en cinq sections :

| Section | Rédigée par |
|---|---|
| Réponse en bref | PoliSight, ou le modèle local une fois son texte accepté par un relecteur |
| Ce qui a été observé | de même |
| Quelle confiance accorder à ce résultat | PoliSight, toujours |
| Ce qui ne peut pas être conclu | PoliSight, toujours |
| Ce qu'il faut regarder ensuite | PoliSight, ou le modèle local une fois son texte accepté par un relecteur |

Ces textes existent sans aucun modèle. En petits caractères après chaque phrase, PoliSight écrit la méthode,
l'intervalle et l'identifiant du résultat. Il le fait aussi pour les phrases du modèle : une phrase ne circule
jamais sans eux.

**La confiance** a trois degrés. Ils parlent des preuves, jamais de la politique :

- **Solide** : un effet a été détecté par une méthode que permet le mode d'attribution de la politique, tous
  les contrôles sont satisfaits et l'analyse était prévue ; ou les groupes trouvés dans une population sont
  stables et distincts.
- **Avec des réserves** : la méthode repose sur des hypothèses que les données ne peuvent pas prouver, un
  contrôle a donné un avertissement, ou aucun effet n'a été détecté. Une simulation, un coût, un document ou
  une consultation ne dépasse jamais ce degré.
- **Fragile** : l'analyse n'était pas prévue, plusieurs méthodes ne concordent pas, ou l'effet est une
  hypothèse.

Les raisons figurent sous le degré. `docs/TEXTS_BY_QUESTION.md` donne l'échelle entière.

**Avec un modèle local**, un analyste ou un relecteur choisit *Rédiger les textes avec le modèle local*. Le
modèle reçoit les résultats acceptés d'une question à la fois. Un relecteur décide ensuite de chaque section :

- **Accepter** : le texte remplace celui de PoliSight, dans l'application et dans les rapports.
- **Modifier** : changez les phrases, puis enregistrez. Elles passent les mêmes contrôles que celles du modèle.
- **Rejeter**, ou plus tard *Retirer ce texte* : les phrases de PoliSight reviennent.

Sur votre ordinateur, une note à côté de chaque brouillon dit quand le test du modèle demande une lecture attentive.
Quel que soit le modèle, comparez chaque phrase au résultat placé dessous : les contrôles refusent les chiffres faux
et les effets non établis, pas toutes les phrases qui en disent un peu moins ou un peu plus.

Quand un résultat sur lequel s'appuie un texte change, ce texte n'est plus montré et doit être rédigé à
nouveau. Les textes sont rédigés dans la langue de l'écran ; l'autre langue garde les phrases de PoliSight tant
qu'aucun texte n'y est accepté.

**Les points à examiner** sont des questions qu'appelle ce type de politique : le recours, les comportements
autour d'un seuil, l'entretien de ce qui a été construit. Cochez ceux que vous avez examinés et ajoutez un
commentaire. Ils restent avec l'étude d'une exécution à l'autre, et n'entrent dans le rapport que si vous
cochez *Mettre dans le rapport*. Sous « Ce qu'il faut regarder ensuite », un relecteur peut faire d'un point
une recommandation : ses résultats y sont joints.

### Les recommandations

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
les réponses en bref, tirées des seuls résultats acceptés. Sous chaque question vient son texte, avec qui l'a
rédigé, puis les résultats en détail.

Chaque exécution produit un rapport en français et en anglais, sous forme de
page web autonome, de document Word et, lorsque le serveur dispose de la
bibliothèque PDF, de PDF. L'annexe méthodologique indique les paramètres, les
versions des bibliothèques et l'empreinte des entrées, de sorte qu'une
exécution puisse être reproduite. Chaque téléchargement est journalisé.

## Obtenir de l'aide

Les questions d'accès et d'emplacement des données s'adressent à votre
administrateur. Pour signaler un problème du logiciel, voir `CONTRIBUTING.md`
(en anglais) ; ne joignez jamais de données réelles.
