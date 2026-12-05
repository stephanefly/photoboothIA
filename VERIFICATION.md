# Vérification du prototype 0.5.0

## Préparation et lancement assistés — 0.5.0

Assistant réel au premier lancement, réouverture depuis les paramètres ou
`windows/Configurer.cmd`, recherche bornée des DLL, détection USB Windows en
lecture seule, files DS620 avec papier déclaré compatible, import de ZIP/dossier
Canon avec contrôle d'architecture. Détection sans capture, impression ou appel IA.
Les propositions ne sont appliquées qu'au clic ; styles, clés, copies, impression
automatique et dossiers existants restent conservés. L'annulation des paramètres
ne sauvegarde pas les nouvelles préférences ; une installation système explicitement
demandée reste une action distincte.

Tests ajoutés : 19 tests de préparation matériel et 7 tests Qt de l'assistant.
ZIP Canon x86/x64, dépendances, ambiguïtés, chemins invalides, installations
précédentes conservées ; détection sans exécution du SDK ; DNP changé/refusé,
annulation UAC, délai, indicateurs DPInst et absence de reprise automatique ;
détection avant application, import réussi/échoué, sauvegarde initiale et annulation.
L'interface réelle est capturée à 900 × 650 dans `exemples/apercu_installation.png`.

Le paquet DNP a été **réellement téléchargé depuis son lien officiel**, son SHA-256
contrôlé et son contenu extrait avec le code livré. Le Readme et le lanceur du
fabricant ont été inspectés ; aucun exécutable du paquet n'a été lancé. Le hash
exact et le nom du paquet figurent dans MATERIEL.md. L'assistant appelle le DPInst
du constructeur, attend sa fin et conserve la confirmation administrateur Windows.
Il ne redémarre pas Windows et ne confond pas fin de l'installateur et sortie papier.

Le lancement vérifie les imports, ouvre la réparation si nécessaire et tente
Python 3.12 x64 via winget en l'absence de Python compatible. Aucun environnement
existant n'est supprimé. Sept corps de scripts PowerShell (fichier et commandes
embarquées) ont été analysés sans erreur par le parseur **PowerShell 7.4.6 Linux**
officiel. Ce contrôle syntaxique ne valide pas leur exécution Windows PowerShell
5.1, CMD, winget, COM, UAC, raccourcis ou installateur pilote. Ces actions restent
à tester sur le PC, ainsi que le Canon 550D et l'impression physique DS620.

Les anciennes fonctions Canon, styles, Local/OpenAI, absence de recadrage,
compteur, conservation de l'original et arrêt de l'impression après échec
restent couvertes par la suite complète. Aucun EXE compilé pour cette mise à jour.

## Canon EOS 550D et DNP DS620 — 0.4.0

Le connecteur Canon remplace le stub par une liaison ctypes EDSDK : types à
taille fixe, pointeurs natifs, contrôle d’architecture PE, initialisation COM
STA et SDK sur le thread caméra, sélection du 550D/T2i/Kiss X4, session unique,
live view, commande de déclenchement et transfert JPEG par callback. Les erreurs
du callback sont propagées sans traverser l’ABI C. Le déclencheur est relâché,
les transferts RAW sont annulés, les propriétés SaveTo/EVF sont restaurées et
les références libérées. Le test opérateur effectue uniquement un aperçu.

Source de conception : référence Canon EDSDK 13.20.11, sections sessions,
événements, streams, types et exemples. Aucune DLL Canon n’est présente ici.
Le fake SDK teste des échanges Python conformes à ces signatures, mais ne valide
pas le chargement natif Windows, le comportement réel de ses DLL ou le firmware.
Les listes Canon de contrôle caméra et de RAW sont distinguées dans MATERIEL.md.

Le profil DS620 sélectionne un format 4 × 6 exposé par le pilote, refuse un
pilote sans papier compatible, vérifie les erreurs connues de la file, demande
300 dpi et une copie au pilote puis gère les copies dans l’application. Les
tests simulent le pilote et le peintre ; le PDF utilise Qt réellement. Les
retours Qt ne prouvent pas la sortie papier, le ruban ou la connexion USB.

