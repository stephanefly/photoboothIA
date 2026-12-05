# Moteur local AMD pour MySelfieAI

Dans le dossier du logiciel, `windows/Installer_IA_locale.cmd` installe le moteur.
Choisir ensuite **Paramètres IA → Moteur → Local — sur ce PC**, puis Enregistrer.
Ce sélecteur propose seulement OpenAI et Local. Le choix reste enregistré entre
les lancements ; Annuler abandonne le changement. En Local, aucun champ de clé
API ni de modèle OpenAI n’est affiché. Dans l’onglet Manga ou un autre style,
**Tester ce style sur une photo** utilise le moteur actuellement choisi, même
avant Enregistrer. Si le moteur manque, une indication invite à l’installer.
La capture photobooth, la conservation de l’original et l’impression suivent
le parcours habituel.

Python **3.12, 3.11 ou 3.10 en 64 bits** convient au moteur. L’installateur
réutilise en priorité le Python de `.venv`, sinon il détecte ces versions via `py`.
Il crée `.venv-local` séparément, sans ajouter torch dans le Python du logiciel.
L'installation télécharge les dépendances et plusieurs Go de poids. Prévoir
15 Go libres et une connexion lors de l'installation. Ensuite le traitement
fonctionne hors ligne : les portraits passent par des fichiers temporaires
locaux, sans serveur ni appel API. Les fichiers temporaires sont supprimés
à la fin de chaque tentative. Aucun repli automatique vers un fournisseur en ligne.

Le modèle utilisé est [nitrosocke/Ghibli-Diffusion](https://huggingface.co/nitrosocke/Ghibli-Diffusion),
révision `7600fd7`, sous CreativeML OpenRAIL-M (copie jointe).
Il s'agit d'un modèle existant configuré en image-to-image, pas d'un entraînement neuf.
Le prompt est celui du style sélectionné, initialisé avec le texte français fourni.
Un ancien prompt par défaut est migré ; les prompts personnalisés restent conservés.
Ce modèle ancien peut réagir moins bien au français : le rendu reste à comparer.

Le calcul est limité à 512 px sur le côté long pour la RX 580 8 Go, float32,
20 pas et intensité 0,60. Les marges techniques sont retirées et `manga.png`
retrouve les dimensions exactes du portrait original, sans découper la composition.
Cet agrandissement n'ajoute pas de détail haute résolution. Le fichier d'impression
reste composé suivant les réglages existants du cadre et du papier.

La ressemblance, les poses, les groupes et la vitesse ne sont pas garantis.
Chaque transformation charge le modèle dans un processus isolé puis le libère :
ce premier raccordement privilégie la compatibilité des deux environnements.
Après 30 minutes, le calcul est interrompu, sans réessai ni impression automatique.
Le bouton Manga reste indisponible tant que les fichiers du moteur ne sont pas installés.
Le test de l'installateur vérifie une opération DirectML, pas une génération complète.
Aucun test réel RX 580/Windows n'a pu être exécuté dans l'environnement de développement.

## Erreurs et diagnostic

**Détails → Copier** fournit l’étape, l’erreur, les versions et une trace technique
limitée. Le fichier `diagnostic_ia.txt` est conservé avec l’original de la session.
L’erreur `Cannot set version_counter for inference tensor` a été signalée dans
[Microsoft DirectML #602](https://github.com/microsoft/DirectML/issues/602).
La version 0.3.2 utilise `torch.no_grad()` plutôt qu’`inference_mode()` ; mettre
à jour le code, relancer et tester manuellement sur la borne. Aucun changement
des poids ni téléchargement supplémentaire requis pour ce correctif.

## Version exécutable

`windows/Construire_exe.cmd` copie ce dossier et l'installateur à côté de l'exécutable.
Lancer **windows/Installer_IA_locale.cmd dans le dossier contenant MySelfieAI.exe**,
même si le moteur a déjà été installé dans le dossier du dépôt.
Les poids et environnements Python ne sont jamais inclus dans Git ni dans l'archive
source. L'application exécutable utilise également ce Python local externe.
