# PoliSight sur votre ordinateur

[English](PERSONAL_GUIDE.md)

Pour un évaluateur, sur un ordinateur portable ou de bureau, sans serveur. Vos fichiers restent sur
l'ordinateur, et PoliSight n'ouvre aucune connexion vers internet. Seul l'assistant du modèle de langue, un
autre programme, télécharge, et seulement après votre accord. Pour une organisation à plusieurs utilisateurs,
voir `docs/ADMIN_GUIDE.md`.

## Ce qu'il vous faut

- Windows 10 (1809 ou plus récent) ou Windows 11, 64 bits. 8 Go de mémoire.
- Environ 2 Go d'espace disque, en plus de vos fichiers.
- Pour un modèle de langue, qui est facultatif : 16 Go de mémoire pour le meilleur, 8 Go pour le plus léger, et
  6 à 8 Go d'espace disque libre.
- Ni droits d'administrateur, ni Python, ni rien d'autre à installer.

Sur un Mac ou sous Linux, voir la dernière section.

## Installer sous Windows

1. Procurez-vous le programme d'installation, `PoliSight-<version>-windows-x64.exe`, et l'empreinte publiée avec
   lui.
2. Vérifiez l'empreinte. Dans le dossier du fichier, ouvrez PowerShell et comparez le résultat à celle qui est
   publiée :

```powershell
Get-FileHash .\PoliSight-*-windows-x64.exe
```

3. Ouvrez le programme d'installation. Windows peut afficher « Windows a protégé votre ordinateur », parce que
   le programme n'est pas signé par un éditeur qu'il connaît. Si l'empreinte est la bonne, choisissez
   « Informations complémentaires », puis « Exécuter quand même ». Si votre service informatique le bloque,
   envoyez-lui la section 13 de `docs/ADMIN_GUIDE.md`.
4. PoliSight est installé dans votre profil, avec une entrée dans le menu Démarrer.

## Premier démarrage

Démarrez PoliSight depuis le menu. Une fenêtre de texte s'ouvre, puis votre navigateur. Gardez la fenêtre
ouverte pendant votre travail : la fermer arrête PoliSight.

1. Choisissez votre nom et un mot de passe de 12 caractères ou plus.
2. Ajoutez une démonstration pour essayer, ouvrez-la et suivez *Prochaine étape*. La politique et tous les chiffres
   sont inventés.
3. *Nouvelle étude* crée votre propre étude, à partir de vos fichiers.

`docs/USER_GUIDE.md` suit une étude pas à pas. Vous avez les rôles d'analyste et d'expert relecteur.

## Vous analysez et vous relisez : ce que disent les rapports

Partout ailleurs, la personne qui relit n'est pas celle qui a analysé. Sur votre propre ordinateur, vous faites
les deux : chaque rapport et la page de l'étude le disent, « Analyse et relecture par la même personne ». C'est
une information pour vos lecteurs, non une faute.

La mention disparaît pour les résultats que quelqu'un d'autre accepte, et reste pour les autres. Il y a deux façons.

- **Sur cet ordinateur** : ouvrez *Cet ordinateur*, puis *Utilisateurs*, et créez un compte avec le rôle d'expert
  relecteur.
- **Depuis son propre ordinateur** : voyez la section suivante.

## Un collègue relit depuis son propre ordinateur

Vous avez tous les deux PoliSight. Un fichier part chez votre collègue, et une réponse revient. **PoliSight n'envoie
rien** : vous envoyez ces fichiers, par les moyens que votre organisation autorise.

1. **Vous demandez.** Dans votre étude, ouvrez *Relecture par un collègue*. La page liste ce que contient le fichier
   et ce qui reste chez vous. Choisissez *Écrire le fichier*, puis *Enregistrer*, et envoyez-le. Si des résultats
   citent un document interne, une case les laisse de côté.
2. **Il l'ouvre.** Sur la page des études, *Ouvrir une demande de relecture*. L'étude s'ouvre avec vos résultats, votre
   plan et vos textes, et sans vos données. Rien ne peut y être exécuté.
3. **Il décide**, avec les mêmes pages et la même liste de contrôle que pour ses propres études, signe la relecture,
   puis choisit *Enregistrer ma réponse* et vous envoie le fichier.
4. **Vous enregistrez.** Ouvrez sa réponse dans *Relecture par un collègue*. La page montre qui a décidé quoi, et un
   code. **Appelez votre collègue et comparez ce code avec celui de son écran**, puis choisissez
   *Enregistrer ces décisions*. Les rapports sont écrits sur votre ordinateur.

Si vous corrigez quelque chose ensuite, écrivez un nouveau fichier. Les décisions sur les résultats qui n'ont pas
changé sont gardées.

**Ce que contient le fichier** : les résultats et les tableaux, petits effectifs masqués, le plan verrouillé, ce que
vous avez déclaré sur la politique, les textes par question, et les décisions déjà prises avec leurs commentaires. **Ce
qu'il ne contient pas** : les données, les listes de noms, les noms de vos fichiers et de leurs colonnes, vos documents,
vos notes, et ce que les personnes ont écrit. Les noms que le plan et les résultats donnent aux variables voyagent : un
relecteur en a besoin.