Vérifications ajoutées : captures JPEG distinctes du preview, boîtier absent ou
ambigu, connexion déjà réservée, RAW+JPEG, arrêt avant et pendant capture,
déconnexion de transfert, attentes bornées, restauration/libération, parcours
Canon de test jusqu’au PDF, aperçu opérateur sans déclencher, profil DS620,
formats du pilote, erreur avant envoi, copies, diagnostic et persistance des
réglages. Archive : SDK/DLL, pilotes/installateurs et artefacts exclus ; guide
matériel et lanceur d’aide inclus. Les scripts CMD restent vérifiés à la lecture.

Les liens fabricants sont accessibles dans les paramètres. Le SDK Canon et le
pilote DNP doivent être obtenus et installés sur le PC Windows. L’aide matérielle
ne les télécharge ni ne les installe automatiquement. Aucun pilote/DLL tiers
ou secret n’est ajouté au dépôt. Aucune génération IA, impression physique,
capture 550D ou compilation EXE réelle effectuée ici.

## Temps de traitement — 0.3.3

Compteur Qt mis à jour toutes les 100 ms avec une horloge monotone. Il démarre
quand la capture reçue lance son traitement et se fige à la réception du résultat,
y compris en cas d’échec. La durée reste visible sous la photo et n’inclut pas
le compte à rebours ni l’impression. Une reprise manuelle mesure une nouvelle
tentative ; Recommencer réinitialise l’affichage. Même composant dans l’essai
opérateur, avec remise à zéro lors de l’import d’une autre photo.

Tests avec horloge contrôlée et tâches Qt réelles : actualisation en attente,
figement, parcours classique et manga simulés, échec puis reprise mesurée
séparément, retour accueil et test opérateur. Les boutons et la durée restent
visibles à 900 × 650. Les valeurs de test ne constituent pas une mesure de
latence réelle de la RX580 ou d’OpenAI. L’objectif invité est de 5 à 7 secondes,
à évaluer lors des essais sur le PC.

## Détails Local et compatibilité DirectML — 0.3.2

Les erreurs locales fournissent maintenant `details` au même parcours que les
erreurs OpenAI : Détails côté invité et opérateur, copie et fichier
`diagnostic_ia.txt`. Fenêtre de lecture défilante et sélectionnable. Le worker
retourne étape, type, métadonnées des versions installées, GPU et huit cadres
de trace au maximum (nom de fichier, fonction, ligne ; sans code ni variables).
Le pont limite la réponse à 64 Ko et filtre prompt, chemins connus et clés de
forme sk- ; aucune reprise intégrale de stdout/stderr. Une dernière ligne stderr
filtrée peut préciser un arrêt sans réponse JSON. Les erreurs d’installation,
démarrage, timeout, réponse ou image invalide ont elles aussi un diagnostic.

L’erreur transmise par la capture correspond au signalement Microsoft DirectML
#602, qui rapporte également ce problème en version 0.2.5.dev240914 et propose
`no_grad` à la place d’`inference_mode`. Le moteur remplace ce contexte autour
de l’encodage et de la génération. Source primaire consultée :
https://github.com/microsoft/DirectML/issues/602

Un vrai sous-processus lance le worker avec un moteur de test en échec : trace et
métadonnées arrivent jusqu’à l’interface et au fichier, sans prompt ni chemin
privé. Détails est accessible dans les deux parcours ; garder l’original efface
le diagnostic courant et conserve l’historique sur disque. Un test du code de
transformation avec un faux module torch vérifie que l’encodage et le pipeline
passent sous no_grad et restituent les dimensions exactes. Aucun torch installé
dans l’environnement principal ; aucun poids chargé, aucune génération GPU.
Le comportement réel du correctif nécessite un nouvel essai sur la RX580.

## Choix OpenAI ou Local — 0.3.1

