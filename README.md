# MySelfieAI — Windows et Ubuntu

MySelfieAI partage la même interface tactile et le même traitement sur les deux plateformes.

- **Windows 11 x64** · [installation, EDSDK, DNP et DirectML](MATERIEL.md).
- **Ubuntu 24.04 LTS amd64** · [installation du paquet, libgphoto2, CUPS et OpenAI](linux/README.md).
- [État des validations logicielles et matérielles](COMPATIBILITE.md).
- [Branches, construction et publication des deux distributions](GITHUB.md).

Application tactile de prise de vue pour MySelfieBooth. Une photo par session,
classique ou manga, cadre PNG importé et impression. Pas de gestion d’événements.

## Préparation matérielle et version Windows

Le guide [matériel](MATERIEL.md) détaille les réglages Canon, les formats DNP,
le diagnostic Windows et le banc de validation. Le dossier construit contient
un exécutable autonome et le script `windows/Creer_raccourci_EXE.cmd`.

## Installation rapide

Au premier lancement, l'assistant **Préparons votre photobooth** recherche le
Canon reconnu par EDSDK, les DLL Canon déjà présentes et les files DS620 avec un format 4 × 6.
**Utiliser le matériel trouvé** applique les propositions ; **Garder mes réglages**
continue sans les appliquer. Les styles, clés, copies et options d'impression
existants sont conservés. Une file Windows détectée ne prouve pas une connexion
USB ni une sortie papier.

| Action | Automatisation |
| --- | --- |
| Lancer le logiciel | Vérification des dépendances ; préparation visible si l'environnement manque ou est incomplet |
| Installer Python | Tentative Python 3.12 x64 par `winget` si disponible ; lien python.org en cas d'échec |
| Préparer le Canon | Importer ou déposer le ZIP officiel : sélection des DLL compatibles et copie dans un dossier local durable |
| Préparer la DS620 | **Installer le pilote DS620** télécharge le paquet officiel vérifié puis ouvre son installateur avec la confirmation administrateur Windows |
| Vérifier le Canon | **Tester l'aperçu Canon** ouvre le live view sans prendre de photo |
| Refaire la préparation | `windows/Configurer.cmd` |

Le téléchargement du SDK nécessite toujours l'accès développeur Canon. Aucun
pilote, prise de photo, impression ou appel IA n'est lancé à la simple détection.
Le pilote DNP n'est installé qu'au clic explicite ; terminer son assistant Windows,
puis rechercher à nouveau le matériel. L'import hors ligne accepte le même ZIP
DNP vérifié. Si le fabricant change son paquet, utiliser son site ou mettre l'app
à jour. Les confirmations Windows ne sont pas contournées.

![Assistant de préparation Qt](exemples/apercu_installation.png)

## Canon EOS et DNP DS620

| Matériel | Ajout dans le logiciel | Préparation sur le PC |
| --- | --- | --- |
| Canon EOS | Détection du modèle par EDSDK, Live View selon le boîtier, déclenchement, autofocus et transfert JPEG selon les fonctions disponibles | SDK Canon Windows x64 officiel, DLL et dépendances du même paquet, USB, mode photo/JPEG ; fermer EOS Utility/dslrBooth |
| DNP DS620 | Profil 4 × 6, vérification du papier déclaré par le pilote, diagnostic sans imprimer, copies gérées une fois | Pilote DS620 Windows 11 officiel, papier/ruban, choix de la file et du profil dans Impression |

Le SDK officiel peut aussi être déposé dans `sdk/canon/` à la racine du projet ou à côté de `MySelfieAI.exe` (`sdk/canon/EDSDK.dll` et les DLL dépendantes du même paquet). La détection vérifie l'architecture et conserve les anciens chemins compatibles. Aucun binaire Canon n'est fourni ; utiliser les DLL officielles autorisées.

Sous Windows, un profil neuf utilise **Canon EOS automatique**. Brancher et allumer le Canon suffit si le SDK compatible est déjà installé. Sans SDK, ce mode démarre en simulation avec une indication à l’écran. **Canon EOS — EDSDK** force la source Canon et affiche le diagnostic si la liaison échoue. **Webcam USB** reste une source distincte et les profils existants gardent leur sélection.

À chaque session Canon, MySelfieAI affiche le modèle réellement connecté et donne la priorité aux **550D**, puis aux **600D** si plusieurs appareils sont reconnus. Dans **Impression**,
**Actualiser les imprimantes**, sélectionner la DS620 et vérifier le papier.
Le test d’impression réel consomme une feuille.

Le 550D, le 600D et certains hybrides sont couverts par des tests automatisés avec un double du SDK. La reconnaissance par EDSDK, un aperçu reçu et une capture JPEG validée sur une borne sont trois résultats distincts. Voir la procédure de validation physique et les limites dans [MATERIEL.md](MATERIEL.md).
Le lanceur `windows/Aide_materiel.cmd` ouvre les sites fabricants.
Les aperçus [Caméra](exemples/apercu_camera.png) et
[Impression](exemples/apercu_impression.png) proviennent de l’interface Qt réelle.