**Ce que prouve le code** : la réponse vient de cet ordinateur, et personne ne l'a modifiée en chemin. Il ne prouve ni
qui est la personne, ni qu'elle est indépendante de votre analyse. Le rapport dit « Relu par », le nom, et « depuis un
autre ordinateur », et rien de plus. Une réponse faite sur votre propre ordinateur garde la mention de la même personne,
quel que soit son nom.

PoliSight refuse une réponse à un autre fichier, une réponse modifiée, et une réponse sur un résultat qui a changé
depuis. Il dit laquelle, et n'enregistre rien.

## Protéger vos fichiers

PoliSight remplace les noms de vos fichiers par des codes. La clé de ces codes est sur le même disque que vos
études : sur un portable, seul le chiffrement du disque les protège en cas de perte ou de vol.

- **Windows 11 Famille** : Paramètres, Confidentialité et sécurité, Chiffrement de l'appareil.
- **Windows Professionnel ou Entreprise** : cherchez « Gérer BitLocker » dans le menu Démarrer.
- Sur un ordinateur de votre organisation, demandez au service informatique : il est souvent déjà activé.

PoliSight ne peut pas le vérifier pour vous. Gardez aussi une copie de vos études, sur un disque chiffré :
arrêtez PoliSight, puis copiez le dossier entier qu'indique *Cet ordinateur*.

## Ajouter un modèle de langue, si vous le souhaitez

PoliSight écrit tous les textes sans modèle. Un modèle local, Gemma 4, formule les textes des questions
évaluatives, répond à des questions à partir de vos documents et code des réponses ouvertes. Il travaille sur
votre ordinateur, et ce que vous lui donnez n'en sort jamais. Chacun de ses textes est un brouillon tant que vous
ne l'avez pas accepté.

1. Depuis le menu Démarrer, ouvrez « PoliSight - modèle de langue », ou dans PoliSight : *Cet ordinateur*, puis
   *Installer un modèle de langue*. Une page s'ouvre.
2. Elle dit ce qu'est votre ordinateur et quel modèle lui convient. Sous 8 Go de mémoire, elle n'en conseille
   aucun.

| Modèle | Ordinateur | À télécharger | Par texte, sur quatre cœurs |
|---|---|---|---|
| Gemma 4 E4B | 16 Go de mémoire ou plus | 5,2 Go | environ une minute |
| Gemma 4 E2B | 8 Go de mémoire ou plus | 3,4 Go | environ une demi-minute |

3. Lisez ce qui sera téléchargé, depuis où et sous quelle licence, puis choisissez *Télécharger maintenant*. Vous
   pouvez arrêter et reprendre plus tard. Chaque fichier est vérifié.
4. Choisissez *Tester le modèle*. Le test dure de cinq à quinze minutes, sur des textes inventés. Pour chaque
   usage, il dit *assez bon*, *pour la formulation seulement : à lire de près* ou *pas assez bon sur cet
   ordinateur*. PoliSight ne propose pas un usage qui n'est pas assez bon. Si le résultat est médiocre, essayez
   l'autre modèle.
5. Choisissez *Fermer l'assistant*. PoliSight démarre désormais le modèle quand il démarre, et l'arrête quand il
   s'arrête.

Une phrase peut passer tous les contrôles et rester mal dite, ou en dire moins que le résultat. Lisez chacune
avant de l'accepter.

**Sans accès à internet.** Sur un autre ordinateur, qui a PoliSight et un accès à internet, ouvrez l'assistant et
utilisez *Préparer une clé USB pour un ordinateur sans accès à internet*. Copiez le dossier sur une clé. Sur votre
ordinateur, choisissez *Je l'ai sur une clé USB* : aucune connexion n'est ouverte.

**Pour le retirer** : *Supprimer le modèle*, dans l'assistant. Vos études ne sont pas touchées. Si vous retirez
PoliSight, le modèle part avec lui.

## Questions courantes

- **Arrêter** : *Cet ordinateur*, puis *Arrêter PoliSight*, ou fermez la fenêtre de texte.
- **Un rapport en PDF** : ouvrez le rapport HTML dans votre navigateur, imprimez-le et choisissez « Enregistrer
  au format PDF ».
- **Mot de passe oublié** : la fenêtre de texte montre la commande qui permet d'en choisir un autre.
- **Une nouvelle version** : arrêtez PoliSight et ouvrez le nouveau programme d'installation. Vos études sont
  conservées.
- **Retirer PoliSight** : Paramètres, Applications. Vos études restent dans leur dossier ; supprimez-le vous-même
  si vous n'en avez plus besoin.
- **Un calcul a été interrompu** : il est marqué comme échoué au démarrage suivant. Relancez-le.

## Mac et Linux

Il n'y a pas de programme d'installation. Avec Python 3.11 à 3.13 et `pipx`, installez le paquet publié avec le
programme d'installation :

```bash
pipx install "./polisight-<version>-py3-none-any.whl[web,library]"
```

```bash
polisight personal
```

Sur un Mac, FileVault chiffre le disque (Réglages Système, Confidentialité et sécurité).

Pour un modèle de langue, installez d'abord Ollama, depuis ollama.com, puis démarrez l'assistant. Il démarre une
seconde fois le programme de votre Ollama, pour PoliSight seul, avec son propre modèle, et laisse vos réglages et
vos modèles tels qu'ils sont :

```bash
polisight setup
```
