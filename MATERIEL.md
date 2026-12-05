# Canon EOS 550D et DNP DS620 — préparation Windows 11

Le logiciel utilise Canon EDSDK pour la capture et le pilote Windows DNP
pour l'impression. Obtenir les pilotes et les DLL officielles auprès des
fabricants, puis les installer sur le PC de la borne.

`windows/Aide_materiel.cmd` ouvre les deux sites officiels et le dossier local
proposé pour le SDK ; ce lanceur n'installe aucun pilote et n'accepte aucune licence.

## Commencer par l'assistant

Ouvrir **Paramètres → Installation rapide**, ou double-cliquer sur
**windows/Configurer.cmd**. L'assistant apparaît aussi au premier lancement.

1. Brancher et allumer le Canon et la DS620 ; fermer EOS Utility/dslrBooth.
2. **Importer le ZIP Canon** obtenu depuis le portail Canon (ou le déposer dans
   la fenêtre). Le logiciel choisit les DLL de la bonne architecture et conserve
   leurs dépendances voisines dans `%LOCALAPPDATA%\MySelfieAI\canon_sdk`.
   Un dossier déjà extrait peut aussi être importé. Aucun SDK n'est fourni ici.
3. Si nécessaire, **Installer le pilote DS620** : téléchargement depuis le lien
   officiel DNP, contrôle SHA-256 du paquet, ouverture de l'installateur constructeur.
   Confirmer la demande administrateur Windows et terminer cet installateur.
   Aucun redémarrage n'est effectué automatiquement.
4. **Rechercher le matériel**, puis **Tester l'aperçu Canon**. L'aperçu ne prend
   pas de photo. Une seule caméra et une seule file DS620 compatibles sont
   proposées automatiquement ; en cas d'ambiguïté, choisir dans les paramètres.
5. **Utiliser le matériel trouvé**. Depuis les paramètres, cliquer ensuite
   **Enregistrer** ; **Annuler** abandonne les changements de réglages. L'installation
   d'un pilote ou la copie explicite de DLL reste effectuée même si on annule.
6. Vérifier une capture vers PDF, puis une impression papier volontaire.

Le SDK déjà configuré, le dossier `canon_sdk` local et certains dossiers Canon
extraits dans Téléchargements sont recherchés sans parcourir le disque entier.
Les DLL sont vérifiées sans les charger pendant la recherche. Les versions
différentes ne sont pas choisies arbitrairement. **Garder mes réglages** conserve
les réglages précédents, sans appliquer les propositions matérielles.

Le paquet DNP Windows 11 actuellement vérifié est `Win_11_DP-DS620_Driver-1-3.zip`
(pilote 2.0.1.2 dans son fichier Readme), empreinte SHA-256 :
`414f663aede353928e14c898aaacf4157aae7cfd02bdda42639d3a2480779c06`.
**Pilote déjà téléchargé** accepte ce même paquet hors ligne. Un autre paquet
reste installable manuellement depuis le site DNP, sans être exécuté par cet
assistant. Le téléchargement est déclenché uniquement par l'opérateur.

La présence d'une file d'impression n'atteste pas du papier, du ruban ou de
la liaison USB. Les étapes manuelles ci-dessous restent disponibles si nécessaire.

## Canon EOS 550D / Rebel T2i / Kiss X4

1. Obtenir **Canon EDSDK Windows x64** via https://developers.canon-europe.com/.
   Un compte développeur et l'accès au SDK peuvent être nécessaires. Respecter
   les conditions Canon. Le connecteur est écrit selon la référence **13.20.11** ;
   employer un SDK récent compatible Windows 11, avec ses en-têtes et dépendances.
2. Extraire les DLL x64 du même paquet dans un dossier local durable, par exemple
   `%LOCALAPPDATA%\MySelfieAI\canon_sdk`. Ne pas mélanger x86/x64 ou différentes
   versions. L'application utilise Python 3.12 x64 et appelle EDSDK.dll via ctypes.
   Les prérequis Microsoft du SDK choisi sont ceux de la documentation Canon.
   Aucune DLL récupérée sur un site de « DLL manquante » n'est nécessaire.
3. Relier le 550D en USB, l'allumer et fermer **EOS Utility, dslrBooth** et les
   autres logiciels qui réservent l'appareil. Une seule caméra 550D connectée
   pour ce prototype. Prévoir une alimentation stable pour une prestation.