Paramètres IA propose exactement OpenAI et Local. Les champs OpenAI sont masqués
en Local et leurs valeurs sont conservées lors des bascules. La clé reste dans
le coffre, sans YAML à renseigner. Un brouillon de clé explicitement saisi est
enregistré sous OpenAI, même si Local est sélectionné à la fin ; un profil local
sans clé ne consulte pas le coffre et ne demande aucune clé.

Les tests vérifient le choix enregistré au redémarrage, l’annulation sans modifier
le profil, la conservation modèle/qualité/clé et les deux états du moteur local.
Le test de style local utilise les paramètres en cours, refuse un moteur absent
et ne lit aucune clé API. La transformation depuis le choix Local de l’opérateur
est exécutée par un sous-processus de test. L’inférence GPU réelle et les scripts
Windows restent à vérifier sur la borne ; aucun nouvel appel API réel effectué.

## Assemblage de la PR #1 et simplification OpenAI

La branche des styles reprend les correctifs de main `b22c341` (moteur local),
`9599a6e` (détection Python) et `4f6c2e7` (dimensions sans recadrage et lanceurs
Windows). Les conflits de README et de version ont été combinés ; version 0.3.0
conservée. Aucun module moteur local ni correctif de composition remplacé par
une ancienne version.

Lors de l’assemblage initial 0.3.0, les onglets fixes étaient **Caméra**,
**Impression**, **Paramètres IA** (OpenAI uniquement), suivis des styles dont
**Manga**. Aucun sélecteur Gemini/Local/Simulation ni bloc YAML dans le panneau.
Les connecteurs et profils historiques restent compatibles dans le moteur ;
Annuler conservait le profil, Enregistrer configurait OpenAI. La version 0.3.1
rétablit le choix Local selon la précision de l’opérateur, décrite ci-dessus.

Les tests vérifient ajout, renommage, suppression, refus du dernier style,
validation des noms/prompts, persistance et annulation. Le prompt personnalisé
historique devient Manga sans perte ; un dictionnaire de styles existant est
conservé. Le choix invité défile et `session_prompt` reste identique au réessai,
même si les réglages sont modifiés entre-temps. Un style peut être testé avec
les champs non enregistrés, indépendamment d’un autre brouillon incomplet.

La clé saisie est prioritaire pour le test et, après Enregistrer, dans le coffre.
Les tests utilisent un coffre simulé : pas de création de YAML, pas de secret
dans le JSON, conservation de la clé lorsque le champ reste vide, priorité sur
un ancien YAML invalide et sur l’environnement. Aucun YAML n’est créé au lancement.
L’ancien lecteur reste un dernier recours pour éviter une perte de compatibilité.

L’essai sur photo local et le parcours invité sur un second style jusqu’au PDF
passent avec un vrai sous-processus de test, sans torch ni GPU. Un timeout local
conserve l’original, ne réessaie pas et n’imprime pas, même avec l’option automatique
activée. Les réponses OpenAI et Gemini sont simulées. Les captures des deux
nouveaux onglets sont produites depuis Qt et inspectées. Ces résultats ne valident
ni l’inférence RX580, ni l’API réelle, ni l’exécution des scripts Windows.

## Rangement des lanceurs Windows

Les sept .cmd sont déplacés dans windows/, y compris l’installateur IA locale
ajouté simultanément sur main. Le helper calcule la racine depuis son
dossier sans changer vers un chemin UNC, la copie locale inclut windows/, et les
installateurs visent le nouveau chemin du lanceur de mise à jour. L’application
adapte l’ancien raccourci au premier redémarrage, en arrière-plan, uniquement si
sa cible correspond à l’ancien fichier attendu. Tests avec processus PowerShell
simulé : chemin transmis comme donnée d’environnement, désactivation hors Windows
et timeout sans blocage du démarrage. L’archive est contrôlée avec les nouveaux
chemins et les fins de ligne CMD Windows. L’exécution native de CMD/Robocopy et
la modification réelle d’un .lnk sur Windows restent à confirmer sur le PC.