## Compteur de traitement — version 0.3.3

Un compteur tourne pendant la préparation de la photo, puis reste affiché sous
le résultat : **Traitement : 6,4 s** (exemple). Il mesure le délai de réception
de la capture au résultat du traitement : sauvegarde, chargement local ou appel
API, transformation et composition. Le compte à rebours photo et l’impression
se font en dehors de cette mesure. En cas d’échec, la durée de la tentative reste
visible ; Réessayer repart de zéro. Terminer ramène à l’accueil.
Le même compteur est disponible dans l’essai sur photo de l’opérateur.

Ce temps réel permet de comparer les essais à l’objectif de 5 à 7 secondes ;
les performances du moteur restent à mesurer sur la borne.

## Détails des erreurs locales — version 0.3.2

En cas d’erreur Local, **Détails** ouvre une fenêtre défilante avec **Copier** et
**Fermer**, dans le parcours invité comme dans le test opérateur. Le diagnostic
indique l’étape, le type d’erreur, le code de sortie, les versions Python/torch/
DirectML/diffusers/transformers et le GPU quand le worker les communique.
Une trace limitée aux fichiers, fonctions et numéros de ligne facilite le dépannage.
Le texte est conservé dans `diagnostic_ia.txt` dans les données locales de la session ; le prompt,
les chemins complets et les sorties brutes du processus n’y sont pas recopiés.
Copier ou Fermer ne déclenche aucun nouveau calcul ni aucune impression.

Le message **Cannot set version_counter for inference tensor** correspond à une
incompatibilité signalée pour DirectML et `torch.inference_mode()` : le moteur
utilise désormais **`torch.no_grad()`**, sans gradients et sans changement des
poids. Aucun réessai ni repli CPU/API automatique. Ce correctif reste à confirmer
sur la RX580 ; les tests automatisés n’exécutent pas l’inférence GPU réelle.
Source : https://github.com/microsoft/DirectML/issues/602

Après la mise à jour, relancer le logiciel et refaire un test manuel. Ce changement
de code ne demande pas de retélécharger le modèle ni de compiler le logiciel.

## Onglets et styles personnalisés

Les paramètres séparent **Général** (événement et dossier des photos),
**Caméra**, **Impression** (imprimante, copies et format),
**Templates** (cadre PNG et placement) et **Paramètres IA**. Dans **Paramètres IA**,
le sous-onglet **Moteur** donne accès aux deux moteurs, communs à tous les styles :

| Moteur | Paramètres et fonctionnement |
| --- | --- |
| **OpenAI — API** | Modèle, qualité et clé dans le coffre Windows ; Internet et facturation API |
| **Local — sur ce PC** | État du moteur RX580 et indication d’installation ; sans clé API, hors ligne après installation |

Les champs OpenAI sont masqués en Local. Changer de moteur conserve les réglages
OpenAI et le prompt Manga. **Enregistrer** conserve le moteur choisi ; **Annuler**
abandonne le changement. Gemini et Simulation restent compatibles dans les anciens
profils et les tests, sans apparaître dans ce sélecteur.

Dans **Paramètres IA → Moteur**, **Transformer automatiquement après la prise**
est décoché par défaut. L’invité voit la photo originale avant de lancer
la transformation. Cochez cette option pour lancer la transformation dès la
prise de vue. En mode manuel, l’invité peut **Reprendre la photo** avec le
même style ou **Valider et transformer** pour poursuivre vers le résultat et
l’impression. Une photo reprise ou laissée sans validation n’est pas ajoutée
à la galerie.

MySelfieAI livre **Manga**, **GTA 6**, **Voguebooth** et **Bal royal — Bridgerton** dans **Styles fixes**.
Leurs noms et prompts sont en lecture seule. Chaque style fixe peut être testé
depuis son sous-onglet.
Pour **Bal royal — Bridgerton**, utilise une prise horizontale et un cadre
d’impression paysage 15 × 10 cm pour conserver l’orientation du rendu.

Dans **Styles personnels**, **+ Ajouter un groupe** crée un nouveau groupe sur
cette borne. Dans le groupe choisi, **+ Ajouter un style** crée un style dont
le nom et le prompt sont modifiables. Chaque style personnel peut être testé
ou supprimé. **Enregistrer** mémorise les groupes et leurs styles.
Après une mise à jour, les anciens prompts personnalisés portant le nom d’un
style fixe sont conservés comme copies personnelles désactivées.

Dans chaque sous-onglet, **Pour les invités** permet d’activer ou de désactiver
le style. Après **Enregistrer**, seuls les styles activés apparaissent dans le
choix invité, à côté de **Classique**. Les essais opérateur restent disponibles
pour les styles désactivés. Si tous les styles sont désactivés, la borne utilise
le mode classique.
La liste défile lorsque nécessaire. Chaque bouton applique uniquement son prompt,
y compris lors d’un nouvel essai après une erreur. Les tests de styles utilisent
les réglages saisis, sans nécessiter un enregistrement préalable.
Le recadrage reste sans onglet ni commandes supplémentaires.