4. Sur le boîtier, choisir le mode **photo**, par exemple M ou P, et la qualité
   **JPEG**. Régler l'objectif sur AF pour autoriser l'autofocus. Le test de
   connexion renseigne les valeurs ISO, ouverture et vitesse proposées par le
   boîtier dans son mode actuel. Le choix **Réglage du boîtier** garde la valeur
   du boîtier. Les valeurs choisies dans l'application sont appliquées pendant
   la session puis restaurées à la fermeture si la liaison répond encore.
5. Ouvrir **Paramètres → Caméra**, choisir **Canon EOS 550D — EDSDK** comme source
   et sélectionner le dossier qui contient `EDSDK.dll`. Sous **Mode Canon**,
   choisir **Aperçu en direct (Live View)** pour afficher le retour vidéo ou
   **Flash studio filaire** pour un flash relié à la griffe. Dans ce mode,
   l’aperçu reste actif pendant le cadrage et le compte à rebours. La capture
   attend l’arrêt du Live View du boîtier avant de déclencher. L’aperçu est
   rétabli après réception du JPEG tant que la session caméra est ouverte.
   Le réglage **Sans aperçu** est disponible pour une prise sans retour vidéo.
   **Tester le Canon** ouvre une session de vérification. Pour vérifier l'éclair,
   cliquer sur **Prendre et enregistrer une photo test**. Le JPEG est sauvegardé
   dans un dossier de session sans traitement IA ni impression.
6. Enregistrer et tester **Commencer → Classique → Prendre la photo**, d'abord
   vers **PDF (test)**. Vérifier la netteté, l'orientation et la résolution de
   `original.jpg`. Le fichier contient les octets du JPEG téléchargé du boîtier.
7. Tester le flash réel, les reconnexions, le redémarrage du logiciel et le
   comportement en veille. Le logiciel restaure SaveTo et les propriétés du
   live view à la fermeture si le boîtier répond encore. En capture invité,
   une déconnexion signalée par le SDK déclenche une recherche pendant une minute.
   Il faut appuyer de nouveau après une capture interrompue.

### Dépannage Canon

| Message | Vérification |
| --- | --- |
| DLL absente / invalide | Choisir le dossier des DLL, pas celui des headers ou des fichiers .lib |
| Architecture incompatible | EDSDK x64 et Python x64 ; conserver les dépendances du même paquet |
| Chargement EDSDK impossible | Lire les prérequis du SDK Canon, vérifier ses dépendances et la version Windows |
| 550D non détecté | USB, alimentation, Windows Gestionnaire de périphériques ; fermer EOS Utility/dslrBooth |
| Boîtier occupé | Fermer les autres clients du boîtier, puis refaire un essai manuel |
| Live view indisponible | Mode photo et réglages Live View du 550D ; attente limitée à 15 s entre images |
| Aucune photo reçue après 30 s | JPEG, autofocus, objectif, éclairage, USB ; pas de deuxième déclenchement automatique |

Les délais encadrent les boucles d'attente Python ; un blocage interne au pilote
ou à une fonction native du SDK demande une vérification Windows spécifique.

Canon répertorie le 550D parmi les appareils EDSDK pilotables. La liste **EDSDK
with RAW** x86/x64 concerne un autre ensemble de fonctions ; ce prototype utilise
le contrôle caméra et le transfert JPEG. Cela ne remplace pas un essai avec les
DLL, le firmware et le pilote USB réellement installés sur le PC.

Sources Canon consultées le 5 décembre 2026 :

- Liste des appareils : https://asia.canon/en/campaign/developerresources/sdk
- SDK et régions d'accès : https://developercommunity.usa.canon.com/s/article/Who-is-eligible-to-download-development-tools-files-from-this-website
- Référence Canon EDSDK 13.20.11, sessions, événements, streams, live view et capture :
  https://cdn.marketing-cloud.io/wp-content/canon_redesign_v2/uploads/2026/07/02163403/EDSDK_API_EN-4.pdf

## DNP DS620 (DP-DS620), USB

1. Utiliser **Installation rapide → Installer le pilote DS620**, ou installer
   manuellement depuis https://dnpphoto.eu/fr/telechargements/ et le bouton **Pilote DNP DS620 —
   Windows 11** dans Impression. Choisir le **pilote DS620 Windows 11**, respecter
   les instructions du fabricant et les éventuelles demandes administrateur.
   Aucun changement de firmware n'est nécessaire pour installer ce code.
2. Brancher la DS620 avec son pilote et charger papier/ruban compatibles.
   Choisir **4 × 6 pouces / 10 × 15 cm** dans les préférences Windows du pilote.
   Ne pas sélectionner un mode bande, multi-coupe ou panoramique pour ce test.
