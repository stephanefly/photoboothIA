# Travail depuis GitHub, sans compilation

Le dépôt est **`stephanefly/photoboothIA`**, branche `main`.
Y publier le code avant de lancer l’installation GitHub sur le PC.
Les scripts ne créent pas un dépôt distant ni de compte GitHub automatiquement.

## Sur le PC du photobooth — une seule fois

1. Fermer l’ancienne application.
2. Garder Python 3.12 64 bits, déjà utilisé pour le prototype.
3. Installer Git pour Windows depuis https://git-scm.com/downloads/win si nécessaire.
4. Lancer **windows/Installer_depuis_GitHub.cmd** depuis l’archive ou le code téléchargé.
   Pour un dépôt privé, Git peut demander une connexion à ton compte GitHub via
   son mécanisme normal d’authentification. Aucun token n’est à coller dans le code.
5. Le programme clone le dépôt dans `%USERPROFILE%\PycharmProjects\photoboothIA`, prépare
   son environnement Python et crée deux raccourcis sur le bureau :
   **MySelfieAI** et **Mettre a jour MySelfieAI**.

Le premier lancement GitHub dépend de la création effective du dépôt et de son accès.
En cas d’erreur de clone, le script conserve les anciens fichiers ; un dossier partiel
peut rester à examiner avant une nouvelle tentative. Il ne le supprime pas automatiquement.

## À chaque évolution

1. Les changements validés sont publiés sur `main`.
2. Sur le PC, cliquer sur **Quitter** dans le photobooth.
3. Double-cliquer sur **Mettre a jour MySelfieAI**.
4. Quand la mise à jour est terminée, ouvrir **MySelfieAI**.

Il n’y a aucune compilation : le raccourci lance directement le code Python avec
`pythonw.exe`, sans navigateur ni console visible. Les dépendances sont vérifiées
par pip. La construction `.exe` reste une autre possibilité pour une distribution future.

Tous les `.cmd` se trouvent dans `windows/`. Le raccourci MySelfieAI continue de
lancer Python à la racine. Au premier lancement après ce déplacement, l’application
adapte l’ancien raccourci de mise à jour s’il vise encore le fichier à la racine.
En cas d’erreur de migration du raccourci, exécuter `windows/Installer_et_lancer.cmd`.

La mise à jour refuse de démarrer si l’application est ouverte, si des fichiers de
code ont été modifiés localement, si la branche n’est pas `main` ou si le dépôt
`origin` n’est pas celui attendu. Elle utilise `git pull --ff-only` : aucune fusion
automatique et aucune suppression forcée des changements locaux.

## Données conservées sur le PC

Les réglages, cadres importés, photos et journaux restent dans les données locales
`%LOCALAPPDATA%\MySelfieAI` ou le dossier photos choisi. Les clés API restent dans
le coffre Windows ou le fichier local `config.yaml`, ignoré par Git.
Ces données ne sont pas envoyées sur GitHub. Seul `config.yaml.example`, sans clé,
est versionné. `config.yaml` ne bloque pas la mise à jour et n’est pas écrasé par elle.
L’ancienne copie ZIP dans `application` reste en place ; le raccourci pointe désormais
vers le projet `PycharmProjects\photoboothIA`. Ne pas recopier une ancienne archive sur le clone Git.

Les versions à partir de 0.1.4 utilisent un verrou commun pour le photobooth et la
mise à jour. Pour migrer depuis une ancienne version, il faut la fermer manuellement
avant la première installation GitHub, car elle ne possède pas encore ce verrou.

## Préparation du dépôt

Publier le code, les scripts, les tests et les exemples synthétiques fournis.
Ne pas publier `.venv`, `.env`, une clé API, `settings.json`, les journaux ou les photos
clients. Le fichier `.gitignore` exclut les dossiers habituels ; il ne remplace pas
une vérification du contenu avant chaque publication.

Les tests de mise à jour utilisent des dépôts Git locaux temporaires. Ils vérifient
la mise à jour fast-forward, les modifications locales, la divergence, la mauvaise
branche, le mauvais dépôt et l’exclusion entre lancement et mise à jour. Ils ne
remplacent pas un essai d’authentification et d’installation sur ton Windows.
