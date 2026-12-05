# Moteur local AMD pour MySelfieAI

Dans le dossier du logiciel, lancer `windows/Installer_IA_locale.cmd`, puis sélectionner
**Paramètres → Manga / IA → Fournisseur → Local — Radeon RX 580**.
Le bouton **Tester la transformation IA sur une photo** utilise ce même moteur,
sans clé API. La capture photobooth, la conservation de l'original et l'impression
suivent le parcours habituel.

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
Le prompt unique est celui des paramètres, initialisé avec le texte français fourni.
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

## Version exécutable

`Construire_exe.cmd` copie ce dossier et l'installateur à côté de l'exécutable.
Lancer **windows/Installer_IA_locale.cmd dans le dossier contenant MySelfieAI.exe**,
même si le moteur a déjà été installé dans le dossier du dépôt.
Les poids et environnements Python ne sont jamais inclus dans Git ni dans l'archive
source. L'application exécutable utilise également ce Python local externe.