3. Dans **Paramètres → Impression**, cliquer **Actualiser les imprimantes**,
   sélectionner la file DNP, puis profil **DNP DS620**. Le mode
   **Automatique** reconnaît aussi DS620 dans le nom/la description exposés par Qt.
4. **Vérifier le pilote et le papier** montre le format reconnu, le nombre de
   travaux et les alertes transmises par Windows. Pour lire le consommable,
   utiliser un outil DNP compatible, tel que Hot Folder Print.
5. Régler orientation, **1 copie**, impression automatique désactivée. Le moteur
   sélectionne le 4 × 6 déclaré par le pilote (généralement 101,6 × 152,4 mm),
   demande 300 dpi et place l'image entière dans la zone imprimable. Le profil
   DS620 refuse l'envoi si aucun papier proche du 10 × 15 n'est déclaré.
6. **Tester l'impression** consomme une feuille sur une vraie DS620. Contrôler
   marges, orientation, couleur, finition et nombre de copies, puis tester une
   photo classique et enfin une transformation IA avec le cadre.

L'application demande une copie au pilote et gère elle-même les copies 1 à 5,
sans boîte de dialogue par photo. Les options de finition et de couleur restent
dans les préférences du pilote. Un travail accepté par Windows ne prouve pas
la sortie papier. Après une panne, vérifier la file avant de réimprimer ;
la composition est conservée et aucun renvoi automatique n'est déclenché.

### Bandes 5 × 15 cm

- Choisir **Bande 5 × 15 cm** si le pilote déclare le format natif 2 × 6 pouces.
- Si le pilote propose la coupe dans ses options avancées, réserver une file
  Windows à cet usage. Régler son papier sur 4 × 6 pouces et activer **2inch cut**.
  Sélectionner cette file avec **Bandes DNP 5 × 15 cm · file avec coupe 2 pouces**.
  Le pilote découpe la feuille et l'application y place deux bandes. Un nombre
  impair de copies laisse la dernière demi-feuille vierge. Utiliser une file
  avec coupe désactivée pour les photos 10 × 15.
- Valider d'abord en PDF, puis vérifier sur une feuille le sens de coupe, le
  cadrage et le nombre de bandes. Utiliser un PNG du même ratio que la bande
  dans l'orientation choisie.

Sources DNP :

- Pilote Windows 11 : https://dnpphoto.eu/downloads/
- Modèle, USB, médias 4 × 6 et systèmes : https://dnpphoto.eu/fr/produit/imprimantes-a-sublimation-thermique/ds620/
- Coupe 2 pouces : https://dnp-newprod-wp-content.cellar-c2.services.clever-cloud.com/uploads/2025/08/DP-DS620_PrinterDriverInstruction_For7810_V1.0.5.2_1_English.pdf#page=20
- Consommable : https://dnpphoto.eu/product/software-solutions/hot-folder-print/

## Source et EXE

Les chemins SDK/profil imprimante sont conservés dans les réglages locaux.
Pour un EXE, conserver le SDK dans le dossier utilisateur local choisi ou dans
un dossier externe dont le chemin est renseigné dans Caméra. Les DLL ne sont
pas incorporées automatiquement par PyInstaller. Le lanceur d'aide et ce guide
sont copiés à côté de l'application par le script de construction, ainsi que
`windows/Configurer.cmd` qui ouvre l'EXE avec `--setup`. Depuis le dossier
extrait, lancer `windows/Creer_raccourci_EXE.cmd` pour créer **MySelfieAI (EXE)**
sur le bureau. Le moteur local et son installateur restent externes.

Pour enregistrer un inventaire de diagnostic de la borne, utiliser
`MySelfieAI.exe --diagnostic diagnostic.json` depuis un dossier accessible en
écriture. Voir aussi `%LOCALAPPDATA%\MySelfieAI\myselfieai.log`.

Les DLL, installateurs, dossiers `canon_sdk/` et `drivers/`, poids et environnements
Python sont exclus des archives source. Aucun pilote/DLL propriétaire n'est
publié dans le dépôt. La simulation et le PDF restent disponibles sans matériel.

## Banc de validation

Depuis la racine du dépôt, lancer
`python -m tools.validate_booth artifacts/validation-100` dans le Python du
projet pour effectuer 100 captures simulées et vérifier les PDF. Pour une
endurance de huit heures, ajouter `--hours 8 --interval 60` et choisir un nouveau
dossier. Le banc vérifie l'intégrité de chaque JPEG et la relecture des réglages.
