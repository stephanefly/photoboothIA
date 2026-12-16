# État des validations

Une énumération confirme qu’une bibliothèque ou une file déclare l’appareil. La validation matérielle porte sur le modèle, le firmware, le pilote et le parcours complet sur une borne.

| Fonction | Windows 11 x64 | Ubuntu 24.04 LTS amd64 |
| --- | --- | --- |
| Interface tactile, styles, événements, templates, galerie, JPEG et clé OpenAI | Tests automatisés communs | Tests automatisés communs et lancement du paquet en CI |
| Canon EOS 550D et 600D | EDSDK. Priorité et parcours JPEG/flash couverts par doubles. Vérification physique par version et par boîtier | Libgphoto2. Détection, capture JPEG et reconnexion couvertes par doubles. Aperçu, autofocus, transfert et flash à vérifier physiquement |
| Autres Canon EOS | Énumération EDSDK et adaptation aux fonctions du boîtier | Énumération Canon USB libgphoto2. Capacités à tester par modèle |
| Webcam USB | OpenCV DirectShow, tests de parcours avec double | OpenCV V4L2, test physique attendu |
| DNP DS620 | Pilote DNP Windows et tests avec doubles et PDF. Tirage à vérifier selon le média et la file de la borne | Qt/CUPS et Gutenprint. Identification de la file testée. Tirage, marges et coupe à vérifier physiquement |
| Coffre de clés | Coffre Windows | Secret Service, test avec coffre simulé |
| IA locale | DirectML sur une installation compatible | Désactivation explicite |
| Mise à jour | EXE vérifié par SHA-256, mise en attente et restauration des binaires | `.deb` vérifié par SHA-256, approbation Ubuntu, sauvegarde et restauration si APT ou les contrôles d’installation échouent. Vérifier également l’approbation graphique sur une borne Ubuntu |
| Raspberry Pi ARM64 | — | Architecture prévue pour une validation ultérieure |
