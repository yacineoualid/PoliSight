# PoliSight 0.3.0

[English](RELEASE_NOTES.md)

PoliSight évalue une politique publique avec les données que vous détenez, sur votre ordinateur ou sur le serveur de
votre organisation. Vos données y restent. Il aide aussi avant qu'il y ait des données.

## Nouveau dans cette version

- **Se repérer dans une étude.** Toutes les pages sont dans un menu à gauche, dans l'ordre du travail. *Prochaine étape*
  dit quoi faire maintenant, sur chaque page : verrouiller le plan, relire, signer, lire les rapports.
- **Voir où en est une étude.** La vue d'ensemble montre ce qui est fait, ce que l'étude demande, et où en est chaque
  réponse.
- **Lire des noms, pas des codes.** Les tableaux, les colonnes, les contrôles et les rapports ont un nom en français et
  en anglais.
- **Lire un français écrit comme tel.** Les nombres prennent une virgule, et ce qui restait en anglais est traduit, dans
  les démonstrations aussi. Les pages d'une étude déjà faite se lisent ainsi ; un rapport déjà écrit ne change pas.

## Ce que vous pouvez faire

- **Créer une étude dans le navigateur** : décrire la politique, envoyer les fichiers, dire ce qu'est chaque colonne,
  écrire les questions. Aucun fichier n'est à écrire.
- **Savoir ce que vos données permettent** : un verdict pour chaque plan d'évaluation, avec la raison et les données
  qui manquent.
- **Mesurer un effet** : sept plans d'évaluation, de l'expérience randomisée à la série chronologique interrompue,
  sous un plan d'analyse verrouillé avant de voir les résultats.
- **Tester une autre règle**, et rapporter les coûts aux résultats.
- **Décrire qui la politique atteint** : groupes, cas atypiques, évolution d'une cohorte à l'autre.
- **Interroger des lois et des rapports, et coder des réponses ouvertes**, avec un modèle de langue qui fonctionne
  chez vous.
- **Lire chaque question en langage clair**, en français et en anglais : la réponse, la confiance à lui accorder, ce
  qui ne peut pas être conclu.
- **Rapporter** en HTML, Word et PDF, et suivre les recommandations avec un responsable et une date.

Aucun résultat n'atteint un décideur avant qu'un relecteur ne l'ait accepté. Six études sur des données inventées
accompagnent PoliSight, pour l'essayer.

## L'installer