## Lanceurs Windows

Tous les fichiers `.cmd` sont regroupés dans **`windows/`** :

| Fichier | Utilisation |
| --- | --- |
| `windows/Installer_depuis_GitHub.cmd` | Première installation GitHub |
| `windows/Installer_et_lancer.cmd` | Installer les dépendances et créer les raccourcis |
| `windows/Lancer.cmd` | Lancer le code Python |
| `windows/Configurer.cmd` | Ouvrir directement l'assistant de préparation |
| `windows/Demarrer.ps1` | Démarrage discret et réparation des dépendances via le raccourci bureau |
| `windows/Mettre_a_jour.cmd` | Mettre à jour sans compilation |
| `windows/Construire_exe.cmd` | Compiler plus tard, sur Windows |
| `windows/Installer_IA_locale.cmd` | Installer le moteur local optionnel RX 580 |
| `windows/Preparer_local.cmd` | Préparation interne du dossier local |
| `windows/Preparer_Python.cmd` | Détection interne de Python et installation par winget si nécessaire |
| `windows/Aide_materiel.cmd` | Ouvrir les sites SDK Canon et pilote DNP DS620 |

La racine du projet reste le dossier de travail. Après cette mise à jour, lancer
MySelfieAI une fois : les anciens raccourcis détenus par l'application sont adaptés
en arrière-plan (mise à jour à la racine et lancement direct par pythonw).
Un raccourci personnalisé n’est pas modifié.
En cas de souci, lancer `windows/Installer_et_lancer.cmd` pour recréer les raccourcis.

## Prompt français et dimensions conservées — version 0.2.5

Le prompt par défaut reprend exactement le texte fourni :

> Transforme cette photo en une illustration d'animation japonaise des années 1990, style aquarelle douce, couleurs pastel, traits dessinés à la main, lumière naturelle chaleureuse et atmosphère onirique. Garde la composition et les poses d'origine.

Le précédent prompt par défaut est remplacé au chargement des anciens réglages ;
les textes personnalisés et les styles déjà enregistrés restent conservés.
Chaque style possède un seul prompt, modifiable et envoyé tel quel.
Ce changement ne garantit pas l’acceptation d’une demande par la modération.

**Aucun recadrage logiciel :** `manga.jpg` garde la largeur et la hauteur de
la photo dans **Originals** après correction de l’orientation EXIF. La résolution native de
génération dépend du modèle ; son résultat est ajusté sans étirement ni découpe,
avec des marges blanches si les proportions diffèrent. La taille demandée à
OpenAI suit au plus près le ratio d’origine dans les limites documentées.

Sans cadre, le JPEG dans **Prints** est réduit si nécessaire à la taille du papier à
300 dpi, en conservant ses proportions. Avec un cadre importé,
la composition d’impression utilise le format papier choisi et remplit la zone photo
par défaut avec un recadrage centré au besoin. Le pilote adapte le résultat au papier
10 × 15 cm. Les marges matérielles restent à vérifier sur la DNP.

Le diagnostic de modération indique l’étape (entrée ou résultat) et les catégories
publiques quand OpenAI les fournit. La cause exacte peut rester inconnue. Aucun
appel automatique ni changement de filtre n’est effectué après un refus.


## Modèle OpenAI actualisé — version 0.2.3

OpenAI a arrêté `gpt-image-1.5` et son snapshot `gpt-image-1.5-2025-12-16` le
1er décembre 2026. Le modèle proposé est désormais **`gpt-image-2.6-sunburst`**,
successeur indiqué dans la documentation officielle :
https://developers.openai.com/api/docs/models/gpt-image-1.5

Les anciens réglages utilisant ces deux identifiants sont adaptés au chargement ;
le nouveau modèle sera inscrit dans le fichier de réglages au prochain Enregistrer.
Les autres modèles choisis manuellement sont conservés. Le connecteur utilise le
nouvel identifiant et omet `input_fidelity`, réservé à l’ancienne génération.
La clé, les styles, la qualité, la caméra et l’imprimante sont conservés. Aucun
appel API n’est lancé par la mise à jour ni par la migration des réglages.

## Diagnostiquer un refus OpenAI — version 0.2.2

En cas d’erreur API, **Détails → Copier** fournit le statut HTTP, le code d’erreur,
le paramètre refusé, le modèle et la référence de requête lorsqu’ils sont disponibles.
Le logiciel distingue notamment crédit/plafond API, vérification de l’organisation,
modèle, image et paramètre refusés. Un motif non reconnu est signalé sans supposer
une cause. Le diagnostic reste accessible dans l’essai IA des paramètres et est
enregistré dans `diagnostic_ia.txt` dans les données locales de la session.
Le corps HTTP brut, la clé, la photo et le prompt ne sont pas inclus. Aucun nouvel
appel n’est déclenché par Détails ou Copier ; Réessayer reste une action manuelle.
Un refus antérieur à cette version ne peut pas être reconstitué : faire un nouvel
essai explicite après la mise à jour pour obtenir le diagnostic.

