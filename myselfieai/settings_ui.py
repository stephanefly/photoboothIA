import copy
import shutil
from pathlib import Path
from uuid import uuid4

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                              QHBoxLayout, QInputDialog, QLineEdit, QMessageBox, QScrollArea,
                              QPushButton, QSpinBox, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from .config import RETRO_PROMPT, data_dir, get_api_key, save_api_key
from .images import compose, demo_photo, open_photo, rotate_photo
from .ai_test_ui import AITestDialog
from .frame_editor import FrameEditor
from .local_ai import local_ready
from .printing import DNP_DRIVER_URL, print_image, printer_diagnostic, printer_names
from .canon import CanonCamera, EXPOSURE, exposure_label
from .widgets import ImageView, Job, button, label, pil_qimage
from .workflow import create_session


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
        self.quick_setup_button = button('Installation rapide · rechercher et configurer le matériel', self.quick_setup, True)
        layout.addWidget(self.quick_setup_button)
        self.tabs = QTabWidget()
        self.tabs.setUsesScrollButtons(True)
        layout.addWidget(self.tabs)
        self.style_editors = []
        self.camera = self.combo([("Canon EOS automatique", "auto"), ("Canon EOS — EDSDK", "canon"),
                                  ("Webcam USB", "webcam"), ("Simulation", "simulation")], settings.camera)
        self.webcam = self.spin(settings.webcam_index, 0, 20)
        self.photo = QLineEdit(settings.simulation_image)
        camera_form = self.tab("Caméra")
        camera_form.addRow("Source", self.camera)
        canon_mode = "wired" if settings.canon_wired_flash else ("live" if settings.canon_live_view else "off")
        self.canon_mode = self.combo([("Aperçu en direct (Live View)", "live"),
                                     ("Flash studio filaire", "wired"),
                                     ("Sans aperçu", "off")], canon_mode)
        self.canon_mode.setToolTip("Pour le flash filaire, le Live View est coupé juste avant la photo.")
        camera_form.addRow("Mode Canon", self.canon_mode)
        self.canon_capture_button = button('Prendre et enregistrer une photo test', self.test_canon_capture, True)
        camera_form.addRow(self.canon_capture_button)
        self.canon_test_button = button('', self.test_canon, True)
        camera_form.addRow(self.canon_test_button)
        self.canon_status = label('', 'muted')
        self.canon_status.setWordWrap(True)
        camera_form.addRow(self.canon_status)
        self.canon_preview = ImageView()
        self.canon_preview.setMinimumHeight(160)
        self.canon_preview.hide()
        camera_form.addRow(self.canon_preview)
        self.canon_mode.currentIndexChanged.connect(self.update_canon_mode)
        self.update_canon_mode()
        camera_form.addRow("Index webcam", self.webcam)
        self.simulation_row = self.file_picker(self.photo, "Images (*.jpg *.jpeg *.png)")
        camera_form.addRow("Photo de simulation", self.simulation_row)
        self.simulation_note = label("Sans photo importée, une illustration de test est utilisée.", "muted")
        camera_form.addRow(self.simulation_note)
        self.canon_sdk = QLineEdit(settings.canon_sdk_dir)
        self.canon_sdk.setPlaceholderText('Dossier contenant EDSDK.dll et ses dépendances x64')
        self.canon_sdk_row = self.file_picker(self.canon_sdk, directory=True)
        camera_form.addRow('Dossier SDK Canon', self.canon_sdk_row)
        self.canon_link = button('Obtenir le SDK Canon officiel', lambda: self.open_support('https://developers.canon-europe.com/'), True)
        camera_form.addRow(self.canon_link)
        self.canon_note = label('Canon EOS : brancher en USB, sélectionner le mode photo et JPEG. Fermer EOS Utility et dslrBooth.', 'muted')
        camera_form.addRow(self.canon_note)
        self.canon_autofocus = QCheckBox('Autofocus au déclenchement')
        self.canon_autofocus.setToolTip("L’objectif doit être en position AF.")
        self.canon_autofocus.setChecked(settings.canon_autofocus)
        camera_form.addRow(self.canon_autofocus)
        self.canon_rotation = self.combo([('Orientation du boîtier', 0), ('90° vers la gauche', -90),
                                         ('90° vers la droite', 90), ('180°', 180)], settings.canon_rotation)
        camera_form.addRow('Rotation du Canon', self.canon_rotation)
        self.canon_exposure = {}
        for name, title in (('iso', 'Sensibilité ISO'), ('aperture', 'Ouverture'), ('speed', 'Vitesse')):
            control = self.canon_exposure[name] = self.combo([('Réglage du boîtier', None)], None)
            code = settings.canon_exposure.get(name)
            if code is not None:
                control.addItem(exposure_label(name, code), code)
                control.setCurrentIndex(1)
            camera_form.addRow(title, control)
        self.camera_fields = [(control, camera_form.labelForField(control), source) for source, controls in (
            ('simulation', (self.simulation_row, self.simulation_note)),
            ('webcam', (self.webcam,)),
            ('canon', (self.canon_sdk_row, self.canon_link, self.canon_note, self.canon_test_button,
                       self.canon_mode, self.canon_autofocus, self.canon_rotation, *self.canon_exposure.values(),
                       self.canon_capture_button, self.canon_status)))
            for control in controls]
        self.camera.currentIndexChanged.connect(self.update_camera_source)
        self.update_camera_source()
        self.mode = self.combo([("L’invité choisit", "choix"), ("Classique seulement", "classique"), ("Styles IA seulement", "manga")], settings.mode)
        self.countdown = self.spin(settings.countdown, 1, 15)
        self.return_seconds = self.spin(settings.return_seconds, 10, 600)
        camera_form.addRow("Mode", self.mode)
        camera_form.addRow("Compte à rebours (s)", self.countdown)
        camera_form.addRow("Retour à l’accueil (s)", self.return_seconds)

        ai_form = self.tab("Paramètres IA")
        self.provider = self.combo([("OpenAI — API", "openai"), ("Local — sur ce PC", "local")], settings.ai_provider)
        ai_form.addRow("Moteur", self.provider)
        self.openai_model = QLineEdit(settings.openai_model)
        ai_form.addRow("Modèle OpenAI", self.openai_model)
        self.openai_quality = self.combo([("Basse qualité", "low"), ("Standard", "medium"), ("Haute qualité", "high")], settings.openai_quality)
        ai_form.addRow("Qualité OpenAI", self.openai_quality)
        self.openai_size = self.combo([('Selon la photo', 'auto'), ('Carré · 1024 × 1024', '1024x1024'),
                                      ('Paysage · 1536 × 1024', '1536x1024'), ('Portrait · 1024 × 1536', '1024x1536')],
                                     settings.openai_size)
        ai_form.addRow('Résolution OpenAI', self.openai_size)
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
        self.key_status = label("", "muted")
        ai_form.addRow(self.key_status)
        self.openai_note = label("Clé conservée dans le coffre Windows. Appels OpenAI facturés séparément de ChatGPT.", "muted")
        ai_form.addRow(self.openai_note)
        self.openai_fields = [(control, ai_form.labelForField(control)) for control in
                              (self.openai_model, self.openai_quality, self.openai_size, key_row,
                               self.key_status, self.openai_note)]
        self.local_resolution = self.combo([(f'{size} px maximum', size) for size in (256, 384, 512)],
                                           settings.local_resolution)
        self.local_steps = self.spin(settings.local_steps, 8, 32)
        ai_form.addRow('Résolution de calcul local', self.local_resolution)
        ai_form.addRow('Pas de calcul local', self.local_steps)
        self.local_fields = [(control, ai_form.labelForField(control)) for control in
                             (self.local_resolution, self.local_steps)]
        self.local_status = label("", "muted")
        ai_form.addRow(self.local_status)
        ai_form.addRow(button('Tester le moteur IA', lambda: self.open_ai_test(), True))
        self.provider.currentIndexChanged.connect(self.update_ai_provider)
        self.update_ai_provider()
        output_form = self.tab("Impression")
        self.orientation = self.combo([("Paysage", "paysage"), ("Portrait", "portrait")], settings.orientation)
        self.paper_format = self.combo([('Photo 10 × 15 cm', 'photo'), ('Bande 5 × 15 cm', 'strip'),
                                       ('Bandes DNP 5 × 15 cm · file avec coupe 2 pouces', 'strip_cut')],
                                      settings.paper_format)
        names = printer_names()
        if settings.printer not in names:
            names.append(settings.printer)
        self.printer = self.combo([(n, n) for n in names], settings.printer)
        self.printer_profile = self.combo([('Automatique', 'auto'), ('DNP DS620', 'dnp_ds620'),
                                           ('Pilote standard', 'standard')], settings.printer_profile)
        self.copies = self.spin(settings.copies, 1, 5)
        self.auto = QCheckBox("Imprimer automatiquement le résultat final")
        self.auto.setChecked(settings.auto_print)
        output_form.addRow("Imprimante", self.printer)
        output_form.addRow('Profil imprimante', self.printer_profile)
        output_form.addRow(button('Actualiser les imprimantes', self.refresh_printers, True))
        output_form.addRow(button('Pilote DNP DS620 — Windows 11', lambda: self.open_support(DNP_DRIVER_URL), True))
        self.printer_check_button = button('Vérifier le pilote et le papier', self.check_printer, True)
        output_form.addRow(self.printer_check_button)
        self.printer_status = label('', 'muted')
        output_form.addRow(self.printer_status)
        output_form.addRow("Format", self.paper_format)
        output_form.addRow("Orientation", self.orientation)
        output_form.addRow("Copies", self.copies)
        output_form.addRow(self.auto)
        self.output = QLineEdit(settings.output_dir)
        output_form.addRow("Dossier photos", self.file_picker(self.output, directory=True))
        output_form.addRow(label("Par défaut : " + str(settings.output_path()) + "\nPDF (test) produit un fichier sans papier. Pour la DNP, installer le pilote Windows et sélectionner le papier 10 × 15 cm dans ses préférences.", "muted"))
        self.test_button = button("Tester l’impression", self.test_print, True)
        output_form.addRow(self.test_button)
        self.test_status = label("", "muted")
        output_form.addRow(self.test_status)

        template_form = self.tab("Templates")
        self.template = QLineEdit(settings.template)
        self.template.setClearButtonEnabled(True)
        self.template.setPlaceholderText("Choisir un cadre PNG transparent")
        self.template_format = label("", "muted")
        self.preview = ImageView("Clique sur Aperçu du cadre pour voir le rendu.")
        self.preview.setMinimumHeight(280)
        template_form.addRow("Cadre PNG", self.file_picker(self.template, "PNG transparent (*.png)"))
        template_form.addRow("Format du tirage", self.template_format)
        edit_zone = button("Régler la zone photo…", self.edit_frame, True)
        edit_zone.setEnabled(bool(self.template.text().strip()))
        self.template.textChanged.connect(lambda text: edit_zone.setEnabled(bool(text.strip())))
        self.template.textChanged.connect(self.reset_template_preview)
        self.paper_format.currentIndexChanged.connect(self.reset_template_preview)
        self.orientation.currentIndexChanged.connect(self.reset_template_preview)
        self.reset_template_preview()
        frame_actions = QHBoxLayout()
        frame_actions.addWidget(edit_zone)
        frame_actions.addWidget(button("Aperçu du cadre", self.update_preview, True))
        template_form.addRow(frame_actions)
        template_form.addRow(self.preview)
        # Onglets fixes en premier, puis un onglet par prompt utilisateur.
        self.tabs.tabBar().moveTab(2, 1)
        self.tabs.tabBar().moveTab(3, 2)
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
            "Caméra": ("Caméra et déclenchement", ""),
            "Paramètres IA": ("Moteur IA", "OpenAI ou Local · commun à tous les styles."),
            "Impression": ("Impression et sauvegarde", "Réglez la sortie et conservez les originaux ainsi que les résultats."),
            "Templates": ("Cadres PNG", "Le placement est mémorisé par cadre. Le format du tirage se règle dans Impression."),
        }
        heading, description = headings.get(title, (title, ""))
        form.addRow(label(heading, "tileValue"))
        if description:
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
            self.add_style(name, RETRO_PROMPT if name.casefold() == "années 80" else "")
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
        form.addRow(label("Utilise les réglages de Paramètres IA. Proposé aux invités après Enregistrer.", "muted"))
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

    def update_ai_provider(self):
        online = self.provider.currentData() == "openai"
        for control, field_label in self.openai_fields:
            control.setVisible(online)
            control.setEnabled(online)
            if field_label is not None:
                field_label.setVisible(online)
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key_reveal.setText("Afficher")
        self.local_status.setVisible(not online)
        for control, field_label in self.local_fields:
            control.setVisible(not online)
            field_label.setVisible(not online)
        if online:
            available = bool(get_api_key("openai"))
            self.key.setPlaceholderText("Clé déjà disponible — laisser vide pour la conserver" if available else "Coller la clé API OpenAI")
            self.key_status.setText("Clé disponible" if available else "Aucune clé enregistrée")
        else:
            installed = local_ready()
            self.local_status.setText(
                ("Moteur local installé." if installed else "À installer : windows/Installer_IA_locale.cmd")
                + "\nTraitement sur ce PC, sans clé API. Qualité et vitesse à tester sur la RX580.")

    def open_ai_test(self, prompt_edit=None):
        if self.jobs:
            return
        try:
            editor = prompt_edit if prompt_edit is not None else self.prompt
            settings = self.collect(test_prompt=editor.toPlainText().strip())
            key = ""
            if settings.ai_provider == "local":
                if not local_ready():
                    QMessageBox.information(self, "Moteur local absent", "Lancer windows/Installer_IA_locale.cmd avant de tester ce style.")
                    return
            else:
                key = self.key.text().strip() or get_api_key("openai")
                if not key:
                    QMessageBox.information(self, "Clé API nécessaire", "Coller la clé OpenAI dans Paramètres IA avant de lancer le test.")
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

    def collect(self, test_prompt=None):
        value = copy.deepcopy(self.value)
        value.camera = self.camera.currentData()
        value.webcam_index = self.webcam.value()
        self.read_canon_controls(value)
        value.simulation_image = self.photo.text().strip()
        value.mode = self.mode.currentData()
        value.countdown = self.countdown.value()
        value.return_seconds = self.return_seconds.value()
        value.ai_provider = self.provider.currentData()
        value.openai_model = self.openai_model.text().strip()
        value.openai_quality = self.openai_quality.currentData()
        value.openai_size = self.openai_size.currentData()
        value.local_resolution = self.local_resolution.currentData()
        value.local_steps = self.local_steps.value()
        value.style_prompts = {}
        if test_prompt is not None:
            value.prompt = test_prompt
        else:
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
        value.paper_format = self.paper_format.currentData()
        value.printer = self.printer.currentData()
        value.printer_profile = self.printer_profile.currentData()
        value.copies, value.auto_print = self.copies.value(), self.auto.isChecked()
        value.output_dir = self.output.text().strip()
        value.validate()
        return value

    def preview_image(self, value):
        photo = open_photo(value.simulation_image) if value.simulation_image else demo_photo()
        return compose(photo, value, preview=True)

    def reset_template_preview(self):
        self.template_format.setText(f"{self.paper_format.currentText()} · {self.orientation.currentText()}")
        self.preview.set_image(QImage())

    def update_preview(self):
        try:
            self.preview.set_image(pil_qimage(self.preview_image(self.collect())))
        except Exception as exc:
            QMessageBox.warning(self, "Composition", str(exc))

    def edit_frame(self):
        try:
            editor = FrameEditor(self.collect(), self)
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Placement de la photo", str(exc))
            return
        if editor.exec() == QDialog.DialogCode.Accepted:
            self.value.frame_layouts[editor.fingerprint] = editor.placement()
            self.update_preview()
        editor.deleteLater()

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
            if self.key.text().strip():
                save_api_key(self.key.text(), "openai")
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
        self.canon_test_button.setEnabled(True)
        self.canon_capture_button.setEnabled(True)
        self.canon_mode.setEnabled(True)
        self.printer_check_button.setEnabled(True)
        job.deleteLater()

    def open_support(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.information(self, 'Page du fabricant', 'Ouvrir cette adresse :\n' + url)

    def quick_setup(self):
        if self.jobs:
            return
        from .setup_ui import QuickSetupDialog
        value = copy.deepcopy(self.value)
        value.camera = self.camera.currentData()
        value.canon_sdk_dir = self.canon_sdk.text().strip()
        value.printer = self.printer.currentData()
        value.printer_profile = self.printer_profile.currentData()
        value.ai_provider = self.provider.currentData()
        dialog = QuickSetupDialog(value, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            result = dialog.value
            self.camera.setCurrentIndex(self.camera.findData(result.camera))
            self.canon_sdk.setText(result.canon_sdk_dir)
            self.refresh_printers()
            if self.printer.findData(result.printer) < 0:
                self.printer.addItem(result.printer, result.printer)
            self.printer.setCurrentIndex(self.printer.findData(result.printer))
            self.printer_profile.setCurrentIndex(self.printer_profile.findData(result.printer_profile))
            self.value.setup_completed = result.setup_completed
            self.canon_status.setText('Réglages détectés. Enregistrer pour les conserver.')
            self.printer_status.setText('Réglages détectés. Tester l’impression sur la borne.')

    def refresh_printers(self):
        current = self.printer.currentData()
        names = printer_names()
        if current not in names:
            names.append(current)
        self.printer.clear()
        for name in names:
            self.printer.addItem(name, name)
        self.printer.setCurrentIndex(self.printer.findData(current))
        self.printer_status.clear()

    def update_camera_source(self):
        source = self.camera.currentData()
        for control, field_label, wanted in self.camera_fields:
            visible = source == wanted or (source == 'auto' and wanted in {'canon', 'simulation'})
            control.setVisible(visible)
            if field_label is not None:
                field_label.setVisible(visible)
        self.canon_preview.setVisible(source in {'canon', 'auto'} and not self.canon_preview.image.isNull())

    def check_printer(self):
        if self.jobs:
            return
        value = copy.deepcopy(self.value)
        value.printer = self.printer.currentData()
        value.printer_profile = self.printer_profile.currentData()
        value.paper_format = self.paper_format.currentData()
        self.printer_check_button.setEnabled(False)
        self.printer_status.setText('Vérification du pilote…')
        job = Job(lambda: printer_diagnostic(value), self)
        self.jobs.append(job)
        job.succeeded.connect(lambda text: self.printer_status.setText(str(text)))
        job.failed.connect(lambda text: self.printer_status.setText('Vérification interrompue : ' + text))
        job.finished.connect(lambda: self.finish_job(job))
        job.start()

    def update_canon_mode(self):
        self.canon_test_button.setText('Tester le Canon — aperçu sans déclencher' if self.canon_mode.currentData() != "off"
                                       else 'Tester la connexion Canon')
        self.canon_status.clear()
        self.canon_preview.set_image(QImage())
        self.canon_preview.hide()

    def read_canon_controls(self, value):
        value.canon_sdk_dir = self.canon_sdk.text().strip()
        mode = self.canon_mode.currentData()
        value.canon_live_view = mode != "off"
        value.canon_wired_flash = mode == "wired"
        value.canon_autofocus = self.canon_autofocus.isChecked()
        value.canon_rotation = self.canon_rotation.currentData()
        value.canon_exposure = {name: control.currentData() for name, control in self.canon_exposure.items()
                                if control.currentData() is not None}

    def test_canon_capture(self):
        self.test_canon(capture=True)

    def test_canon(self, capture=False):
        if self.jobs:
            return
        value = copy.deepcopy(self.value)
        self.read_canon_controls(value)
        value.output_dir = self.output.text().strip()
        if not capture:
            value.canon_exposure = {}
        self.canon_test_button.setEnabled(False)
        self.canon_capture_button.setEnabled(False)
        self.canon_mode.setEnabled(False)
        self.canon_status.setText('Connexion au Canon…')
        self.canon_preview.hide()

        def work():
            camera = CanonCamera(value)
            try:
                if capture:
                    photo = camera.capture()
                    session = create_session(camera.jpeg, value)
                    photo.thumbnail((800, 600))
                    photo = rotate_photo(photo, value.canon_rotation)
                    return camera.model_name, pil_qimage(photo), None, str(session.original)
                options = {name: camera.exposure_codes(name) for name in EXPOSURE}
                # read() borne l'attente de live view à 15 s, sans déclenchement.
                import time
                while camera.live_view:
                    photo = camera.read()
                    if photo is not None:
                        photo.thumbnail((800, 600))
                        photo = rotate_photo(photo, value.canon_rotation)
                        return camera.model_name, pil_qimage(photo), options, 'aperçu reçu.'
                    time.sleep(0.06)
                return camera.model_name, None, options, camera.preview_note
            finally:
                camera.close()

        def show(result):
            name, image, options, message = result
            if options is not None:
                for key, codes in options.items():
                    control = self.canon_exposure[key]
                    saved = control.currentData()
                    control.clear()
                    control.addItem('Réglage du boîtier', None)
                    for code in codes:
                        control.addItem(exposure_label(key, code), code)
                    if saved is not None and saved not in codes:
                        control.addItem(exposure_label(key, saved) + ' · indisponible', saved)
                    control.setCurrentIndex(max(0, control.findData(saved)))
            if image is not None:
                self.canon_preview.set_image(image)
                self.canon_preview.setVisible(self.camera.currentData() in {'canon', 'auto'})
            self.canon_status.setText(name + ' · ' + ('Photo enregistrée dans ' if capture else '') + message)

        job = Job(work, self)
        self.jobs.append(job)
        job.succeeded.connect(show)
        job.failed.connect(lambda text: self.canon_status.setText('Canon : ' + text))
        job.finished.connect(lambda: self.finish_job(job))
        job.start()

    def reject(self):
        if not self.jobs:
            super().reject()

    def closeEvent(self, event):
        if self.jobs:
            event.ignore()
        else:
            super().closeEvent(event)
