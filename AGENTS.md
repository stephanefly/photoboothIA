# MySelfieAI

- `main` est la branche permanente commune. Utiliser une branche temporaire par changement et ouvrir une PR après vérification. Travailler dans un clone ou un worktree distinct si une autre tâche modifie les mêmes sources.
- Garder une seule IHM PySide6 et une seule logique pour les sessions, l’IA OpenAI, les prompts, les templates, le traitement JPEG, les dossiers d’événement et l’impression. Vérifier les deux plateformes à chaque changement commun.
- Isoler les appels EDSDK, Windows et DirectML et les appels Ubuntu, libgphoto2, CUPS et Secret Service derrière les points d’entrée communs. Charger les dépendances natives seulement sur la plateforme concernée. Lorsqu’une fonction manque, afficher son état et permettre de continuer quand cela reste possible.
- Préserver en priorité le fonctionnement des bornes Windows déjà déployées, les réglages existants et le travail des autres branches. Conserver un seul numéro de version dans `myselfieai/__init__.py`. Publier uniquement en `X.X.X` sans suffixe, avec un tag `booth-vX.X.X`.
- Pour chaque modification, incrémenter de 1 le dernier nombre de la version. Modifier les deux premiers nombres uniquement sur demande explicite de l’utilisateur.
- Tester avant publication et distinguer simulation, détection et essai réel du matériel. Exécuter `python -m pytest -q` avec `QT_QPA_PLATFORM=offscreen` pour les tests locaux. Les pipelines Windows et Ubuntu publient uniquement leurs propres fichiers validés.
- Garder les dépendances et la taille des distributions aussi réduites que possible. Mettre à jour la documentation pour toute nouvelle dépendance ou limitation visible.
- Exclure les clés API, réglages personnels, photos clients, modèles locaux et SDK propriétaires des commits et des paquets publics. Conserver les clés dans le coffre système et les données utilisateur hors du dossier des binaires.