## Prompt fourni, suppression du recadrage et dimensions — 0.2.5

Prompt français fourni par l’utilisateur repris exactement, sans suffixe. Migration
du seul ancien défaut, sans écrasement des textes personnalisés. Les anciens points
crop_x/crop_y sont ignorés et disparaissent au prochain enregistrement.
Le moteur remplace ImageOps.fit par une adaptation entière sans découpe ni étirement.
Sans cadre, la composition garde les dimensions d’entrée. L’image transformée est
normalisée aux dimensions de l’original ; avec un cadre, la composition papier est
une sortie distincte, avec la photo entière et des marges si nécessaire.
Les dimensions demandées à OpenAI respectent le ratio source dans les limites
documentées (multiples de 16, ratio 1:3 à 3:1 et bornes de pixels). Tests sur formats
portrait, paysage, carré et extrêmes ; les limites du service et les dimensions des
fichiers sauvegardés sont vérifiées avec des réponses HTTP simulées. Les bords de
référence restent visibles, le modèle n’est pas réputé conserver la composition
parfaitement pour autant. Aucun résultat IA réel n’a été généré ici.
Le diagnostic lit aussi moderation_stage et quatre catégories publiques connues,
sans réponse brute et sans réessai. Un refus ne prouve pas que le nom de l’artiste
en était la cause ; la nouvelle formulation n’est pas une garantie d’acceptation.

Documentation : https://developers.openai.com/api/docs/guides/image-generation

## Prompt unique et retrait de l’onglet recadrage — 0.2.4

Un champ prompt unique remplace les trois presets. Défaut inspiré de Miyazaki avec
consignes de ressemblance, transmis exactement tel qu’édité aux connecteurs OpenAI
et Gemini ; aucun suffixe caché. Les anciens presets chargent ce nouveau défaut,
les futures modifications du champ sont conservées. Les sélecteurs de styles sont
retirés du parcours invité et de l’essai IA. Les paramètres ont trois onglets ;
cadre, format et aperçu rejoignent Impression / fichiers. Les anciens paramètres
de composition restent conservés dans le moteur, sans commandes de recadrage UI.
Tests : migration et sauvegarde du prompt, refus du texte vide, requêtes exactes,
un seul éditeur et trois onglets, parcours classique/manga simulé et PDF. Aperçus
Qt réels inspectés. Aucun rendu Miyazaki réel généré ici ; la qualité et la
ressemblance restent à évaluer avec la clé et les photos choisies sur le PC.

## Remplacement du modèle retiré — 0.2.3

Le diagnostic utilisateur indique HTTP 400 / invalid_value sur model avec
`gpt-image-1.5`. La page du modèle et la page des dépréciations OpenAI confirment
son arrêt le 1er décembre 2026 et recommandent GPT Image 2.6 Sunburst ou Flare.
Le défaut devient `gpt-image-2.6-sunburst`. Les réglages 1.5/snapshot sont migrés
en mémoire au chargement et enregistrés au prochain Enregistrer. Le connecteur
normalise aussi ces deux anciens identifiants et n’envoie plus input_fidelity.
Les tests vérifient le multipart réellement construit, l’absence de ce paramètre,
la migration et la conservation des autres modèles et choix opérateur. Aucun
appel supplémentaire, essai facturable ni accès au compte utilisateur n’a été
effectué ici. L’accès au nouveau modèle, le rendu et la latence restent à tester
avec la clé du PC utilisateur.

Sources officielles vérifiées le 5 décembre 2026 :
https://developers.openai.com/api/docs/models/gpt-image-1.5
https://developers.openai.com/api/docs/models/gpt-image-2.6-sunburst
https://developers.openai.com/api/docs/deprecations
https://developers.openai.com/api/reference/resources/images/methods/edit

## Diagnostic des refus OpenAI — 0.2.2

