# Travail depuis GitHub, sans compilation

Le dépôt est **`stephanefly/photoboothIA`**, branche `main`.
Y publier le code avant de lancer l’installation GitHub sur le PC.
Les scripts ne créent pas un dépôt distant ni de compte GitHub automatiquement.

## Sur le PC du photobooth — une seule fois

1. Fermer l’ancienne application.
2. Garder Python 3.12 64 bits s'il est déjà installé. Le lanceur le recherche,
   puis tente l'installation par `winget` si nécessaire et disponible ; sinon
   installer Python manuellement depuis python.org puis relancer.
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

Il n’y a aucune compilation : le raccourci appelle `windows/Demarrer.ps1`,
vérifie les imports requis puis lance le code avec `pythonw.exe`, sans navigateur
ni console visible quand l'environnement est prêt. Si l'environnement ou des
dépendances manquent, il ouvre la préparation en console pour montrer sa progression
ou l'erreur. La construction `.exe` reste une possibilité de distribution future.

Tous les `.cmd` se trouvent dans `windows/`. Le travail reste à la racine du projet.
Au premier lancement, l'application adapte l'ancien raccourci de mise à jour
s'il vise encore le fichier à la racine, et son ancien raccourci Python direct
vers le lanceur qui vérifie les dépendances. Les raccourcis personnalisés restent intacts.
En cas d’erreur de migration du raccourci, exécuter `windows/Installer_et_lancer.cmd`.

La mise à jour refuse de démarrer si l’application est ouverte, si des fichiers de
code ont été modifiés localement, si la branche n’est pas `main` ou si le dépôt
`origin` n’est pas celui attendu. Elle utilise `git pull --ff-only` : aucune fusion
automatique et aucune suppression forcée des changements locaux.

## Données conservées sur le PC

Les réglages, cadres importés, photos et journaux restent dans les données locales
`%LOCALAPPDATA%\MySelfieAI` ou le dossier photos choisi. Les clés API restent dans
le coffre Windows ou le fichier local `config.yaml`, ignoré par Git.
Saisir une nouvelle clé dans **Paramètres IA** suffit ; aucun YAML n'est nécessaire.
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
# Flux de publication Windows et Ubuntu

`main` contient le code commun. Créer une branche fonctionnelle par sujet et travailler dans des clones ou worktrees séparés si plusieurs tâches avancent simultanément. Conserver les changements en PR jusqu’à validation de leur portée, puis fusionner vers `main`.

À chaque modification, incrémenter de 1 le dernier nombre de `__version__` dans `myselfieai/__init__.py`. Par exemple, `0.6.1` devient `0.6.2`. Modifier les deux premiers nombres uniquement sur demande explicite de l’utilisateur. Le format reste `X.X.X`, sans suffixe.

Pour une publication, valider les tests et créer le tag `booth-vX.X.X` sur le commit qui sera compilé, par exemple `booth-v0.6.2` pour la version `0.6.2`. Publier une release GitHub standard à partir de ce tag. Les deux workflows vérifient que le tag correspond à la version et joignent leurs fichiers après les tests et l’exécution de leur paquet. Une version testée sur un seul système peut donc être disponible pour ce système pendant que l’autre est en cours de validation.

Windows livre `MySelfieAI-Windows-x64.zip` et `MySelfieAI-Mise-a-jour-<version>-Windows-x64.exe`. Ubuntu livre `MySelfieAI-Linux-amd64.deb`. Les actions de PR déposent les résultats de validation comme artefacts, sans les joindre à une release. Les boîtiers téléchargent uniquement le fichier de leur système à partir des releases publiques stables, vérifiées par empreinte SHA-256.