## Interface tactile — version 0.2.1

Accueil avec un seul bouton **Commencer** au centre. Choix **Classique / Manga**
en grands boutons, compte à rebours superposé à la photo,
puis grands boutons **Imprimer / Terminer** sous le résultat. Les slogans,
paragraphes, indicateurs techniques et étapes ont été retirés des écrans invités.
Le bouton Commencer mesure 540 × 150 pixels logiques ; les actions de capture et
de résultat ont une hauteur de 100 pixels. La disposition est vérifiée à 900 × 650.
Le mode test et le manga simulé restent signalés brièvement ; les erreurs restent
visibles. Les détails de caméra, IA et imprimante sont dans **⚙ Paramètres**.
Les trois onglets techniques sont suivis des onglets de styles ; le champ clé
comporte **Coller** et **Afficher / Masquer**. La clé saisie ici est prioritaire.

![Accueil de l’application Qt](exemples/apercu_accueil.png)

Les aperçus du [choix du portrait](exemples/apercu_choix.png), du
[résultat de simulation](exemples/apercu_resultat.png), des
[paramètres IA](exemples/apercu_parametres.png), du
[mode local](exemples/apercu_ia_locale.png), du
[prompt Manga](exemples/apercu_style_manga.png) et de
[l’essai IA](exemples/apercu_test_ia.png) proviennent des vraies fenêtres Qt.

## Préparer un événement

Dans **Paramètres → Général**, créer ou sélectionner un événement, puis vérifier
son **Dossier parent**. L’application crée un dossier au nom de l’événement avec
**Originals** et **Prints**. Un nouvel événement commence sans cadre.
Le bouton **Configurer le template** ouvre **Templates**,
où l’on choisit le PNG et règle le placement de la photo. Le format et
l’orientation choisis dans **Impression** sont mémorisés avec l’événement.
**Enregistrer** applique la sélection aux prochaines prises. Le premier
événement reprend les réglages existants et utilise un sous-dossier à son nom.
Les sessions précédentes restent dans leurs dossiers.
Retirer un événement de la liste conserve ses fichiers sur le disque.

L’**Image d’accueil** accepte un PNG, un JPEG ou un WebP. Elle est affichée
sans recadrage et s’enregistre avec l’événement. Le logo MySelfieBooth
apparaît avec le visuel d’accueil par défaut. Effacer le champ rétablit ce
visuel. Pour lancer une session, appuyer sur **Commencer**.

## Mises à jour sans recompilation

Le code est disponible sur https://github.com/stephanefly/photoboothIA.
Utiliser **windows/Installer_depuis_GitHub.cmd**
une seule fois, puis le raccourci **Mettre a jour MySelfieAI** pour chaque évolution.
Le dépôt se trouve dans `%USERPROFILE%\PycharmProjects\photoboothIA`, avec son
environnement `.venv` local. Dans PyCharm, ouvrir ce dossier et choisir l’interpréteur
`.venv\Scripts\python.exe` ; le fichier à lancer est `main.py`.
Le raccourci MySelfieAI lance directement le code Python ; aucun `.exe` à reconstruire.
Voir **GITHUB.md** pour l’installation, la connexion au dépôt privé et la conservation des données.

## Clé API depuis l’interface

Dans **⚙ → Paramètres IA**, coller la clé OpenAI puis **Enregistrer**.
Elle est conservée dans le coffre Windows, hors du code et de `settings.json`.
Laisser le champ vide conserve la clé existante. Aucun YAML n’est nécessaire,
créé au lancement ou affiché dans les paramètres.

Le test d’un style utilise d’abord la clé actuellement saisie, même avant
enregistrement. Pour les sessions enregistrées, priorité : **coffre Windows →
variables d’environnement → ancien YAML**. Un ancien `config.yaml` reste lisible
en dernier recours pour préserver les installations précédentes ; il n’écrase
plus la clé de l’interface et reste exclu de Git et des archives source.

## Tester directement la transformation IA — version 0.1.7

1. Mettre à jour le logiciel, puis ouvrir **Paramètres → Paramètres IA**.
2. Renseigner la clé OpenAI, le modèle et la qualité.
3. Ouvrir **Manga** (ou un autre style), puis **Tester sur une photo**.
4. Choisir une photo JPG/PNG puis cliquer sur **Lancer la transformation**.