Le message générique HTTP 400 cachait la cause envoyée par OpenAI. Le connecteur
lit désormais une réponse d’erreur JSON limitée à 16 Ko pour classifier les causes
connues, puis expose seulement des métadonnées filtrées et une aide en français.
Le message HTTP brut n’est ni affiché ni sauvegardé : il peut reprendre des secrets
ou du contenu envoyé. Le bouton Détails permet de copier le diagnostic ; le retour
automatique est suspendu pendant sa lecture. Un fichier `diagnostic_ia.txt` conserve
le dernier échec de la session. Le diagnostic courant disparaît après reprise avec
l’original ou réussite d’un nouvel essai. Les tests simulent les réponses OpenAI,
y compris crédit, vérification, image, paramètre, corps malformé/surdimensionné et
contenu privé. Aucun appel réel ni réessai payant automatique n’a été effectué.
La capture utilisateur établit un HTTP 400, mais sa cause exacte reste inconnue
jusqu’au prochain essai sur son PC ; cette version ne prétend pas résoudre un
éventuel blocage de compte ou de facturation.

## Écrans invités épurés — 0.2.1

Accueil réduit à Commencer, boutons Classique / Manga centrés, liste de styles
agrandie, compte à rebours au centre de la photo et actions de résultat en dessous.
Suppression des slogans, étapes, panneaux d’informations et prévisualisation vide
de l’accueil. Les paramètres opérateur conservent les détails de configuration.
Le mode test, la simulation IA et les erreurs restent identifiés.
Captures des fenêtres Qt réelles contrôlées visuellement. Les tests à 900 × 650
vérifient le centrage, les grandes zones tactiles et l’absence de texte tronqué
dans les actions de résultat, y compris les trois boutons après un échec IA.

## Interface studio — 0.2.0

Nouvelle présentation Qt : accueil, cartes de sélection, étapes du parcours,
aperçus agrandis, panneau d’actions du résultat, paramètres et essai IA avant/après.
Captures produites depuis les widgets réels et contrôlées visuellement ; commandes
principales vérifiées à 900 × 650. L’accueil montre uniquement la configuration
et une éventuelle photo de test importée, sans ouvrir de caméra ni appeler l’API.
Les boutons Coller / Afficher utilisent une fausse clé et un faux presse-papiers
dans les tests ; aucune clé n’est enregistrée lors de cette vérification.
Le parcours classique et manga simulé avec impression PDF reste testé en entier.
Le rendu tactile, la mise à l’échelle DPI et les polices Windows restent à confirmer
sur le PC utilisateur. Le code se lance toujours en Python, sans compilation.

## Essai direct de transformation IA — 0.1.7

Fenêtre opérateur avant/après, accessible depuis les paramètres IA : choisir une
photo et un style, déclencher un appel explicite via le même moteur OpenAI que le
parcours invité, voir le résultat et ouvrir les fichiers sauvegardés. Les tests
vérifient l’absence d’appel à l’import, le blocage des doubles appuis, la conservation
de l’original, l’absence d’impression et de nouvel appel automatique après échec,
et l’utilisation de la clé YAML prioritaire et des prompts en cours d’édition.
Les réponses HTTP sont simulées dans ces tests : aucune clé réelle n’a été utilisée
et aucune génération réelle n’a été effectuée ici. Le premier essai réel doit être
lancé sur le PC avec sa clé et une photo choisie.

## Gestion de la fenêtre — 0.1.6

Ajout de deux boutons visibles : Réduire (barre des tâches) et Fenêtre/Plein écran
(redimensionnement libre en mode fenêtre). Les deux restent disponibles pendant
un traitement. Les tests Qt hors écran vérifient les changements d’état, le
redimensionnement et la poursuite d’une tâche de fond après réduction. L’affichage
natif dans la barre des tâches Windows reste à confirmer sur le poste utilisateur.

## Clé API YAML — 0.1.5

