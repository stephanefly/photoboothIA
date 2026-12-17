import copy
import re
import shutil
from pathlib import Path
from typing import NamedTuple
from uuid import uuid4

from PySide6.QtCore import QSignalBlocker, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout,
                              QHBoxLayout, QInputDialog, QLineEdit, QMessageBox, QScrollArea,
                              QPushButton, QSizePolicy, QSpinBox, QStackedWidget, QTabWidget, QTextEdit, QVBoxLayout,
                              QWidget)

from . import __version__
from .config import (EventSettings, MAX_PRINT_COPIES, MIN_PRINT_COPIES, PAPER_FORMATS, PRINT_ORIENTATIONS, RETRO_PROMPT,
                     create_event_folders, data_dir, event_output_path, get_api_key, save_api_key)
from .images import compose, demo_photo, load_print_frame, open_photo, rotate_photo
from .ai_test_ui import AITestDialog
from .style_catalog import DEFAULT_STYLE_GROUP, FIXED_STYLE_PROMPTS, fixed_style_name
from .frame_editor import FrameEditor
from .local_ai import local_ready
from .printing import print_image, printer_diagnostic, printer_names
from .canon import EXPOSURE, exposure_label
from .camera import open_canon
from . import platforms
from .widgets import ImageView, Job, button, label, pil_qimage, read_home_image
from .workflow import create_session


class StyleEditor(NamedTuple):
    page: QWidget
    name: QLineEdit
    prompt: QTextEdit
    availability: QPushButton
    group: str


