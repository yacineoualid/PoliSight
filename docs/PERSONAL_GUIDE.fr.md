# PoliSight sur votre ordinateur

[English](PERSONAL_GUIDE.md)

Pour un évaluateur, sur un ordinateur portable ou de bureau, sans serveur. Vos fichiers restent sur
l'ordinateur, et PoliSight n'ouvre aucune connexion vers internet. Pour une organisation à plusieurs
utilisateurs, voir `docs/ADMIN_GUIDE.md`.

## Ce qu'il vous faut

- Windows 10 (1809 ou plus récent) ou Windows 11, 64 bits. 8 Go de mémoire, 16 Go si vous ajoutez un modèle de
  langue local.
- Environ 2 Go d'espace disque, en plus de vos fichiers.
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
2. Ajoutez une démonstration pour essayer. La politique et tous les chiffres sont inventés.
3. *Nouvelle étude* crée votre propre étude, à partir de vos fichiers.

`docs/USER_GUIDE.md` suit une étude pas à pas. Vous avez les rôles d'analyste et d'expert relecteur.

## Vous analysez et vous relisez : ce que disent les rapports

Partout ailleurs, la personne qui relit n'est pas celle qui a analysé. Sur votre propre ordinateur, vous faites
les deux : chaque rapport et la page de l'étude le disent, « Analyse et relecture par la même personne ». C'est
une information pour vos lecteurs, non une faute.

Pour qu'un collègue relise vos résultats sur cet ordinateur, ouvrez *Cet ordinateur*, puis *Utilisateurs*, et
créez un compte avec le rôle d'expert relecteur. La mention disparaît pour les résultats qu'il accepte, et reste
pour les autres.

## Protéger vos fichiers

PoliSight remplace les noms de vos fichiers par des codes. La clé de ces codes est sur le même disque que vos
études : sur un portable, seul le chiffrement du disque les protège en cas de perte ou de vol.

- **Windows 11 Famille** : Paramètres, Confidentialité et sécurité, Chiffrement de l'appareil.
- **Windows Professionnel ou Entreprise** : cherchez « Gérer BitLocker » dans le menu Démarrer.
- Sur un ordinateur de votre organisation, demandez au service informatique : il est souvent déjà activé.

PoliSight ne peut pas le vérifier pour vous. Gardez aussi une copie de vos études, sur un disque chiffré :
arrêtez PoliSight, puis copiez le dossier entier qu'indique *Cet ordinateur*.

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