Lecture de `config.yaml` à côté du programme avec `yaml.safe_load`, clés séparées
par fournisseur, création d’un modèle vide sans écrasement, priorité sur les autres
sources de clé, et mise à jour de la disponibilité du mode manga après une édition
externe. Les erreurs ne montrent ni n’enregistrent d’extrait du fichier secret.
Le fichier réel est ignoré par Git et par le générateur d’archive ; seul le modèle
`config.yaml.example` sans clé est publié. Les tests emploient des clés fictives.
L’ouverture dans l’éditeur Windows associé reste à vérifier sur le poste utilisateur.

## Préparation GitHub — 0.1.4

Ajout d’une installation par clone et d’un raccourci de mise à jour sans compilation.
Le programme de mise à jour utilise Git en fast-forward uniquement, refuse les
changements locaux et vérifie la branche ainsi que le dépôt distant. Un verrou
commun empêche une mise à jour pendant l’utilisation de l’application.
Le clone Windows est prévu dans `%USERPROFILE%\PycharmProjects\photoboothIA`,
conformément à l’emplacement demandé ; cette création de dossier reste à effectuer sur le PC.
Les données utilisateur restent à l’extérieur du code, et la copie ZIP historique
n’est pas supprimée. La création effective du dépôt GitHub reste une étape externe ;
les tests locaux ne prouvent pas qu’il a été créé ou publié.

## Bouton Quitter — 0.1.3

Bouton permanent en haut à droite, avec confirmation. La fermeture attend la fin
des tâches actives sans bloquer la boucle Qt. Elle arrête un compte à rebours,
libère la caméra et empêche un nouvel envoi automatique à l’imprimante après
une demande de fermeture. Un original dont la capture arrive au même moment
est enregistré avant fermeture, sans nouvel appel IA.
Le guide inclut un tableau des réglages pour un premier essai OpenAI.

## Ajout OpenAI — 0.1.2

Ajout d’un connecteur d’édition d’image OpenAI, modèle proposé `gpt-image-1.5`,
avec photo source en multipart, prompt, qualité réglable et réponse image base64.
Les clés OpenAI et Gemini sont séparées dans le coffre. Les anciens réglages
Gemini restent compatibles ; un modèle OpenAI ne remplace pas le nom du modèle Gemini.
Le mode Simulation reste sélectionné par défaut pour éviter toute consommation
API avant la configuration volontaire de l’opérateur.

Les appels HTTP sont simulés dans les tests : aucune clé réelle n’a été utilisée
et aucune génération payante n’a été déclenchée ici. Il reste à tester la clé,
les accès au modèle, la ressemblance et la latence sur le PC de l’utilisateur.

## Correctif installation NAS — 0.1.1

Le journal Windows transmis par l’utilisateur a révélé que `cd /d` échouait sur
un chemin UNC ; le script continuait depuis `C:\Windows` et tentait d’y créer `.venv`.
Les lanceurs préparent désormais une copie locale dans
`%LOCALAPPDATA%\MySelfieAI\application` avant toute création d’environnement.
Un échec de copie/changement de dossier arrête le script. Les raccourcis utilisent
le chemin local persistant ; aucun lecteur réseau temporaire n’est nécessaire.
La copie Robocopy ne supprime pas de fichiers, exclut les environnements et les
sessions de test et vérifie les codes d’erreur (8 ou plus = échec).
Le message générique n’attribue plus tous les échecs à une absence de Python.
Ce correctif de scripts est contrôlé à la lecture ; l’exécution CMD/Robocopy sur
Windows et sur le NAS de l’utilisateur reste à valider. Les tests applicatifs ci-dessous
ne constituent pas une validation Windows de l’installateur.

## Résultats effectivement obtenus

Développement et exécution dans un environnement **Linux x86_64, Python 3.12.16**,
avec Qt en mode hors écran (`QT_QPA_PLATFORM=offscreen`). Aucun appareil ni
imprimante physique n’était connecté, aucune clé API payante n’a été utilisée.

Commande exécutée :

```sh
QT_QPA_PLATFORM=offscreen python -m pytest -q --junitxml=tests_results.xml
```