L’essai utilise le véritable connecteur d’édition d’image, avec les paramètres et
le prompt actuellement affiché dans les réglages. Le résultat apparaît à côté de
l’original, sans cadre d’impression et aux mêmes dimensions en pixels, en tenant
compte de l’orientation de la photo. **Ouvrir les fichiers** affiche le dossier
de l’essai, sous **Essais IA** dans le dossier de l’événement.
La photo n’est envoyée qu’au clic sur Transformer. Chaque clic accepté lance une
génération API facturable ; aucun nouvel essai automatique ni aucune impression
ne sont lancés, même si l’impression automatique est activée pour le parcours invité.
Les doubles appuis sont bloqués pendant le traitement. En cas d’erreur API,
l’original est conservé et le message est affiché dans cette fenêtre.

L’essai opérateur ne modifie pas les réglages tant que tu ne cliques pas sur
Enregistrer dans la fenêtre principale des paramètres. Il n’impose ni caméra
ni configuration de capture pour cette première génération.

## Tester sur ton PC Windows

1. Décompresser entièrement l’archive sur le PC ou le NAS.
   Ne pas lancer depuis l’intérieur du ZIP.
2. Double-cliquer sur **windows/Installer_et_lancer.cmd**. Il réutilise Python
   3.12 64 bits ou tente de l'installer avec le gestionnaire Windows `winget`.
   Si cette étape échoue, installer Python depuis https://www.python.org/downloads/windows/
   avec le lanceur `py`, puis relancer le script. Internet est nécessaire pour
   Python et les dépendances lors de cette première installation.
3. L’application s’ouvre et un raccourci **MySelfieAI** est créé sur le bureau.
   Avec l’installation ZIP, le logiciel et son environnement Python sont copiés/installés
   dans `%LOCALAPPDATA%\MySelfieAI\application`. Avec Git, ils restent dans le dépôt
   `%USERPROFILE%\PycharmProjects\photoboothIA`. Le raccourci pointe vers la copie active,
   et fonctionne même si le NAS est ensuite déconnecté (hors fichiers photos que tu
   choisis explicitement d’enregistrer sur le NAS).
4. L'assistant propose le matériel détecté. Pour tester sans matériel, cliquer
   **Garder mes réglages**, puis **Commencer**, classique ou manga et prendre une photo.
   Les réglages initiaux utilisent une illustration locale. La photo est enregistrée
   dans le dossier de l’événement. L’impression est une action séparée.

Le raccourci lance une application de bureau Python/Qt, sans navigateur.
En haut à droite, la maison ouvre l’**Accueil** et la roue dentée les
**Paramètres**. La barre horizontale **Réduire** place l’application dans la
barre des tâches sans l’arrêter. L’icône **Fenêtre** permet de basculer entre
le plein écran et une fenêtre redimensionnable.
Ces deux commandes restent disponibles pendant un traitement photo ou IA.
**F11** fait aussi basculer l’affichage. La croix **Quitter** ferme l’application
après confirmation. Si un traitement ou un envoi à l’imprimante
est en cours, il se termine avant la fermeture ; aucune nouvelle impression automatique
n’est lancée ensuite. Un compte à rebours peut être annulé pour quitter.
**Alt+F4** fonctionne aussi lorsque aucune opération n’est en cours.
`windows/Lancer.cmd` permet également de relancer l’application.
En cas d’erreur au démarrage, lancer depuis un terminal dans le dossier local :
`.venv\Scripts\python.exe main.py --windowed` pour afficher l’erreur.

### Lancement depuis un NAS : correctif 0.1.1

Les lanceurs utilisent `windows/Preparer_local.cmd` pour préparer la copie locale
avant de créer `.venv`. Ils s’arrêtent si la copie ou le changement de dossier échoue.
Ils ne créent rien dans `C:\Windows` et ne demandent pas de droits administrateur.
Un avertissement UNC peut encore s’afficher à l’ouverture initiale de CMD depuis
le NAS ; la copie utilise des chemins explicites puis le travail se fait en local.
Seuls le code, les scripts, les dépendances décrites et les exemples sont copiés :
les environnements Python et les sessions/photos existantes ne sont pas transférés.
La copie est additive, sans suppression de fichiers à destination. Lors d’une mise à
jour, fermer l’application avant de relancer l’installation.

Avec l’ancienne archive, la solution immédiate est de copier le dossier complet sur
le Bureau Windows puis de lancer `windows/Installer_et_lancer.cmd` depuis cette copie locale.

## Parcours et paramètres

### Premier test avec OpenAI

| Onglet | Paramètre | Valeur pour commencer |
| --- | --- | --- |
| Caméra | Source | Simulation, puis importer une vraie photo JPG/PNG ; ou Webcam USB, index 0 |
| Caméra | Mode | L’invité choisit |
| Caméra | Compte à rebours | 3 secondes |
| Paramètres IA | Moteur | OpenAI — API |
| Paramètres IA | Modèle OpenAI | gpt-image-2.6-sunburst |
| Paramètres IA | Clé API | Ta clé OpenAI, à saisir ici uniquement |
| Paramètres IA | Qualité | Standard |
| Manga | Prompt | Animation japonaise / aquarelle, prérempli et modifiable |
| Templates | Cadre PNG | Laisser vide pour le premier essai |
| Impression | Imprimante | DNP DS620, si un tirage est souhaité |
| Impression | Impression automatique | Désactivée pour le premier essai |