| Pour | Fichier | Guide |
|---|---|---|
| Une personne, sous Windows 10 ou 11 | `PoliSight-0.3.0-windows-x64.exe` (79 Mo ; 365 Mo une fois installé) | [Sur votre ordinateur](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/docs/PERSONAL_GUIDE.fr.md) |
| Une personne, sur un Mac ou sous Linux | `polisight-0.3.0-py3-none-any.whl`, avec Python 3.11 à 3.13 | [Le même guide, dernière section](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/docs/PERSONAL_GUIDE.fr.md) |
| Une organisation, sur son serveur | le code source de cette version, avec Docker Compose | [Guide de l'administrateur](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/docs/ADMIN_GUIDE.fr.md) |

Le programme d'installation n'est pas signé : Windows peut dire qu'il ne connaît pas l'éditeur. Comparez son empreinte
à celle du fichier `PoliSight-0.3.0-windows-x64.exe.sha256` avant de l'ouvrir. Le guide dit comment faire.

## Un modèle de langue, si vous le souhaitez

PoliSight écrit tous les textes sans modèle. Sur votre ordinateur, une page peut installer Gemma 4, après votre
accord, et l'y tester. PoliSight ne le propose ensuite que pour ce qu'il fait assez bien.

| | Gemma 4 E2B | Gemma 4 E4B |
|---|---|---|
| Mémoire de l'ordinateur | 8 Go ou plus | 16 Go ou plus |
| À télécharger | 3,4 Go | 5,2 Go |
| Textes des questions | assez bon | assez bon |
| Réponses à partir de documents | à lire de près | assez bon |
| Codage des réponses ouvertes | assez bon | assez bon |

Ces verdicts ont été obtenus sur quatre cœurs, sans carte graphique, sur quelques textes inventés.

## Ce qu'il faut savoir avant de l'utiliser

- **Lisez ce que le modèle écrit.** Ses chiffres et ses citations sont contrôlés, et des phrases fausses passent
  encore : un pourcentage retourné, un chiffre juste sous un mauvais nom.
- **Le modèle ne rédige pas une étude entière** sur un ordinateur personnel : les deux modèles ci-dessus répètent les
  chiffres et concluent rarement. Une organisation peut en utiliser un plus grand sur son serveur.
- **Seul, vous analysez et vous relisez.** Chaque rapport le dit. Un collègue peut relire sur le même ordinateur,
  ou depuis le sien.
- **Une colonne de oui et de non avec des cellules vides, dans un fichier Parquet,** ne peut pas être lue par cette
  version : elle est nommée, et jamais donnée avec des valeurs fausses. Enregistrez le fichier en CSV.
- **Un contrôle synthétique compare chaque lieu avec tous les autres.** Il prend une seconde pour 40 lieux, et environ
  sept minutes pour 1 000.
- **Votre disque protège vos fichiers.** Sur un ordinateur portable, activez son chiffrement (BitLocker ou FileVault).
- **Les cartes graphiques ne sont pas utilisées** par le modèle que PoliSight installe. Sur un Mac ou sous Linux,
  installez d'abord Ollama.
- **Le PDF sous Windows** est produit par votre navigateur, à partir du rapport HTML.
- **PoliSight ne déplace pas une étude** d'un ordinateur vers un serveur : elle y est recréée à partir de ses
  fichiers.
- **Rien ne se met à jour tout seul.** Une nouvelle version est un nouveau programme d'installation. Vos études sont
  conservées : cela a été essayé depuis les versions 0.1.0 et 0.2.0. Si vous venez de la 0.1.0, copiez votre dossier
  avant, car elle ne l'ouvre plus ensuite.

## Pas encore vérifié

- Seuls des tests automatiques ont installé cette version, sous Windows, du premier démarrage au rapport. L'auteur a
  installé la précédente, la 0.2.0, avec Gemma 4 E4B sur son propre PC, et les deux ont fonctionné. Aucune durée n'a
  été notée.
- La méthode de la thèse donne les mêmes résultats que son script d'origine sur des données inventées. La comparaison
  sur les données réelles reste à faire par l'auteur.
- Aucun évaluateur ne nous a encore dit ce qu'il pense de PoliSight : ni de ce que la version 0.2.0 a apporté (la
  préparation avant les données, les éléments sur la théorie du changement, la relecture depuis un autre ordinateur,
  les fichiers d'autres outils), ni du menu et de la prochaine étape de celle-ci. Aucun fichier de Stata, de SPSS ou
  Parquet d'un office statistique n'a été lu : seulement des fichiers écrits pour les tests. Une relecture a été
  échangée entre deux installations, pas entre deux personnes.
- Les mots de « Comment elle agit », les titres du protocole et le français des contrôles et du journal attendent la
  lecture de l'auteur. Les messages d'erreur sont en anglais.
- L'installation sur un serveur a été testée en intégration continue, pas dans une organisation.
- Aucun grand modèle de langue n'a été essayé.

## Licence, citation, problèmes

Le code est sous licence MIT, la documentation sous CC BY 4.0. Pour citer PoliSight, utilisez
[CITATION.cff](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/CITATION.cff). Signalez un problème dans les
[tickets](https://github.com/yacineoualid/PoliSight/issues), jamais avec des données réelles ; un problème de sécurité
passe par le [canal privé](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/SECURITY.md). Tous les changements sont
dans le [journal des changements](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/CHANGELOG.md).