**200 tests réussis, aucun échec.** Un avertissement de dépréciation provient du
plugin `anyio` installé dans l’environnement de test, pas du photobooth.
Le fichier `tests_results.xml` contient le rapport machine.

| Vérification | Résultat et portée |
| --- | --- |
| Application Qt réelle | Fenêtres créées et actions déclenchées dans les tests ; captures PNG produites depuis les widgets réels |
| Présentation tactile | Accueil épuré, boutons centrés et agrandis à 900 × 650, libellés de résultat non tronqués après succès/échec IA, collage et affichage de clé sans sauvegarde implicite |
| Styles | Un prompt par onglet, ajout/renommage/suppression, au moins un style, noms uniques et prompts non vides, save/cancel ; choix invité défilant et prompt figé au réessai |
| Classique complet | Accueil → choix → aperçu simulé → compte à rebours → capture → composition → PDF |
| Manga simulation complet | Même parcours avec filtre local, clairement étiqueté sans IA |
| Cadres | Transparence, superposition au-dessus de la photo, rejet des PNG opaques ou du mauvais ratio |
| Aucun recadrage | Dimensions originales conservées sans cadre, bords visibles dans un cadre et marges sans déformation ; dimensions IA restaurées |
| Réglages | Enregistrement/relecture, zone hors page refusée, import local du cadre et prompts conservés |
| Sauvegarde | Dossiers uniques, original et résultat séparés, JPEG final à 300 dpi |
| Gemini | Requête REST et réponse image testées avec réponses HTTP simulées ; 400/403/404/429/503 et absence d’image gérées |
| OpenAI | Multipart photo + prompt vérifié, réponse base64 décodée, erreurs 400/401/403/404/429/503 gérées sans fuite de clé ; aucun nouvel appel automatique après timeout |
| Diagnostic OpenAI | Causes courantes reconnues, métadonnées filtrées, message brut exclu, fichier de diagnostic et accès Détails testés sans appel supplémentaire |
| Diagnostic Local | Vrai worker avec moteur de test en échec, métadonnées/trace filtrées, Détails invité/opérateur, copie défilante et original conservé ; contournement no_grad testé avec faux torch |
| Migration du modèle | Ancien modèle remplacé dans la requête et les réglages chargés, modèle personnalisé et autres préférences conservés, input_fidelity absent |
| Paramètres IA | Deux moteurs seulement : OpenAI et Local ; champs adaptés, sélection persistée et annulation ; test du style avec moteur et réglages non enregistrés |
| Clé API | Champ prioritaire, coffre simulé et clé conservée au redémarrage, secret absent du JSON ; YAML historique en dernier recours, exclu de Git/ZIP, aucun bloc YAML dans l’interface |
| Moteur local | Sous-processus de test hors ligne, style sélectionné jusqu’au PDF, dimensions préservées, erreurs/délais et nettoyage ; aucune clé ni API de repli |
| Échec IA | Original conservé ; nouvelle tentative et recours à l’original testés dans l’interface |
| Impression | PDF produit réellement, deux pages/copies et format portrait 100 × 150 mm vérifiés avec QtPdf |
| Doubles appuis | Un seul travail par session, bouton bloqué après envoi |
| Impression automatique | Un seul envoi, aucun nouvel envoi après succès |
| Panne d’impression | Composition conservée, aucun renvoi automatique et retour automatique suspendu |
| Réactivité | Le timer Qt continue pendant une tâche de fond ; aperçu toujours actualisé pendant le compte à rebours |
| Retour accueil | Timer de retour et bouton Recommencer testés |
| Quitter | Confirmation/annulation, libération caméra pendant le compte à rebours, attente du traitement et absence d’impression automatique après demande de fermeture |
| Fenêtre / Réduire | Sortie du plein écran, redimensionnement à 1150 × 780, retour plein écran et traitement terminé alors que la fenêtre reste réduite |
| Essai IA opérateur | Choix photo sans appel API, transformation avant/après via réponse HTTP simulée, génération unique, original conservé et aucune impression automatique |
| Mise à jour Git | Fast-forward réel entre dépôts temporaires, blocage sur modifications locales/divergence/mauvaise branche/mauvais dépôt, verrou partagé avec l’application |
| Canon absent | Erreur explicite et retour à l’accueil vérifiés ; pas de fausse capture |
| Canon EDSDK | SDK de test, JPEG complet distinct du live view, erreurs/annulation/nettoyage, aperçu opérateur et parcours jusqu’au PDF ; aucun boîtier réel |
| DNP DS620 | Pilote de test : format 4 × 6, copies sans multiplication, diagnostic et erreur avant envoi ; aucun papier réel |
| Syntaxe Python | Compilation `compileall` réussie |