Enregistrer, puis **Commencer → Manga → Prendre la photo**.
Avec OpenAI sélectionné, une capture simulée depuis une photo importée produit
une vraie génération API : le fournisseur peut donc la facturer.
Pour imprimer sur papier ensuite, sélectionner la file DNP DS620 dans **Impression**.

La roue dentée ouvre les paramètres opérateur. **Paramètres IA** regroupe le
sous-onglet **Moteur** et les sous-onglets des styles.
Elle est disponible à l’accueil et sur le résultat. Pendant la capture et le traitement,
les changements de réglages sont désactivés.

| Réglage | Fonctionnement |
| --- | --- |
| Simulation | Photo importée ou illustration fournie ; aucun appareil requis |
| Webcam USB | Aperçu et capture via OpenCV ; essayer les index 0, 1, 2… |
| Canon EOS | Détection et pilotage selon les possibilités du SDK ; validation matérielle par modèle |
| IA simulation (ancien profil / tests) | Filtre local de démonstration ; **ce n’est pas du manga généré par IA** |
| IA OpenAI | Transformation réelle par l’API Images avec ta clé OpenAI |
| IA Gemini (ancien profil) | Connecteur conservé, absent du panneau de configuration courant |
| Classique / manga / choix | Limiter le parcours ou laisser l’invité choisir |
| Impression automatique | Envoie le résultat final après capture ou après génération IA |
| DNP DS620 | Sélectionne une file Windows dont le pilote correspond à la DS620 |

Le compte à rebours et le délai de retour sont réglables. Le retour à l’accueil
intervient après l’affichage du résultat, et se suspend pendant l’impression ou les
paramètres. Un incident d’impression reste affiché pour intervention opérateur.

### Importer un cadre

Si le PNG possède une seule ouverture rectangulaire transparente, la photo est centrée
dans cette ouverture. Si la scène est couchée dès l’aperçu Canon, sélectionner
**Paramètres → Caméra → Rotation du Canon**. La rotation s’applique à l’aperçu et au
résultat. Le JPEG original reste disponible dans le dossier de session.

Un cadre PNG avec plusieurs cases transparentes rectangulaires séparées
déclenche une série de prises en placement automatique. Après le premier appui,
la borne enchaîne les comptes à rebours et prend une photo par case, de gauche à
droite et de haut en bas. La série s’affiche ensuite en entier. L’invité peut
reprendre chaque photo séparément, autant de fois que souhaité, puis valider
le tirage. En mode IA, la validation de la série applique le style choisi à
chaque prise avant de produire le tirage.

Dans **Paramètres → Templates → Régler la zone photo**, tracer le rectangle dans
l’aperçu. Glisser le rectangle pour le déplacer et tirer un coin pour le redimensionner.
Essayer le placement avec une photo locale. **Remplir avec recadrage** est activé
par défaut. Décocher cette option pour conserver la photo entière. Cliquer sur **Appliquer**, puis
**Enregistrer**. Le placement est retrouvé quand le même PNG est sélectionné à nouveau.

- Créer le cadre dans Canva, Photoshop ou un autre outil et l’exporter en **PNG transparent**.
- Format paysage **3:2**, idéalement 1772 × 1181 pixels ; portrait **2:3**,
  idéalement 1181 × 1772 pixels (100 × 150 mm à 300 dpi).
- Un cadre non transparent ou de mauvaises proportions est refusé pour éviter
  de masquer la photo ou de déformer les textes.
- Importer le PNG dans **Templates** et choisir le format dans **Impression**.
- Cliquer sur **Aperçu du cadre**, puis enregistrer.
- Les cadres importés sont copiés dans les données locales de l’application.
- Effacer le chemin du cadre pour imprimer sans cadre. Aucun éditeur n’est intégré.

Le dossier `exemples` contient deux cadres de test et les aperçus réels de l’interface.
Le cadre est ajouté **après** l’IA ; ses textes et logos ne sont jamais envoyés au modèle.

### Activer le manga avec OpenAI

1. Fermer l’application, extraire la nouvelle archive, puis relancer
   `windows/Installer_et_lancer.cmd` pour mettre à jour la copie locale.
2. Ouvrir **⚙ → Paramètres IA**.
3. Saisir ta **clé API OpenAI** et enregistrer. Si tu disposes déjà d’une clé API
   avec les accès et le crédit nécessaires, tu peux la réutiliser. Ne pas la partager
   dans une conversation ni la placer dans le code. L’abonnement ChatGPT et la
   facturation API sont distincts : https://help.openai.com/en/articles/9039756
4. Le modèle proposé est **`gpt-image-2.6-sunburst`**, avec qualité Standard (`medium`).
   L’identifiant est modifiable si les modèles accessibles à ton projet évoluent.
   Les choix de qualité sont basse, standard et haute ; le coût et le délai varient.