class SettingsDialog(QDialog):
    def __init__(self, settings, parent=None, *, check_updates=None):
        super().__init__(parent)
        self.setObjectName("operatorDialog")
        self.setWindowTitle("MySelfieAI — Paramètres opérateur")
        self.setMinimumSize(820, 620)
        self.resize(1000, 770)
        self.value = copy.deepcopy(settings)
        self.value.remember_event()
        self.original_events = copy.deepcopy(self.value.events)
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
        general_form = self.tab(self.tabs, "Général", "Événements")
        self.event_picker = QComboBox()
        general_form.addRow("Événement actif", self.event_picker)
        event_actions = QHBoxLayout()
        event_actions.addWidget(button("Nouvel événement…", self.add_event))
        event_actions.addWidget(button("Renommer…", self.rename_event, True))
        self.remove_event_button = button("Retirer…", self.remove_event, True)
        event_actions.addWidget(self.remove_event_button)
        general_form.addRow(event_actions)
        self.output = QLineEdit(settings.output_dir)
        self.output.setPlaceholderText(str(data_dir() / "photos"))
        folder_row = self.file_picker(self.output, directory=True)
        open_folder = button("Ouvrir", self.open_event_folder, True)
        open_folder.setAccessibleName("Ouvrir le dossier de l’événement")
        folder_row.layout().addWidget(open_folder)
        self.output.setToolTip("Le dossier au nom de l’événement sera créé ici.")
        general_form.addRow("Dossier parent", folder_row)
        self.event_folder = label("", "muted")
        self.event_folder.setTextFormat(Qt.TextFormat.PlainText)
        general_form.addRow("Dossier de l’événement", self.event_folder)
        self.output.textChanged.connect(self.update_event_folder)
        self.event_template = label("", "tileValue")
        self.event_template.setTextFormat(Qt.TextFormat.PlainText)
        template_row = QWidget()
        template_actions = QHBoxLayout(template_row)
        template_actions.setContentsMargins(0, 0, 0, 0)
        template_actions.addWidget(self.event_template, 1)
        template_actions.addWidget(button("Configurer le template", lambda: self.tabs.setCurrentWidget(self.template_tab), True))
        general_form.addRow("Template de l’événement", template_row)
        self.home_image = QLineEdit(settings.home_image)
        self.home_image.setClearButtonEnabled(True)
        self.home_image.setPlaceholderText("Visuel MySelfieBooth par défaut")
        general_form.addRow("Image d’accueil", self.file_picker(self.home_image, "Images (*.png *.jpg *.jpeg *.webp)"))
        canon_name = 'Canon EOS — libgphoto2' if platforms.is_linux() else 'Canon EOS — EDSDK'
        self.camera = self.combo([("Canon EOS automatique", "auto"), (canon_name, "canon"),
                                  ("Webcam USB", "webcam"), ("Simulation", "simulation")], settings.camera)
        self.webcam = self.spin(settings.webcam_index, 0, 20)
        self.photo = QLineEdit(settings.simulation_image)
        camera_form = self.tab(self.tabs, "Caméra", "Caméra et déclenchement")
        camera_form.setVerticalSpacing(12)
        camera_form.addRow("Source", self.camera)
        canon_capture_options = QWidget()
        capture_options_layout = QHBoxLayout(canon_capture_options)
        capture_options_layout.setContentsMargins(0, 0, 0, 0)
        self.canon_live_view = QCheckBox("Aperçu en direct (Live View)")
        self.canon_live_view.setChecked(settings.canon_live_view)
        self.canon_wired_flash = QCheckBox("Flash filaire")
        self.canon_wired_flash.setChecked(settings.canon_wired_flash)
        self.canon_wired_flash.setToolTip("L’aperçu s’arrête juste avant le déclenchement et reprend après la capture.")
        self.canon_wired_flash.setAccessibleDescription(self.canon_wired_flash.toolTip())
        capture_options_layout.addWidget(self.canon_live_view)
        capture_options_layout.addWidget(self.canon_wired_flash)
        capture_options_layout.addStretch()
        camera_form.addRow(canon_capture_options)
        self.canon_capture_button = button('Prendre et enregistrer une photo test', self.test_canon_capture, True)
        camera_form.addRow(self.canon_capture_button)
        self.canon_test_button = button('', self.test_canon, True)
        self.canon_live_view.toggled.connect(self.update_canon_live_view)
        self.update_canon_live_view(settings.canon_live_view)
        camera_form.addRow(self.canon_test_button)
        self.canon_status = label('', 'muted')
        self.canon_status.setWordWrap(True)
        camera_form.addRow(self.canon_status)
        self.canon_preview = ImageView()
        self.canon_preview.setMinimumHeight(160)
        self.canon_preview.hide()
        camera_form.addRow(self.canon_preview)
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
        canon_note = ('Canon EOS : USB, JPEG et mode photo. Fermer les importateurs de photos. '
                      'Pour une mise au point manuelle, placer aussi l’objectif sur MF.' if platforms.is_linux() else
                      'Canon EOS : brancher en USB, sélectionner le mode photo et JPEG. Fermer EOS Utility et dslrBooth.')
        self.canon_note = label(canon_note, 'muted')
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
            ('canon', (canon_capture_options, self.canon_sdk_row, self.canon_link, self.canon_note, self.canon_test_button,
                       self.canon_autofocus, self.canon_rotation, *self.canon_exposure.values(),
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

        ai_page = QWidget()
        ai_layout = QVBoxLayout(ai_page)
        ai_layout.setContentsMargins(12, 16, 12, 12)
        self.tabs.addTab(ai_page, "Paramètres IA")
        self.ai_tabs = QTabWidget()
        self.ai_tabs.setUsesScrollButtons(True)
        ai_layout.addWidget(self.ai_tabs, 1)
        ai_form = self.tab(self.ai_tabs, "Moteur", "Moteur IA", "OpenAI ou Local · commun à tous les styles.")
        self.auto_transform = QCheckBox("Transformer automatiquement après la prise")
        self.auto_transform.setObjectName("autoTransform")
        self.auto_transform.setChecked(settings.auto_transform)
        self.auto_transform.setMinimumHeight(44)
        self.auto_transform.setToolTip("Cochez pour lancer la transformation sans demander de validation à l’invité.")
        ai_form.addRow(self.auto_transform)
        self.provider = self.combo([("OpenAI — API", "openai"), ("Local — sur ce PC", "local")], settings.ai_provider)
        if platforms.is_linux():
            local_item = self.provider.model().item(self.provider.findData('local'))
            local_item.setText('Local — indisponible sur Linux')
            local_item.setEnabled(False)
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
        ai_form.addRow("Clé API (trousseau Linux)" if platforms.is_linux() else "Clé API (coffre Windows)", key_row)
        self.key_status = label("", "muted")
        ai_form.addRow(self.key_status)
        self.openai_note = label("Clé conservée dans le coffre de la session. Appels OpenAI facturés séparément de ChatGPT.", "muted")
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
        output_form = self.tab(self.tabs, "Impression", "Impression",
                               "Le format et l’orientation sont enregistrés pour l’événement actif.")
        self.orientation = self.combo(PRINT_ORIENTATIONS, settings.orientation)
        self.paper_format = self.combo(PAPER_FORMATS, settings.paper_format)
        self.printer = QComboBox()
        self.fill_printers(settings.printer)
        self.copies = self.spin(settings.copies, MIN_PRINT_COPIES, MAX_PRINT_COPIES)
        self.auto = QCheckBox("Imprimer automatiquement le résultat final")
        self.auto.setChecked(settings.auto_print)
        self.print_original_with_ai = QCheckBox("Imprimer aussi l’original avec le résultat IA")
        self.print_original_with_ai.setChecked(settings.print_original_with_ai)
        output_form.addRow("DNP DS620", self.printer)
        output_form.addRow(button('Actualiser les imprimantes', self.refresh_printers, True))
        if platforms.is_linux():
            output_form.addRow(label('Configurer la file DNP DS620 dans CUPS avec un pilote Gutenprint adapté.', 'muted'))
        self.printer_check_button = button('Vérifier le pilote et le papier', self.check_printer, True)
        output_form.addRow(self.printer_check_button)
        self.printer_status = label('', 'muted')
        output_form.addRow(self.printer_status)
        output_form.addRow("Format", self.paper_format)
        output_form.addRow("Orientation", self.orientation)
        output_form.addRow("Copies par défaut", self.copies)
        output_form.addRow(self.auto)
        output_form.addRow(self.print_original_with_ai)
        output_form.addRow(label("Pour les bandes avec coupe 2 pouces, sélectionner la file DS620 dédiée.", "muted"))
        self.test_button = button("Tester l’impression", self.test_print, True)
        output_form.addRow(self.test_button)
        self.test_status = label("", "muted")
        output_form.addRow(self.test_status)

        template_form = self.tab(self.tabs, "Templates", "Cadre de l’événement",
                                 "Le placement est mémorisé pour chaque cadre de cet événement.")
        self.template_tab = self.tabs.widget(self.tabs.count() - 1)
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
        self.tabs.tabBar().moveTab(3, 2)
        self.tabs.tabBar().moveTab(4, 3)
        about_form = self.tab(self.tabs, "À propos", "MySelfieAI")
        self.installed_version = label(__version__, "tileValue")
        self.installed_version.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        about_form.addRow("Version installée", self.installed_version)
        self.update_button = QPushButton("Mettre à jour")
        self.update_button.setCursor(Qt.CursorShape.PointingHandCursor)
        if check_updates is not None:
            self.update_button.clicked.connect(lambda: check_updates(self))
        self.update_button.setEnabled(check_updates is not None)
        about_form.addRow(self.update_button)
        self.update_status = label("" if check_updates else "Mise à jour intégrée disponible après installation du paquet.", "muted")
        about_form.addRow(self.update_status)
        self.refresh_events()
        self.event_picker.currentIndexChanged.connect(self.switch_event)
        self.fixed_style_tabs = QTabWidget()
        self.fixed_style_tabs.setUsesScrollButtons(True)
        self.ai_tabs.addTab(self.fixed_style_tabs, "Styles fixes")
        self.fixed_availability = {}
        for name, prompt in FIXED_STYLE_PROMPTS.items():
            self.add_style(name, prompt, enabled=name not in settings.disabled_styles, group=None)

        personal_page = QWidget()
        personal_layout = QVBoxLayout(personal_page)
        group_actions = QHBoxLayout()
        group_actions.addWidget(label("Groupe"))
        self.personal_group_picker = QComboBox()
        self.personal_group_picker.setAccessibleName("Groupe de styles personnels")
        self.personal_group_picker.setMinimumHeight(44)
        group_actions.addWidget(self.personal_group_picker, 1)
        self.add_group_button = button("+ Ajouter un groupe", self.ask_add_style_group, True)
        group_actions.addWidget(self.add_group_button)
        self.add_style_button = button("+ Ajouter un style", self.ask_add_style, True)
        group_actions.addWidget(self.add_style_button)
        personal_layout.addLayout(group_actions)
        self.personal_group_stack = QStackedWidget()
        personal_layout.addWidget(self.personal_group_stack, 1)
        self.personal_group_picker.currentIndexChanged.connect(self.personal_group_stack.setCurrentIndex)
        self.ai_tabs.addTab(personal_page, "Styles personnels")
        self.personal_groups = {}
        for group, styles in settings.personal_style_groups().items():
            self.add_style_group(group)
            for name in styles:
                self.add_style(name, settings.style_prompts[name], enabled=name not in settings.disabled_styles, group=group)
        actions = QHBoxLayout()
        actions.addWidget(button("Annuler", self.reject, True))
        actions.addWidget(button("Enregistrer", self.save))
        layout.addLayout(actions)
        for control in self.findChildren(QPushButton):
            control.setMinimumHeight(44)

    def tab(self, tabs, title, heading="", description=""):
        content = QWidget()
        form = QFormLayout(content)
        form.setContentsMargins(22, 24, 22, 22)
        form.setSpacing(16)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        if heading:
            form.addRow(label(heading, "tileValue"))
        if description:
            form.addRow(label(description, "muted"))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        tabs.addTab(scroll, title)
        return form

    def show_update_status(self, message, *, checking=False):
        self.update_status.setText(message)
        self.update_button.setEnabled(not checking)

    def ask_add_style_group(self):
        name, accepted = QInputDialog.getText(self, "Ajouter un groupe", "Nom du groupe")
        if not accepted:
            return
        name = name.strip()
        if not name or len(name) > 60 or any(group.casefold() == name.casefold() for group in self.personal_groups):
            QMessageBox.warning(self, "Nom du groupe", "Choisir un nom unique de 1 à 60 caractères.")
            return
        self.add_style_group(name)
        self.personal_group_picker.setCurrentText(name)

    def add_style_group(self, name):
        tabs = QTabWidget()
        tabs.setUsesScrollButtons(True)
        self.personal_groups[name] = tabs
        self.personal_group_stack.addWidget(tabs)
        self.personal_group_picker.addItem(name)

    def ask_add_style(self):
        group = self.personal_group_picker.currentText()
        name, accepted = QInputDialog.getText(self, "Ajouter un style", "Nom du style (ex. Années 80) :")
        if accepted:
            name = name.strip()
            if not name or len(name) > 60 or fixed_style_name(name) or any(
                row.name.text().strip().casefold() == name.casefold() for row in self.style_editors
            ):
                QMessageBox.warning(self, "Nom du style", "Choisir un nom unique de 1 à 60 caractères, non réservé.")
                return
            editor = self.add_style(name, RETRO_PROMPT if name.casefold() == "années 80" else "", group=group)
            self.personal_groups[group].setCurrentWidget(editor.page)

    def add_style(self, name, prompt, *, enabled=True, group=DEFAULT_STYLE_GROUP):
        fixed = group is None
        tabs = self.fixed_style_tabs if fixed else self.personal_groups[group]
        form = self.tab(tabs, name)
        page = tabs.widget(tabs.count() - 1)
        name_edit = QLineEdit(name)
        name_edit.setMaxLength(60)
        name_edit.setReadOnly(fixed)
        availability = QPushButton("Activé" if enabled else "Désactivé")
        availability.setObjectName("styleAvailability")
        availability.setAccessibleName("Proposer ce style aux invités")
        availability.setCursor(Qt.CursorShape.PointingHandCursor)
        availability.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        availability.setMinimumWidth(140)
        availability.setMinimumHeight(44)
        availability.setAutoDefault(False)
        availability.setCheckable(True)
        availability.setChecked(enabled)
        availability.toggled.connect(lambda checked: availability.setText("Activé" if checked else "Désactivé"))
        prompt_edit = QTextEdit()
        prompt_edit.setAcceptRichText(False)
        prompt_edit.setPlainText(prompt)
        prompt_edit.setMinimumHeight(190)
        prompt_edit.setReadOnly(fixed)
        prompt_edit.setPlaceholderText("Décrivez la transformation à appliquer à la photo…")
        form.addRow("Nom du style", name_edit)
        actions = QHBoxLayout()
        actions.addWidget(availability)
        actions.addStretch()
        form.addRow("Pour les invités", actions)
        if fixed:
            self.fixed_availability[name] = availability
            actions.addWidget(button("Tester sur une photo", lambda: self.open_ai_test(name)))
            form.addRow("Prompt verrouillé", prompt_edit)
            return
        row = StyleEditor(page, name_edit, prompt_edit, availability, group)
        self.style_editors.append(row)
        actions.addWidget(button("Tester sur une photo", lambda: self.open_ai_test(
            name_edit.text().strip() or "Sans nom", prompt_edit.toPlainText().strip())))
        actions.addWidget(button("Supprimer ce style", lambda: self.remove_style(row), True))
        form.addRow("Prompt", prompt_edit)
        name_edit.textChanged.connect(lambda text: tabs.setTabText(tabs.indexOf(page), text.strip() or "Sans nom"))
        for control in page.findChildren(QPushButton):
            control.setMinimumHeight(44)
        return row

    def remove_style(self, row):
        if row not in self.style_editors:
            return
        if QMessageBox.question(self, "Supprimer le style", "Supprimer « " + row.name.text() + " » ?") != QMessageBox.StandardButton.Yes:
            return
        self.style_editors.remove(row)
        tabs = self.personal_groups[row.group]
        tabs.removeTab(tabs.indexOf(row.page))
        row.page.deleteLater()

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
            message = 'IA locale indisponible sur Linux. Sélectionner OpenAI.' if platforms.is_linux() else (
                ('Moteur local installé.' if installed else 'À installer : windows/Installer_IA_locale.cmd')
                + '\nTraitement sur ce PC, sans clé API. Qualité et vitesse à tester sur la RX580.')
            self.local_status.setText(message)

    def open_ai_test(self, style_name="Manga", prompt=None):
        if self.jobs:
            return
        try:
            if prompt is not None and fixed_style_name(style_name):
                raise ValueError("Ce nom est réservé à un style fixe.")
            settings = self.collect(test_prompt=FIXED_STYLE_PROMPTS[style_name] if prompt is None else prompt)
            key = ""
            if settings.ai_provider == "local":
                if not local_ready():
                    message = ('IA locale indisponible sur Linux. Sélectionner OpenAI.' if platforms.is_linux() else
                               'Lancer windows/Installer_IA_locale.cmd avant de tester ce style.')
                    QMessageBox.information(self, "Moteur local indisponible", message)
                    return
            else:
                key = self.key.text().strip() or get_api_key("openai")
                if not key:
                    QMessageBox.information(self, "Clé API nécessaire", "Coller la clé OpenAI dans Paramètres IA avant de lancer le test.")
                    return
            AITestDialog(settings, key, self, style_name=style_name).exec()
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

    def refresh_events(self):
        with QSignalBlocker(self.event_picker):
            self.event_picker.clear()
            for key, event in self.value.events.items():
                self.event_picker.addItem(event.name, key)
            self.event_picker.setCurrentIndex(self.event_picker.findData(self.value.active_event))
        self.remove_event_button.setEnabled(len(self.value.events) > 1)
        self.update_event_folder()

    def selected_event_folder(self):
        event = self.value.events[self.value.active_event]
        return event_output_path(self.output.text().strip(), event.name)

    def update_event_folder(self):
        self.event_folder.setText(str(self.selected_event_folder()))

    def read_event_controls(self, value):
        value.output_dir = self.output.text().strip()
        value.template = self.template.text().strip()
        value.home_image = self.home_image.text().strip()
        value.orientation = self.orientation.currentData()
        value.paper_format = self.paper_format.currentData()
        value.remember_event()

    def show_event(self, key):
        self.value.activate_event(key)
        self.output.setText(self.value.output_dir)
        self.template.setText(self.value.template)
        self.home_image.setText(self.value.home_image)
        self.orientation.setCurrentIndex(self.orientation.findData(self.value.orientation))
        self.paper_format.setCurrentIndex(self.paper_format.findData(self.value.paper_format))
        self.update_event_folder()
        self.reset_template_preview()

    def switch_event(self):
        key = self.event_picker.currentData()
        if key is not None and key != self.value.active_event:
            self.read_event_controls(self.value)
            self.show_event(key)

    def ask_event_name(self, title, current=""):
        name, accepted = QInputDialog.getText(self, title, "Nom de l’événement", text=current)
        if not accepted:
            return ""
        name = name.strip()
        if not 1 <= len(name) <= 60:
            QMessageBox.warning(self, title, "Saisis un nom de 1 à 60 caractères.")
            return ""
        if name.casefold() != current.casefold() and any(
                name.casefold() == event.name.casefold() for event in self.value.events.values()):
            QMessageBox.warning(self, title, "Ce nom est déjà utilisé.")
            return ""
        return name

    def add_event(self):
        name = self.ask_event_name("Nouvel événement")
        if not name:
            return
        self.read_event_controls(self.value)
        key = uuid4().hex
        self.value.events[key] = EventSettings(name, output_dir=self.value.output_dir,
                                              orientation=self.value.orientation, paper_format=self.value.paper_format)
        self.show_event(key)
        self.refresh_events()

    def rename_event(self):
        event = self.value.events[self.value.active_event]
        name = self.ask_event_name("Renommer l’événement", event.name)
        if name:
            event.name = name
            self.refresh_events()

    def remove_event(self):
        if len(self.value.events) <= 1:
            return
        key = self.value.active_event
        answer = QMessageBox.question(self, "Retirer l’événement",
                                      f"Retirer « {self.value.events[key].name} » de la liste ? "
                                      "Ses fichiers restent dans leurs dossiers.",
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer == QMessageBox.StandardButton.Yes:
            del self.value.events[key]
            self.show_event(next(iter(self.value.events)))
            self.refresh_events()

    def open_event_folder(self):
        path = self.selected_event_folder()
        if not path.is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(path.resolve()))):
            QMessageBox.information(self, "Dossier de l’événement",
                                    "Vérifie le chemin ou enregistre l’événement pour créer son dossier.")

    def collect(self, test_prompt=None):
        value = copy.deepcopy(self.value)
        value.camera = self.camera.currentData()
        value.webcam_index = self.webcam.value()
        self.read_canon_controls(value)
        value.simulation_image = self.photo.text().strip()
        value.mode = self.mode.currentData()
        value.countdown = self.countdown.value()
        value.return_seconds = self.return_seconds.value()
        value.auto_transform = self.auto_transform.isChecked()
        value.ai_provider = self.provider.currentData()
        value.openai_model = self.openai_model.text().strip()
        value.openai_quality = self.openai_quality.currentData()
        value.openai_size = self.openai_size.currentData()
        value.local_resolution = self.local_resolution.currentData()
        value.local_steps = self.local_steps.value()
        if test_prompt is not None:
            value.prompt = test_prompt
        else:
            value.style_prompts = {}
            value.style_groups = {group: [] for group in self.personal_groups}
            value.disabled_styles = [name for name, control in self.fixed_availability.items() if not control.isChecked()]
            names = set()
            for row in self.style_editors:
                name = row.name.text().strip()
                if name.casefold() in names:
                    raise ValueError("Chaque style doit avoir un nom différent.")
                if fixed_style_name(name):
                    raise ValueError("Ce nom est réservé à un style fixe.")
                names.add(name.casefold())
                value.style_prompts[name] = row.prompt.toPlainText().strip()
                value.style_groups[row.group].append(name)
                if not row.availability.isChecked():
                    value.disabled_styles.append(name)
        self.read_event_controls(value)
        value.printer = self.printer.currentData()
        value.printer_profile = "dnp_ds620"
        value.copies, value.auto_print = self.copies.value(), self.auto.isChecked()
        value.print_original_with_ai = self.print_original_with_ai.isChecked()
        value.validate()
        return value

    def preview_image(self, value):
        photo = open_photo(value.simulation_image) if value.simulation_image else demo_photo()
        return compose(photo, value, preview=True)

    def reset_template_preview(self):
        self.template_format.setText(f"{self.paper_format.currentText()} · {self.orientation.currentText()}")
        template = self.template.text().strip()
        filename = Path(template).name
        if template and Path(template).parent == data_dir() / "assets":
            filename = re.sub(r"^[0-9a-f]{32}_", "", filename)
            if re.fullmatch(r"[0-9a-f]{32}\.png", filename):
                filename = "Cadre PNG enregistré"
        self.event_template.setText(filename or "Aucun cadre sélectionné")
        self.event_template.setToolTip(template)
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
            self.save_event_assets(value)
            value.simulation_image = self.import_asset(value.simulation_image)
            if self.key.text().strip():
                save_api_key(self.key.text(), "openai")
            value.save()
            self.value = value
            self.accept()
        except Exception as exc:
            QMessageBox.warning(self, "Paramètres non enregistrés", str(exc))

    def save_event_assets(self, value):
        for key, event in value.events.items():
            before = self.original_events.get(key)
            if event.home_image and (key == value.active_event or before is None or event.home_image != before.home_image):
                try:
                    read_home_image(event.home_image)
                except ValueError as exc:
                    raise ValueError(f"{event.name} · {exc}") from exc
            if (event.template and key != value.active_event and
                    (before is None or (event.template, event.paper_format, event.orientation) !=
                     (before.template, before.paper_format, before.orientation))):
                try:
                    load_print_frame(event, preview=True)
                except (OSError, ValueError) as exc:
                    raise ValueError(f"{event.name} · {exc}") from exc
        assets = {}
        for key, event in value.events.items():
            before = self.original_events.get(key)
            active_or_new = key == value.active_event or before is None
            if active_or_new or (event.output_dir, event.name) != (before.output_dir, before.name):
                create_event_folders(event.output_path())
            for name in ("template", "home_image"):
                path = getattr(event, name)
                if path and (active_or_new or path != getattr(before, name)):
                    if path not in assets:
                        assets[path] = self.import_asset(path)
                    setattr(event, name, assets[path])
        value.activate_event(value.active_event)

    def import_asset(self, path):
        folder = data_dir() / "assets"
        if not path or Path(path).parent == folder:
            return path
        folder.mkdir(parents=True, exist_ok=True)
        source = Path(path)
        name = source.stem[:100].rstrip(" .") or "image"
        target = folder / f"{uuid4().hex}_{name}{source.suffix.lower()}"
        shutil.copy2(path, target)
        return str(target)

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
        self.printer_check_button.setEnabled(True)
        job.deleteLater()

    def open_support(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            QMessageBox.information(self, 'Page du fabricant', 'Ouvrir cette adresse :\n' + url)

    def refresh_printers(self):
        self.fill_printers(self.printer.currentData())
        self.printer_status.clear()

    def fill_printers(self, current):
        names = printer_names()
        missing = current if current and current not in names else ''
        if missing:
            prompt = 'File sélectionnée indisponible'
        elif not names:
            prompt = 'Aucune DNP DS620 détectée'
        else:
            prompt = 'Choisir une DNP DS620'
        self.printer.clear()
        self.printer.addItem(prompt, missing)
        for name in names:
            self.printer.addItem(name, name)
        if current in names:
            self.printer.setCurrentIndex(self.printer.findData(current))

    def update_camera_source(self):
        source = self.camera.currentData()
        for control, field_label, wanted in self.camera_fields:
            visible = source == wanted or (source == 'auto' and wanted in {'canon', 'simulation'})
            if platforms.is_linux() and control in (self.canon_sdk_row, self.canon_link, *self.canon_exposure.values()):
                visible = False
            control.setVisible(visible)
            if field_label is not None:
                field_label.setVisible(visible)
        self.canon_preview.setVisible(source in {'canon', 'auto'} and not self.canon_preview.image.isNull())

    def check_printer(self):
        if self.jobs:
            return
        value = copy.deepcopy(self.value)
        value.printer = self.printer.currentData()
        value.printer_profile = "dnp_ds620"
        value.paper_format = self.paper_format.currentData()
        self.printer_check_button.setEnabled(False)
        self.printer_status.setText('Vérification du pilote…')
        job = Job(lambda: printer_diagnostic(value), self)
        self.jobs.append(job)
        job.succeeded.connect(lambda text: self.printer_status.setText(str(text)))
        job.failed.connect(lambda text: self.printer_status.setText('Vérification interrompue : ' + text))
        job.finished.connect(lambda: self.finish_job(job))
        job.start()

    def read_canon_controls(self, value):
        value.canon_sdk_dir = self.canon_sdk.text().strip()
        value.canon_live_view = self.canon_live_view.isChecked()
        value.canon_wired_flash = self.canon_wired_flash.isChecked()
        value.canon_autofocus = self.canon_autofocus.isChecked()
        value.canon_rotation = self.canon_rotation.currentData()
        value.canon_exposure = {name: control.currentData() for name, control in self.canon_exposure.items()
                                if control.currentData() is not None}

    def update_canon_live_view(self, enabled):
        self.canon_wired_flash.setEnabled(enabled)
        self.canon_test_button.setText('Tester le Canon — aperçu sans déclencher' if enabled
                                       else 'Tester la connexion Canon')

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
        self.canon_status.setText('Connexion au Canon…')
        self.canon_preview.hide()

        def work():
            camera = open_canon(value)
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