Versions utilisées : PySide6 6.12.1, Pillow 13.0.0, OpenCV headless 4.14.0.94,
keyring 25.7.0, pytest 9.2.0. Les fourchettes de versions sont dans les fichiers requirements.

## Ce qui n’a PAS été validé

| Élément | Validation restante sur le PC Windows |
| --- | --- |
| Installation Windows | Exécuter `windows/Installer_et_lancer.cmd`, vérifier winget/Python, réparation des imports, assistant, installation DNP/UAC, dépendances et raccourcis bureau |
| Exécutable Windows | Lancer `windows/Construire_exe.cmd`, puis tester le dossier distribué sur une machine sans Python ; aucun .exe Windows n’est livré ici |
| Webcam réelle | Vérifier autorisations, index, résolution, qualité et vitesse de capture |
| Canon EDSDK | Connecteur implémenté ; charger les DLL x64 officielles sur Windows 11 puis vérifier le 550D, autofocus, flash, firmware, USB, veille et reconnexions |
| IA manga réelle | Connecteur fourni, mais aucun appel réel effectué ; vérifier clé, facturation, modèle, ressemblance, temps et qualité |
| Coffre Windows | Vérifier l’enregistrement et la relecture via le Gestionnaire d’identifiants ; aucun secret n’a été enregistré pendant les tests |
| Moteur RX 580 | Installation DirectML, téléchargement des poids, inférence hors ligne, qualité, ressemblance, mémoire et débit à vérifier sur la borne ; aucun poids ni environnement Python embarqué dans les sources |
| Impression DNP | Vérifier le pilote, les marges, le format 4 × 6, le rendu des couleurs, les copies et les pannes physiques |
| Exploitation événementielle | Endurance, reconnexions USB et charge de prestation non testées |

Le prototype permet de tester immédiatement le parcours **sans matériel et sans API**.
Les tests PDF n’attestent pas d’une sortie papier et les tests HTTP simulés
n’attestent pas d’une génération manga réelle.

## Raccordement IA locale AMD — 5 décembre 2026

Référence historique avant assemblage : 108 tests réussis, dont contrats du sous-processus local, prompt et dimensions
transmis sans clé API, parcours tactile local jusqu'au PDF, erreurs et délais,
nettoyage temporaire et original conservé. Le moteur de test ne génère pas d'IA.
Les dépendances DirectML sont isolées dans `.venv-local`, sans modifier les
dépendances de l'application principale. Les versions torch et torchvision
correspondent aux métadonnées de la roue torch-directml Windows choisie.

Non vérifiés ici : exécution des scripts CMD sous Windows, téléchargement complet
des poids, inférence réelle sur RX 580, ressemblance et débit en prestation.

### Correction de la détection Python

L’installateur ne force plus Python 3.10 : réutilisation prioritaire de `.venv`,
puis détection de Python 3.12 / 3.11 / 3.10 en 64 bits via le lanceur.
Le moteur conserve son environnement isolé `.venv-local`.
Les paquets officiels torch-directml fournissent des roues Windows pour ces versions.
La disponibilité des dix paquets directs pour Python 3.12 Windows est vérifiée avec
pip --dry-run --no-deps. La résolution transitive depuis Linux est limitée par
les marqueurs de plateforme ; installation complète et script CMD restent à
confirmer sur Windows.