5. Pour tester sans webcam : onglet **Caméra**, source **Simulation**, importer
   une vraie photo (JPG/PNG), puis **Commencer → Manga**. Avec OpenAI configuré,
   la capture est simulée mais la transformation est une **vraie génération API**.

Le connecteur transmet la photo et le prompt à `POST https://api.openai.com/v1/images/edits`
en multipart, puis lit l’image `b64_json` renvoyée par le service. Une seule image
est demandée. Le prompt demande de conserver les traits de chaque personne ; la
ressemblance doit être évaluée sur tes photos. `input_fidelity` n’est pas envoyé
avec cette génération de modèles.
L’original est enregistré avant l’appel et le cadre est ajouté après la génération.
Il n’y a aucun nouvel appel automatique après une erreur ou un délai dépassé.

La clé saisie dans l’interface est conservée dans le coffre Windows sous le fournisseur `openai`, séparément
des anciennes clés Gemini. Sans clé enregistrée dans le coffre, le développement
peut utiliser `MYSELFIEAI_OPENAI_KEY`, puis `OPENAI_API_KEY`.
Aucune clé réelle n’est incluse dans le dépôt ou l’archive.

Documentation de l’API vérifiée :
https://developers.openai.com/api/reference/resources/images/methods/edit

### Compatibilité des anciens profils

Les connecteurs Gemini et Simulation restent présents, avec leurs réglages
et leurs tests. Les clés des fournisseurs restent isolées ; le mode classique
fonctionne sans clé. Le panneau **Paramètres IA** propose OpenAI et Local.
Enregistrer conserve le moteur sélectionné ; Annuler conserve le profil chargé.
Si le coffre Windows échoue, l’application signale l’erreur sans écrire la clé
dans un fichier en clair.

### Canon EOS

`myselfieai/canon.py` expose `read()`, `capture()` et `close()` via le SDK Canon
officiel. Toute la session s’exécute dans le thread caméra, avec transfert du
JPEG, événements EDSDK et libération des références. Le live view n’est jamais
utilisé comme photo finale. Une absence de SDK, de boîtier ou de photo génère
une erreur explicite, sans image de remplacement ni redéclenchement automatique.
Préparation des DLL, USB, objectif et tests matériels : [MATERIEL.md](MATERIEL.md).

### DNP / imprimante Windows

Installer le pilote Windows du modèle DNP, puis choisir l’imprimante et le papier
10 × 15 cm / 4 × 6 pouces dans ses préférences. Cliquer **Actualiser les imprimantes**
si elle vient d’être installée. Sur l’écran du résultat, **Imprimer** ouvre le
choix de 1 à 5 copies. Confirmer pour envoyer le tirage. **Copies par défaut**
initialise le choix et fixe la quantité en impression automatique.
Cocher **Imprimer aussi l’original avec le résultat IA** pour envoyer deux tirages séparés,
avec le même cadre et le même nombre de copies pour chaque version.
**Tester l’impression**
utilise une illustration de test ; avec une imprimante réelle, cela consomme du papier.

L’application compose un JPEG à 300 dpi et transmet le travail au pilote via Qt/Windows.
Quand une seule DS620 est disponible, elle est utilisée automatiquement pour le 10 × 15.
Avec plusieurs files, choisir la DS620 voulue. Le format bandes avec coupe 2 pouces
demande toujours de sélectionner la file dédiée.
Elle choisit un format 100 × 150 mm ou un format 4 × 6 compatible exposé par le pilote.
Le profil **DNP DS620** privilégie le 101,6 × 152,4 mm déclaré par le pilote et
refuse l’envoi si aucun papier photo compatible n’est proposé. Les préférences
Windows conservent les réglages de finition et de couleur.
Le comportement sans marges dépend du pilote et doit être vérifié physiquement.

Les doubles appuis sont bloqués pendant l’envoi, puis le bouton est désactivé après
succès. « Travail envoyé » signifie que le pilote a accepté le travail, **pas** que le
papier est effectivement sorti. Une panne ultérieure n’est pas forcément remontée
par Windows. En cas d’échec ou d’incertitude, vérifier la file avant de réessayer pour
éviter une copie supplémentaire. La composition reste accessible pour une réimpression
manuelle depuis Windows, même après redémarrage de l’application.

Sur l’accueil, **Galerie** permet de parcourir les prises de vue par événement
ou d’afficher **Tous les événements**, avec les anciennes sessions encore sur
le disque. La galerie affiche l’original et le tirage quand ces fichiers sont
disponibles. **Réimprimer** ouvre le choix des copies et envoie le JPEG déjà composé
à la DNP DS620, sans relancer l’IA ni appliquer à nouveau le template. Les anciens
tirages proposent de vérifier le format et l’orientation avant l’envoi.

## Fichiers et journaux

Par défaut, données dans `%LOCALAPPDATA%\MySelfieAI` :

