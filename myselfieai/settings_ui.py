import copy
import shutil
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                              QHBoxLayout, QInputDialog, QLineEdit, QMessageBox, QScrollArea,
                              QPushButton, QSpinBox, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from .config import data_dir, get_api_key, save_api_key, config_yaml_path, ensure_yaml_config, read_yaml_api_key
from .images import compose, demo_photo, open_photo
from .local_ai import local_ready
from .ai_test_ui import AITestDialog
from .printing import print_image, printer_names
from .widgets import ImageView, Job, button, label, pil_qimage


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setObjectName("operatorDialog")
        self.setWindowTitle("MySelfieAI — Paramètres opérateur")
        self.setMinimumSize(820, 620)
        self.resize(1000, 770)
        self.value = copy.deepcopy(settings)
        self.jobs = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(16)
        layout.addWidget(label("ESPACE OPÉRATEUR", "eyebrow"))
        layout.addWidget(label("Configurez votre studio", "title"))
        layout.addWidget(label("Caméra, transformation et impression.", "muted"))
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        layout.addWidget(self.tabs)
        self.style_editors = []
        self.camera = self.combo([("Simulation", "simulation"), ("Webcam USB", "webcam"), ("Canon — non intégré", "canon")], settings.camera)
        self.webcam = self.spin(settings.webcam_index, 0, 20)
        self.photo = QLineEdit(settings.simulation_image)
        camera_form = self.tab("Caméra")
        camera_form.addRow("Source", self.camera)
        camera_form.addRow("Index webcam", self.webcam)
        camera_form.addRow("Photo de simulation", self.file_picker(self.photo, "Images (*.jpg *.jpeg *.png)"))
        camera_form.addRow(label("Sans photo importée, une illustration de test est utilisée. Le Canon nécessite une intégration EDSDK ; aucune capture Canon n’est simulée.", "muted"))
        self.mode = self.combo([("L’invité choisit", "choix"), ("Classique seulement", "classique"), ("Styles IA seulement", "manga")], settings.mode)
        self.countdown = self.spin(settings.countdown, 1, 15)
        self.return_seconds = self.spin(settings.return_seconds, 10, 600)
        camera_form.addRow("Mode", self.mode)
        camera_form.addRow("Compte à rebours (s)", self.countdown)
        camera_form.addRow("Retour à l’accueil (s)", self.return_seconds)

        ai_form = self.tab("OpenAI")
        self.provider = self.combo([("Simulation — filtre local, sans IA", "simulation"), ("Local — Radeon RX 580, sans Internet", "local"), ("OpenAI — transformation de la photo en ligne", "openai"), ("Gemini — vraie génération en ligne", "gemini")], settings.ai_provider)
        ai_form.addRow("Fournisseur", self.provider)
        self.model = QLineEdit(settings.ai_model)
        ai_form.addRow("Modèle Gemini", self.model)
        self.openai_model = QLineEdit(settings.openai_model)
        ai_form.addRow("Modèle OpenAI", self.openai_model)
        self.openai_quality = self.combo([("Basse qualité", "low"), ("Standard", "medium"), ("Haute qualité", "high")], settings.openai_quality)
        ai_form.addRow("Qualité OpenAI", self.openai_quality)
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setMinimumHeight(42)
        key_row = QWidget()
        key_layout = QHBoxLayout(key_row)
        key_layout.setContentsMargins(0, 0, 0, 0)
        key_layout.setSpacing(8)
        key_layout.addWidget(self.key, 1)
        self.key_paste = button("Coller", lambda: self.key.setText(QApplication.clipboard().text().strip()), True)
        self.key_reveal = button("Afficher", self.toggle_key_visibility, True)
        self.key_paste.setMaximumWidth(95)
        self.key_reveal.setMaximumWidth(105)
        key_layout.addWidget(self.key_paste)
        key_layout.addWidget(self.key_reveal)
        ai_form.addRow("Clé API (coffre Windows)", key_row)
        self.yaml_status = label("", "muted")
        ai_form.addRow(self.yaml_status)
        self.yaml_button = button("Ouvrir config.yaml", self.open_yaml, True)
        ai_form.addRow(self.yaml_button)
        cloud_note = "Une clé renseignée dans config.yaml est prioritaire sur le champ ci-dessus. Ce fichier local est ignoré par Git. Les générations utilisent Internet et la facturation API du fournisseur, distincte de l’abonnement ChatGPT."
        self.provider_note = label(cloud_note, "muted")
        ai_form.addRow(self.provider_note)
        def update_provider():
            provider = self.provider.currentData()
            self.key.clear()
            cloud = provider in {"openai", "gemini"}
            key_row.setVisible(cloud)
            ai_form.labelForField(key_row).setVisible(cloud)
            self.yaml_button.setVisible(cloud)
            self.provider_note.setText(
                "Après installation, traitement sur ce PC sans clé API. Calcul à 512 px puis retour aux dimensions originales. Vitesse et ressemblance à tester sur la RX 580."
                if provider == "local" else cloud_note if cloud else "Simulation locale : filtre de démonstration sans génération IA.")
            self.key.setEnabled(provider in {"openai", "gemini"})
            self.key_paste.setEnabled(provider in {"openai", "gemini"})
            self.key_reveal.setEnabled(provider in {"openai", "gemini"})
            self.key.setEchoMode(QLineEdit.EchoMode.Password)
            self.key_reveal.setText("Afficher")
            available = bool(get_api_key(provider))
            self.key.setPlaceholderText("Clé déjà disponible — laisser vide pour la conserver" if available else "Saisir la clé API du fournisseur choisi")
            if provider == "local":
                self.yaml_status.setText("Moteur local installé — aucune clé API." if local_ready() else
                                        "Lancer Installer_IA_locale.cmd avant le premier essai. Aucune clé API.")
            try:
                loaded = bool(read_yaml_api_key(provider))
                if provider != "local":
                    self.yaml_status.setText(("Clé YAML chargée. Modifier le fichier pour la changer.\n" if loaded else "Fichier YAML local :\n") + str(config_yaml_path()))
            except ValueError as exc:
                self.yaml_status.setText(str(exc))
            for control, visible in [(self.model, provider == "gemini"), (self.openai_model, provider == "openai"), (self.openai_quality, provider == "openai")]:
                control.setVisible(visible)
                ai_form.labelForField(control).setVisible(visible)
        self.provider.currentIndexChanged.connect(update_provider)
        update_provider()
        output_form = self.tab("Impression")
        self.template = QLineEdit(settings.template)
        output_form.addRow("Cadre PNG", self.file_picker(self.template, "PNG transparent (*.png)"))
        output_form.addRow(label("Facultatif · PNG transparent ajouté après l’IA.", "muted"))
        self.orientation = self.combo([("Paysage — 15 × 10 cm", "paysage"), ("Portrait — 10 × 15 cm", "portrait")], settings.orientation)
        output_form.addRow("Format", self.orientation)
        self.preview = ImageView()
        self.preview.setMinimumHeight(220)
        output_form.addRow(button("Aperçu", self.update_preview, True))
        output_form.addRow(self.preview)

        names = printer_names()
        if settings.printer not in names:
            names.append(settings.printer)
        self.printer = self.combo([(n, n) for n in names], settings.printer)
        self.copies = self.spin(settings.copies, 1, 5)
        self.auto = QCheckBox("Imprimer automatiquement le résultat final")
        self.auto.setChecked(settings.auto_print)
        output_form.addRow("Imprimante", self.printer)
        output_form.addRow("Copies", self.copies)
        output_form.addRow(self.auto)
        self.output = QLineEdit(settings.output_dir)
        output_form.addRow("Dossier photos", self.file_picker(self.output, directory=True))
        output_form.addRow(label("Par défaut : " + str(settings.output_path()) + "\nPDF (test) produit un fichier sans papier. Pour la DNP, installer le pilote Windows et sélectionner le papier 10 × 15 cm dans ses préférences.", "muted"))
        self.test_button = button("Tester l’impression", self.test_print, True)
        output_form.addRow(self.test_button)
        self.test_status = label("", "muted")
        output_form.addRow(self.test_status)
        # Onglets fixes en premier, puis un onglet par prompt utilisateur.
        self.tabs.tabBar().moveTab(2, 1)
        for name, prompt in settings.available_styles().items():
            self.add_style(name, prompt)
        self.add_style_button = button("+ Ajouter un style", self.ask_add_style, True)
        layout.addWidget(self.add_style_button)
        actions = QHBoxLayout()
        actions.addWidget(button("Annuler", self.reject, True))
        actions.addWidget(button("Enregistrer", self.save))
        layout.addLayout(actions)
        for control in self.findChildren(QPushButton):
            control.setMinimumHeight(44)

    def tab(self, title):
        content = QWidget()
        form = QFormLayout(content)
        form.setContentsMargins(22, 24, 22, 22)
        form.setSpacing(16)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        headings = {
            "Caméra": ("Caméra et déclenchement", "Choisissez une source, puis ajustez le rythme de la prise de vue."),
            "OpenAI": ("Paramètres OpenAI", "Modèle, qualité et clé API communs à tous les styles. Le fournisseur peut aussi être changé ici."),
            "Impression": ("Impression et sauvegarde", "Réglez la sortie et conservez les originaux ainsi que les résultats."),
        }
        heading, description = headings.get(title, (title, ""))
        form.addRow(label(heading, "tileValue"))
        form.addRow(label(description, "muted"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        self.tabs.addTab(scroll, title)
        return form

    def ask_add_style(self):
        name, accepted = QInputDialog.getText(self, "Ajouter un style", "Nom du style (ex. Années 80) :")
        if accepted:
            name = name.strip()
            if not name or len(name) > 60 or any(
                row[1].text().strip().casefold() == name.casefold() for row in self.style_editors
            ):
                QMessageBox.warning(self, "Nom du style", "Choisir un nom unique de 1 à 60 caractères.")
                return
            self.add_style(name, "")
            self.tabs.setCurrentIndex(self.tabs.count() - 1)

    def add_style(self, name, prompt):
        form = self.tab(name)
        page = self.tabs.widget(self.tabs.count() - 1)
        name_edit = QLineEdit(name)
        name_edit.setMaxLength(60)
        prompt_edit = QTextEdit()
        prompt_edit.setAcceptRichText(False)
        prompt_edit.setPlainText(prompt)
        prompt_edit.setMinimumHeight(190)
        prompt_edit.setPlaceholderText("Décrivez la transformation à appliquer à la photo…")
        row = (page, name_edit, prompt_edit)
        self.style_editors.append(row)
        self.prompt = self.style_editors[0][2]
        form.addRow("Nom du style", name_edit)
        form.addRow("Prompt", prompt_edit)
        form.addRow(label("Ce prompt utilise les réglages de l’onglet OpenAI. Il sera proposé aux invités après Enregistrer.", "muted"))
        form.addRow(button("Tester ce style sur une photo", lambda: self.open_ai_test(prompt_edit)))
        form.addRow(button("Supprimer ce style", lambda: self.remove_style(row), True))
        name_edit.textChanged.connect(lambda text: self.tabs.setTabText(self.tabs.indexOf(page), text.strip() or "Sans nom"))
        for control in page.findChildren(QPushButton):
            control.setMinimumHeight(44)
        return row

    def remove_style(self, row):
        if len(self.style_editors) == 1:
            QMessageBox.information(self, "Styles IA", "Conserver au moins un style IA.")
            return
        if QMessageBox.question(self, "Supprimer le style", "Supprimer « " + row[1].text() + " » ?") != QMessageBox.StandardButton.Yes:
            return
        self.style_editors.remove(row)
        self.tabs.removeTab(self.tabs.indexOf(row[0]))
        row[0].deleteLater()
        self.prompt = self.style_editors[0][2]

    def toggle_key_visibility(self):
        visible = self.key.echoMode() == QLineEdit.EchoMode.Password
        self.key.setEchoMode(QLineEdit.EchoMode.Normal if visible else QLineEdit.EchoMode.Password)
        self.key_reveal.setText("Masquer" if visible else "Afficher")

    def open_yaml(self):
        try:
            path = ensure_yaml_config()
            if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path))):
                QMessageBox.information(self, "Fichier YAML", "Ouvrir ce fichier dans un éditeur :\n" + str(path))
        except ValueError as exc:
            QMessageBox.warning(self, "Configuration YAML", str(exc))

    def open_ai_test(self, prompt_edit=None):
        if self.jobs:
            return
        try:
            settings = self.collect()
            if prompt_edit is not None:
                settings.prompt = prompt_edit.toPlainText().strip()
            if settings.ai_provider == "simulation":
                QMessageBox.information(self, "Choisir le fournisseur", "Sélectionner Local, OpenAI ou Gemini dans Fournisseur pour tester une vraie transformation IA.")
                return
            if settings.ai_provider == "local":
                if not local_ready():
                    QMessageBox.information(self, "Installer le moteur local", "Fermer le logiciel et lancer Installer_IA_locale.cmd dans son dossier.")
                    return
                key = ""
            else:
                key = read_yaml_api_key(settings.ai_provider) or self.key.text().strip() or get_api_key(settings.ai_provider)
            if settings.ai_provider != "local" and not key:
                QMessageBox.information(self, "Clé API nécessaire", "Renseigner la clé dans config.yaml ou dans le champ Clé API avant de lancer le test.")
                return
            AITestDialog(settings, key, self).exec()
        except ValueError as exc:
            QMessageBox.warning(self, "Test IA", str(exc))

    @staticmethod
    def combo(items, current):
        box = QComboBox()
        for title, value in items:
            box.addItem(title, value)
        box.setCurrentIndex(max(0, box.findData(current)))
        return box

    @staticmethod
    def spin(value, minimum, maximum):
        box = QSpinBox()
        box.setRange(minimum, maximum)
        box.setValue(value)
        return box

    def file_picker(self, edit, file_filter="", directory=False):
        container = QWidget()
        row = QHBoxLayout(container)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(edit)

        def choose():
            if directory:
                path = QFileDialog.getExistingDirectory(self, "Choisir le dossier")
            else:
                path, _ = QFileDialog.getOpenFileName(self, "Importer", "", file_filter)
            if path:
                edit.setText(path)

        pick = button("Parcourir", choose, True)
        pick.setMinimumHeight(40)
        pick.setMaximumWidth(120)
        row.addWidget(pick)
        return container

    def collect(self):
        value = copy.deepcopy(self.value)
        value.camera = self.camera.currentData()
        value.webcam_index = self.webcam.value()
        value.simulation_image = self.photo.text().strip()
        value.mode = self.mode.currentData()
        value.countdown = self.countdown.value()
        value.return_seconds = self.return_seconds.value()
        value.ai_provider = self.provider.currentData()
        value.ai_model = self.model.text().strip()
        value.openai_model = self.openai_model.text().strip()
        value.openai_quality = self.openai_quality.currentData()
        value.style_prompts = {}
        names = set()
        for _, name_edit, prompt_edit in self.style_editors:
            name = name_edit.text().strip()
            if name.casefold() in names:
                raise ValueError("Chaque style doit avoir un nom différent.")
            names.add(name.casefold())
            value.style_prompts[name] = prompt_edit.toPlainText().strip()
        value.prompt = next(iter(value.style_prompts.values()))
        value.template = self.template.text().strip()
        value.orientation = self.orientation.currentData()
        value.printer = self.printer.currentData()
        value.copies, value.auto_print = self.copies.value(), self.auto.isChecked()
        value.output_dir = self.output.text().strip()
        value.validate()
        return value

    def preview_image(self, value):
        photo = open_photo(value.simulation_image) if value.simulation_image else demo_photo()
        return compose(photo, value, preview=True)

    def update_preview(self):
        try:
            self.preview.set_image(pil_qimage(self.preview_image(self.collect())))
        except Exception as exc:
            QMessageBox.warning(self, "Composition", str(exc))

    def save(self):
        if self.jobs:
            return
        try:
            value = self.collect()
            self.preview_image(value)  # Vérifie aussi les chemins, le PNG et ses proportions.
            value.output_path().mkdir(parents=True, exist_ok=True)
            for name in ("template", "simulation_image"):
                path = getattr(value, name)
                if path and Path(path).parent != data_dir() / "assets":
                    folder = data_dir() / "assets"
                    folder.mkdir(parents=True, exist_ok=True)
                    target = folder / (uuid4().hex + Path(path).suffix.lower())
                    shutil.copy2(path, target)
                    setattr(value, name, str(target))
            if value.ai_provider in {"openai", "gemini"} and self.key.text().strip():
                save_api_key(self.key.text(), value.ai_provider)
            value.save()
            self.value = value
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self, "Paramètres non enregistrés", str(exc))

    def test_print(self):
        if self.jobs:
            return
        try:
            value = self.collect()
        except Exception as exc:
            QMessageBox.warning(self, "Paramètres", str(exc))
            return
        self.test_button.setEnabled(False)
        self.test_status.setText("Impression de test en cours…")

        def work():
            folder = data_dir() / "tests"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / ("test_" + uuid4().hex[:12] + ".jpg")
            compose(demo_photo(), value).save(path, quality=95)
            return print_image(path, value)

        job = Job(work, self)
        self.jobs.append(job)
        job.succeeded.connect(lambda text: self.test_status.setText(str(text)))
        job.failed.connect(lambda text: self.test_status.setText("Échec : " + text))
        job.finished.connect(lambda: self.finish_job(job))
        job.start()

    def finish_job(self, job):
        self.jobs.remove(job)
        self.test_button.setEnabled(True)
        job.deleteLater()

    def reject(self):
        if not self.jobs:
            super().reject()

    def closeEvent(self, event):
        if self.jobs:
            event.ignore()
        else:
            super().closeEvent(event)
