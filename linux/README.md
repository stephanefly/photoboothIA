# MySelfieAI sur Ubuntu 24.04 LTS amd64

## Installation et premier démarrage

```bash
sudo apt install ./MySelfieAI-Linux-amd64.deb
myselfieai
```

APT installe automatiquement les dépendances du paquet, dont libgphoto2, CUPS, Gutenprint et le trousseau GNOME. Le menu Applications contient **MySelfieAI**. Pour créer aussi le raccourci de la session sur le Bureau, lancer `myselfieai-desktop-shortcut` en tant qu’utilisateur. `myselfieai --windowed` ouvre l’application en fenêtre et `myselfieai --setup` ouvre l’assistant de matériel.

Le logiciel conserve les événements, les réglages, les photos et les templates sous `$XDG_DATA_HOME/MySelfieAI`, ou `~/.local/share/MySelfieAI` si ce chemin XDG est absent. Le dossier parent choisi pour un événement reste pris en compte.

## Canon, webcam et tirage

- Brancher le Canon par USB, l’allumer en mode photo, choisir JPEG puis fermer les importateurs automatiques de photos. `gphoto2 --auto-detect` affiche les modèles que la bibliothèque trouve. Si la connexion échoue, vérifier les règles USB et les permissions de la session avant de recommencer. Lancer l’application dans la session graphique de l’opérateur.
- Dans **Paramètres → Caméra**, choisir **Canon EOS — libgphoto2** et **Tester le Canon**. L’autofocus suit le mode de l’objectif et du boîtier. En mise au point manuelle, positionner l’objectif sur **MF**. Pour un flash filaire, le boîtier doit accepter l’arrêt du Live View par libgphoto2. Le mode **Sans aperçu** reste disponible si cette commande manque. Le test doit couvrir l’aperçu, le JPEG, le flash s’il est utilisé et la reprise après débranchement.
- Les webcams USB V4L2 sont proposées sous **Webcam USB**. Sélectionner l’index de la caméra dans les paramètres.
- Créer une file DNP DS620 dans **Paramètres Ubuntu → Imprimantes** ou CUPS, avec le pilote Gutenprint adapté et le papier réellement chargé. Ensuite choisir cette file dans **MySelfieAI → Impression**, vérifier le format affiché et faire un tirage test. Pour une bande 5 × 15, choisir le format que la file annonce. Le mode double bande avec coupe exige une file réglée pour la coupe 2 pouces et un essai papier.
- `myselfieai --diagnostic ./diagnostic.json` liste les appareils détectés et les files reconnues. Le diagnostic n’ouvre pas d’aperçu et n’imprime aucune photo.

## OpenAI

Sélectionner **Paramètres IA → OpenAI** et enregistrer la clé dans le trousseau de la session. Une session graphique avec Secret Service actif et trousseau déverrouillé est requise. L’IA locale DirectML est disponible sous Windows. Sous Linux, sélectionner OpenAI ou choisir la capture classique.

## Mises à jour et restauration

L’application installée vérifie les versions au démarrage et depuis **Paramètres → À propos → Mettre à jour**. Elle sélectionne l’asset `MySelfieAI-Linux-amd64.deb`, vérifie son SHA-256 et demande une autorisation Ubuntu pour installer le paquet. Elle sauvegarde le paquet installé avec `dpkg-repack` avant la transaction, vérifie la version et le démarrage de Qt sous le compte de l’opérateur après APT, puis restaure le paquet précédent si ces contrôles échouent. En cas d’échec de la restauration APT, le paquet de secours est conservé dans `/var/lib/myselfieai-recovery` et le détail figure dans `mise-a-jour.log`. Les données de la session sont hors du paquet Debian.

## Développement

```bash
sudo apt install gphoto2 python3-gphoto2 python3-venv libegl1 libgl1 libxkbcommon-x11-0 libxcb-cursor0
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python -m pytest -q
bash linux/build-deb.sh dist
```

La construction exporte les sources de `HEAD`. Le lancement de développement est `python main.py --windowed`. L’architecture ARM64 pourra réutiliser les adaptateurs communs après validation des roues Python, du paquet et du matériel. La distribution actuelle cible amd64.