- `settings.json` : réglages, sans clé API ; écriture via remplacement atomique.
- `assets` : cadres et images de simulation importés.
- `myselfieai.log` : journal tournant (1 Mo × 3 fichiers au maximum).
- `tests` : compositions et PDF des tests opérateur.
- `photos` ou dossier parent choisi : un dossier par événement avec `Originals` et `Prints`.
- `sessions` : les fichiers de travail `manga.jpg`, de diagnostic et les reçus `impression.json`.

Pour chaque prise, **Originals** contient le JPEG envoyé par le Canon. **Prints**
contient la composition JPEG destinée au tirage DNP, avec le même nom horodaté
que l’original.
L’original est enregistré avant l’appel API.
L’IA en ligne reçoit un JPEG de 1 280 px maximum sur le côté le plus long.
OpenAI renvoie un JPEG. Le moteur local traite un PNG temporaire à la résolution de calcul choisie.
Les journaux ne contiennent ni clé, ni requête API, ni contenu des photos.

## Construire une version .exe

Sur **Windows 11 avec Python 3.12 64 bits**, double-cliquer sur **windows/Construire_exe.cmd**.
Le script prépare la copie locale, installe les dépendances de développement puis lance PyInstaller.
Il crée `dist\MySelfieAI\MySelfieAI.exe` dans la copie locale sous
`%LOCALAPPDATA%\MySelfieAI\application` et remplace le raccourci du bureau pour le lancer.
**Distribuer tout le dossier `dist\MySelfieAI`**, pas seulement le `.exe`.
Python n’est plus requis sur les autres PC recevant ce dossier complet.

L’installation Windows vérifie au démarrage les versions publiques MySelfieAI
sur GitHub. Si une version plus récente est disponible, **Mettre à jour**
télécharge le paquet, contrôle son empreinte et redémarre la borne. **Plus tard**
permet de poursuivre la session normalement. L’installation réutilise le SDK
Canon déjà présent et les données de l’utilisateur.

Pour les versions destinées aux bornes, construire le paquet avec
`windows/Construire_installateur.py --mise-a-jour-publique`. Publier le fichier
`MySelfieAI-Mise-a-jour-<version>-Windows-x64.exe` dans une Release publique
avec la balise `booth-v<version>`. Les brouillons et les préversions GitHub
ne sont pas proposés sur les bornes.
La construction doit se faire sous Windows. Aucun `.exe` Windows n’est fourni dans
cette archive : il ne peut pas être compilé/validé nativement dans l’environnement Linux
utilisé ici. Le script est livré, mais sa réussite sous Windows reste à vérifier.

## Tests et structure

Installer `requirements-dev.txt`, puis lancer `python -m pytest -q`.
Sous Linux sans écran : `QT_QPA_PLATFORM=offscreen python -m pytest -q`.
`tools/make_demo.py` génère les aperçus Qt et un PDF de démonstration.
Voir **VERIFICATION.md** pour les résultats réellement obtenus et les limites matérielles.

| Module | Rôle |
| --- | --- |
| `app.py` | Parcours invité, états et tâches en arrière-plan |
| `settings_ui.py` | Paramètres opérateur |
| `camera.py` | Sources caméra et thread d’acquisition |
| `ai.py` | Connecteurs OpenAI, Gemini et simulation |
| `canon.py` | Liaison ctypes EDSDK Canon EOS ; DLL fournies séparément |
| `images.py` | Conservation des dimensions, simulation et superposition du cadre |
| `printing.py` | Pilote Windows/Qt et PDF |
| `workflow.py` | Sauvegarde des sessions et traitement |
| `config.py` | Réglages persistants et coffre à secrets |

Ce logiciel reste un prototype : valider ton matériel, la génération réelle et les
impressions avant de l’utiliser pendant une prestation client.


## Transformation locale Radeon RX 580

Lancer **windows/Installer_IA_locale.cmd**, puis choisir **Paramètres IA →
Moteur → Local — sur ce PC** et **Enregistrer**. Le profil utilise
`ai_provider="local"`. Aucun contrôle de clé API en Local. Le test d’un style
utilise le moteur choisi, même avant enregistrement ; une installation absente
est signalée sans appel API ni téléchargement implicite.
L’installateur réutilise en priorité le Python compatible de `.venv`, sinon
détecte Python 3.12, 3.11 ou 3.10 en 64 bits via `py`.
Le modèle est téléchargé une seule fois ; les portraits sont ensuite traités sur le PC, sans clé API.
Le même moteur est utilisé par le test sur photo, le mode manga de la borne et l'impression.
Le prompt Manga initial reprend le texte fourni (animation japonaise des années 1990).
Chaque onglet de style transmet son propre prompt au moteur local.
Le résultat manga conserve les dimensions du portrait ; le calcul est fait à 512 px puis agrandi.
Voir [installation et limites du moteur local](local_manga/README.md).

Validation : raccordement et contrats couverts par des tests avec moteur simulé ;
inférence réelle Windows/RX580 à vérifier sur la borne avant une prestation.
