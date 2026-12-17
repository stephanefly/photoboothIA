import argparse
import copy
import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys

from PySide6.QtCore import QElapsedTimer, QEvent, QTimer, Qt
from PySide6.QtGui import QIcon, QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QGridLayout, QHBoxLayout, QMainWindow,
                              QMessageBox, QProgressBar, QScrollArea, QStackedWidget, QVBoxLayout, QWidget)

from .camera import CameraThread
from .config import Settings, data_dir, get_api_key
from .desktop_update_ui import DesktopUpdateController
from .desktop_updates import installed_app
from .gallery_ui import GalleryPage
from .images import open_photo, rotate_photo, template_photo_slots
from .local_ai import local_ready
from .instance import acquire_app_lock
from .printing import print_image
from .settings_ui import SettingsDialog
from .widgets import (ElapsedTimeLabel, HomeSurface, ImageView, Job, PrintCopiesDialog, STYLESHEET, StudioSurface, button,
                      header_button, header_icon, label, load_brand_fonts, panel, pil_qimage, restyle, show_diagnostic)
from .workflow import create_series, create_session, finish_session, write_print_receipt
from .windows_shortcuts import repair_update_shortcut
from . import platforms


class BoothWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.canon_session = False
        self.setWindowTitle("MySelfieAI · MySelfieBooth")
        self.setMinimumSize(900, 650)
        self.resize(1200, 800)
        self.jobs = []
        self.camera_thread = None
        self.busy = False
        self.quitting = False
        self.session = None
        self.pending_photo = None
        self.capture_total = 1
        self.series_captures = []
        self.series_retake = None
        self.next_capture_pending = False
        self.manga = False
        self.session_prompt = self.settings.prompt
        self.print_state = "idle"
        self.print_copies = self.settings.copies
        self.pending_prints = []
        self.copy_dialog = None
        self.uncertain_reprints = set()
        self.page_name = "home"
        self.remaining = 0
        self.page_tap_guard = QElapsedTimer()
        self.countdown_timer = QTimer(self)
        self.countdown_timer.timeout.connect(self.tick_countdown)
        self.return_timer = QTimer(self)
        self.return_timer.setSingleShot(True)
        self.return_timer.timeout.connect(self.go_home)
        self.quit_timer = QTimer(self)
        self.quit_timer.setInterval(100)
        self.quit_timer.timeout.connect(self.finish_quit)
        self.desktop_updates = DesktopUpdateController(self) if installed_app() is not None else None

        root = StudioSurface()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 16, 24, 14)
        layout.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(10)
        mark = label("MS", "brandMark", True)
        mark.setFixedSize(42, 42)
        header.addWidget(mark)
        header.addWidget(label("MYSELFIEBOOTH", "brand"))
        header.addStretch()
        self.home_button = header_button("home", "Accueil", self.go_home)
        self.gear = header_button("settings", "Paramètres", self.open_settings)
        self.gear.setToolTip("Paramètres opérateur")
        self.window_button = header_button("fullscreen", "Plein écran", self.toggle_fullscreen)
        self.window_button.setToolTip("Plein écran (F11)")
        self.minimize_button = header_button("minimize", "Réduire", self.showMinimized)
        self.minimize_button.setToolTip("Réduire dans la barre des tâches sans quitter")
        self.quit_button = header_button("close", "Quitter", self.request_quit)
        for control in (self.home_button, self.gear, self.window_button, self.minimize_button, self.quit_button):
            header.addWidget(control)
        layout.addLayout(header)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.pages = {}
        self.build_home()
        self.gallery = GalleryPage(self.run_job)
        self.gallery.reprint_requested.connect(self.choose_gallery_copies)
        self.pages["gallery"] = self.stack.addWidget(self.gallery)
        self.build_choice()
        self.build_capture()
        self.build_photo_review()
        self.build_series_review()
        self.build_processing()
        self.build_result()
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)
        self.refresh_settings()
        self.show_page("home")

    def page(self, name, widget=None):
        if widget is None:
            widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(0, 10, 0, 8)
        self.pages[name] = self.stack.addWidget(widget)
        return layout

    def build_home(self):
        self.start_button = button("Commencer", self.begin)
        self.start_button.setObjectName("guestButton")
        self.start_button.setFixedSize(540, 150)
        self.start_button.installEventFilter(self)
        self.home_surface = HomeSurface(self.start_button)
        page = self.page("home", self.home_surface)
        page.setContentsMargins(0, 10, 0, 20)
        self.gallery_button = button("Galerie", self.open_gallery, True)
        self.gallery_button.setFixedSize(248, 64)
        self.gallery_button.installEventFilter(self)
        page.addSpacing(self.gallery_button.height() + page.spacing())
        page.addStretch()
        page.addWidget(self.start_button, 0, Qt.AlignmentFlag.AlignHCenter)
        self.home_notice = label("", "homeNotice", True)
        self.home_notice.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        page.addWidget(self.home_notice)
        page.addStretch()
        page.addWidget(self.gallery_button, 0, Qt.AlignmentFlag.AlignHCenter)

    def open_gallery(self):
        if self.busy or self.quitting or self.page_name != "home":
            return
        self.show_page("gallery")
        self.gallery.load(copy.deepcopy(self.settings))

    def build_choice(self):
        page = self.page("choice")
        page.addStretch()
        self.choice_scroll = QScrollArea()
        self.choice_scroll.setWidgetResizable(True)
        self.choice_scroll.setMinimumHeight(240)
        choices = QWidget()
        self.choice_grid = QGridLayout(choices)
        self.choice_grid.setContentsMargins(0, 0, 0, 0)
        self.choice_grid.setSpacing(24)
        self.choice_scroll.setWidget(choices)
        self.classic_button = button("Classique", lambda: self.start_camera(False), True)
        self.classic_button.setObjectName("guestButton")
        self.classic_button.setMinimumSize(320, 220)
        self.classic_button.installEventFilter(self)
        self.choice_grid.addWidget(self.classic_button, 0, 0)
        self.style_buttons = []
        self._choice_styles = None
        page.addWidget(self.choice_scroll, 1)
        self.choice_note = label("", "muted", True)
        page.addWidget(self.choice_note)
        page.addStretch()

    def build_capture(self):
        page = self.page("capture")
        self.live = ImageView()
        page.addWidget(self.live, 1)
        self.canon_status = label('', 'muted', True)
        self.canon_status.setWordWrap(True)
        self.canon_status.hide()
        page.addWidget(self.canon_status)
        overlay = QVBoxLayout(self.live)
        self.count_label = label("", "countdown", True)
        self.count_label.hide()
        overlay.addWidget(self.count_label, 0, Qt.AlignmentFlag.AlignCenter)
        self.shutter_button = button("Prendre la photo", self.start_countdown)
        self.shutter_button.setObjectName("guestButton")
        self.shutter_button.setFixedSize(540, 100)
        page.addWidget(self.shutter_button, 0, Qt.AlignmentFlag.AlignHCenter)

    def build_photo_review(self):
        page = self.page("photo_review")
        self.original_preview = ImageView(framed=False)
        page.addWidget(self.original_preview, 1)
        actions = QHBoxLayout()
        actions.setSpacing(18)
        self.retake_button = button("Reprendre la photo", self.open_camera, True)
        self.transform_button = button("Valider et transformer", self.validate_photo)
        for control in (self.retake_button, self.transform_button):
            control.setObjectName("guestButton")
            control.setProperty("compact", True)
            control.setMinimumHeight(100)
            actions.addWidget(control, 1)
        page.addLayout(actions)

    def build_series_review(self):
        page = self.page("series_review")
        page.addWidget(label("Vérifiez vos photos", "title", True))
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        cards = QWidget()
        self.series_grid = QGridLayout(cards)
        self.series_grid.setSpacing(14)
        self.series_grid.setAlignment(Qt.AlignmentFlag.AlignTop)
        scroll.setWidget(cards)
        page.addWidget(scroll, 1)
        self.series_retake_buttons = []
        self.series_validate_button = button("Valider le tirage", self.validate_series)
        self.series_validate_button.setObjectName("guestButton")
        self.series_validate_button.setProperty("compact", True)
        self.series_validate_button.setMinimumHeight(90)
        page.addWidget(self.series_validate_button)

    def clear_series_review(self):
        while self.series_grid.count():
            card = self.series_grid.takeAt(0).widget()
            card.hide()
            card.deleteLater()
        self.series_retake_buttons.clear()

    def build_processing(self):
        page = self.page("processing")
        page.addStretch()
        card, content = panel()
        card.setMaximumWidth(760)
        card.setMinimumWidth(540)
        self.processing_title = label("Préparation…", "title", True)
        content.addWidget(self.processing_title)
        self.processing_note = label("", "muted", True)
        content.addWidget(self.processing_note)
        self.processing_clock = ElapsedTimeLabel()
        content.addWidget(self.processing_clock)
        progress = QProgressBar()
        progress.setRange(0, 0)
        progress.setTextVisible(False)
        progress.setMaximumHeight(12)
        content.addWidget(progress)
        page.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        page.addStretch()

    def build_result(self):
        page = self.page("result")
        self.result_image = ImageView()
        page.addWidget(self.result_image, 1)
        self.result_duration = label("", "muted", True)
        self.result_duration.hide()
        page.addWidget(self.result_duration)
        self.result_status = label("", "status", True)
        notice = QHBoxLayout()
        notice.addWidget(self.result_status, 1)
        self.details_button = button("Détails", self.show_ai_details, True)
        self.details_button.setObjectName("chromeButton")
        self.details_button.setMinimumHeight(48)
        self.details_button.hide()
        notice.addWidget(self.details_button)
        page.addLayout(notice)
        controls = QWidget()
        controls.setMinimumWidth(816)
        controls.setMaximumWidth(1080)
        actions = self.result_actions = QGridLayout(controls)
        actions.setContentsMargins(0, 0, 0, 0)
        actions.setSpacing(18)
        actions.setColumnStretch(0, 1)
        actions.setColumnStretch(1, 1)
        self.retry_ai = button("Réessayer l’IA", lambda: self.process_existing(False))
        self.keep_photo = button("Garder l’original", lambda: self.process_existing(True), True)
        self.print_button = button("Imprimer", self.choose_print_copies)
        self.restart_button = button("Terminer", self.go_home, True)
        for control in [self.print_button, self.retry_ai, self.keep_photo, self.restart_button]:
            control.setObjectName("guestButton")
            control.setProperty("compact", True)
            control.setMinimumSize(260, 100)
        self.print_button.setMinimumWidth(288)
        actions.addWidget(self.print_button, 0, 0)
        actions.addWidget(self.retry_ai, 0, 0)
        actions.addWidget(self.keep_photo, 0, 1)
        actions.addWidget(self.restart_button, 0, 1)
        for control in (self.retry_ai, self.keep_photo):
            control.hide()
        page.addWidget(controls, 0, Qt.AlignmentFlag.AlignHCenter)

    def show_page(self, name):
        if name != self.page_name and name in {"home", "choice"}:
            self.page_tap_guard.start()
        if self.page_name == "photo_review" and name != "photo_review":
            self.pending_photo = None
            self.original_preview.set_image(QImage())
        self.page_name = name
        self.centralWidget().set_home(name == "home")
        self.stack.setCurrentIndex(self.pages[name])
        self.gear.setEnabled(not self.busy and name not in {"capture", "photo_review", "series_review", "processing"})
        self.home_button.setEnabled(not self.busy)

    def refresh_settings(self):
        studio = self.centralWidget()
        studio.set_home_image(self.settings.home_image)
        self.home_surface.set_logo_visible(studio.home_image.isNull())
        key_available = (local_ready() if self.settings.ai_provider == "local" else
                         self.settings.ai_provider == "simulation" or bool(get_api_key(self.settings.ai_provider)))
        styles = self.settings.available_styles()
        if list(styles) != self._choice_styles:
            for control in self.style_buttons:
                self.choice_grid.removeWidget(control)
                control.deleteLater()
            self.style_buttons = []
            for index, name in enumerate(styles, 1):
                control = button(name, lambda checked=False, name=name: self.start_camera(True, name))
                control.setObjectName("guestButton")
                control.setMinimumSize(320, 220)
                control.installEventFilter(self)
                control.setToolTip(name)
                control.setAccessibleName(name)
                control.ensurePolished()
                control.setText(control.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight, 260))
                self.choice_grid.addWidget(control, index // 2, index % 2)
                self.style_buttons.append(control)
            self._choice_styles = list(styles)
            self.manga_button = next(iter(self.style_buttons), None)
        for control in self.style_buttons:
            control.setEnabled(key_available)
        self.choice_note.setText(
            "Démo · sans IA"
            if self.settings.ai_provider == "simulation" else
            "Transformation sur ce PC" if self.settings.ai_provider == "local" and key_available else
            "Photo envoyée à l’IA" if key_available else
            "Manga indisponible · styles IA : voir les paramètres"
        )
        testing = self.settings.camera == "simulation" or (
            bool(styles) and self.settings.mode != "classique" and self.settings.ai_provider == "simulation")
        self.home_notice.setText("Mode test" if testing else "")
        self.home_notice.setVisible(testing)

    def eventFilter(self, watched, event):
        if (event.type() in {
                QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick, QEvent.Type.TouchBegin}
                and self.page_tap_guard.isValid()
                and self.page_tap_guard.elapsed() < max(500, QApplication.doubleClickInterval())):
            # Le deuxième appui peut arriver sur un bouton de l’écran qui vient de s’ouvrir.
            return True
        return super().eventFilter(watched, event)

    def begin(self):
        if self.page_name != "home" or self.busy or self.quitting or self.camera_thread is not None:
            return
        self.refresh_settings()  # Actualiser la disponibilité de la clé avant la session.
        self.session = None
        self.print_state = "idle"
        if self.settings.mode == "classique" or not self.style_buttons:
            self.start_camera(False)
        else:
            self.classic_button.setVisible(self.settings.mode != "manga")
            self.show_page("choice")

    def start_camera(self, manga, style=None):
        if self.busy or self.quitting or self.camera_thread is not None:
            return
        prompt = self.settings.prompt
        if manga:
            styles = self.settings.available_styles()
            if style is None:
                style = next(iter(styles), None)
            if style not in styles:
                return
            prompt = styles[style]
        if manga and self.settings.ai_provider == "local" and not local_ready():
            message = ('IA locale indisponible sur Linux. Sélectionner OpenAI.' if platforms.is_linux() else
                       'Lancer windows/Installer_IA_locale.cmd avant de choisir le mode manga.')
            QMessageBox.warning(self, "Moteur local indisponible", message)
            return
        if manga and self.settings.ai_provider in {"openai", "gemini"} and not get_api_key(self.settings.ai_provider):
            QMessageBox.warning(self, "Manga indisponible", "Ajouter une clé API dans les paramètres. Le mode classique reste disponible.")
            return
        self.manga = manga
        self.session_prompt = prompt
        try:
            self.capture_total = len(template_photo_slots(self.settings)) or 1
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self, "Cadre d’impression", str(exc))
            return
        self.series_captures.clear()
        self.series_retake = None
        self.open_camera()

    def open_camera(self):
        if self.busy or self.quitting or self.camera_thread is not None:
            return
        self.return_timer.stop()
        self.shutter_button.setEnabled(False)
        shot = self.series_retake if self.series_retake is not None else len(self.series_captures)
        self.shutter_button.setText(f"Prendre la photo {shot + 1} / {self.capture_total}"
                                    if self.capture_total > 1 else "Prendre la photo")
        self.shutter_button.setToolTip("")
        self.live.placeholder = ("Aperçu désactivé" if self.settings.camera == "canon"
                                 and not self.settings.canon_live_view else "Ouverture de la caméra…")
        self.live.set_image(QImage())
        self.canon_status.hide()
        self.canon_session = False
        self.count_label.hide()
        self.show_page("capture")
        thread = CameraThread(copy.deepcopy(self.settings), self)
        self.camera_thread = thread
        thread.preview.connect(self.on_preview)
        thread.ready.connect(self.camera_ready)
        thread.reconnecting.connect(self.camera_reconnecting)
        thread.canon_status.connect(self.show_canon_status)
        thread.auto_simulation.connect(self.show_auto_simulation)
        thread.captured.connect(self.on_captured)
        thread.failed.connect(self.camera_failed)
        thread.finished.connect(lambda: self.camera_finished(thread))
        thread.start()

    def on_preview(self, image):
        if self.page_name == "capture":
            self.live.set_image(image)

    def camera_ready(self):
        if self.page_name == "capture" and not self.busy:
            self.count_label.hide()
            self.shutter_button.setToolTip('')
            self.shutter_button.setEnabled(True)
            if self.series_captures:
                self.start_countdown()

    def show_canon_status(self, model, preview_note, live_view):
        if self.page_name != 'capture':
            return
        self.canon_session = True
        self.canon_status.setText(f'{model} · {preview_note}')
        self.canon_status.show()
        if not live_view:
            self.live.placeholder = 'Aperçu indisponible' if 'indisponible' in preview_note else preview_note
            self.live.set_image(QImage())

    def show_auto_simulation(self):
        if self.page_name == 'capture':
            self.canon_status.setText('Simulation · SDK Canon introuvable')
            self.canon_status.show()

    def camera_reconnecting(self, message):
        if self.quitting or self.page_name != "capture":
            return
        self.countdown_timer.stop()
        self.busy = False
        self.shutter_button.setEnabled(False)
        self.live.set_image(QImage())
        self.canon_status.setText(message)
        self.canon_status.show()
        self.count_label.setText("Reconnexion Canon…")
        restyle(self.count_label, "counting", False)
        self.count_label.show()
        self.shutter_button.setToolTip(message)
        self.show_page("capture")

    def camera_finished(self, thread):
        if self.camera_thread is thread:
            self.camera_thread = None
            self.retake_button.setEnabled(True)
            for control in self.series_retake_buttons:
                control.setEnabled(True)
        self.start_button.setEnabled(True)
        thread.deleteLater()
        if self.next_capture_pending:
            self.open_next_capture()
        elif self.series_retake is not None and self.page_name == "capture" and not self.quitting:
            self.series_retake = None
            self.busy = False
            self.show_page("series_review")
            self.arm_return()

    def open_next_capture(self):
        self.next_capture_pending = False
        self.busy = False
        if not self.quitting:
            self.open_camera()

    def camera_failed(self, message):
        if self.quitting:
            return
        if self.page_name == "capture":
            self.countdown_timer.stop()
            self.busy = False
            self.shutter_button.setEnabled(False)
            self.count_label.setText("Caméra indisponible")
            restyle(self.count_label, "counting", False)
            self.count_label.show()
            self.show_page("capture")
        QMessageBox.warning(self, "Caméra", message)

    def start_countdown(self):
        if self.busy or not self.camera_thread or not self.camera_thread.isRunning():
            return
        self.busy = True
        self.home_button.setEnabled(False)
        self.shutter_button.setEnabled(False)
        self.remaining = self.settings.countdown
        restyle(self.count_label, "counting", True)
        self.count_label.setText(str(self.remaining))
        self.count_label.show()
        self.countdown_timer.start(1000)

    def tick_countdown(self):
        self.remaining -= 1
        if self.remaining > 0:
            self.count_label.setText(str(self.remaining))
        else:
            self.countdown_timer.stop()
            restyle(self.count_label, "counting", False)
            self.count_label.setText("Souriez !")
            if self.camera_thread:
                self.camera_thread.shutter.set()

    def on_captured(self, photo_bytes):
        self.countdown_timer.stop()
        self.shutter_button.setEnabled(False)
        settings = self.capture_settings()
        if self.capture_total > 1:
            if not self.quitting:
                self.accept_series_capture(photo_bytes, settings.capture_rotation())
            return
        if self.manga and not settings.auto_transform:
            if not self.quitting:
                self.prepare_photo_review(photo_bytes, settings.capture_rotation())
            return
        if self.quitting:
            # Si le déclenchement vient juste d'avoir eu lieu, conserver l'original
            # avant de fermer, sans démarrer de nouvel appel IA.
            self.busy = True
            self.run_job(lambda: create_session(photo_bytes, settings), self.on_processed, self.processing_failed)
            return
        self.process_capture(photo_bytes, settings)

    def start_preview_preparation(self):
        self.busy = True
        self.processing_title.setText("Préparation de l’aperçu…")
        self.processing_note.hide()
        self.processing_clock.reset()
        self.show_page("processing")

    def prepare_photo_review(self, photo_bytes, rotation):
        self.start_preview_preparation()

        def preview():
            photo = rotate_photo(open_photo(photo_bytes), rotation)
            photo.thumbnail((1920, 1920))
            return pil_qimage(photo)

        self.run_job(preview, lambda image: self.show_photo_review(photo_bytes, image), self.processing_failed)

    def show_photo_review(self, photo_bytes, image):
        self.busy = False
        if self.quitting:
            return
        self.pending_photo = photo_bytes
        self.original_preview.set_image(image)
        self.retake_button.setEnabled(self.camera_thread is None)
        self.show_page("photo_review")
        self.arm_return()

    def validate_photo(self):
        if self.page_name != "photo_review" or self.busy or self.quitting or self.pending_photo is None:
            return
        self.process_capture(self.pending_photo, self.capture_settings())

    def accept_series_capture(self, photo_bytes, rotation):
        capture = (photo_bytes, rotation)
        if self.series_retake is None:
            self.series_captures.append(capture)
        else:
            self.series_captures[self.series_retake] = capture
            self.series_retake = None
        if len(self.series_captures) < self.capture_total:
            self.busy = True
            self.show_page("capture")
            self.count_label.setText("Préparation de la photo suivante…")
            self.count_label.show()
            self.next_capture_pending = True
            if self.camera_thread is None:
                self.open_next_capture()
            return
        self.prepare_series_review()

    def prepare_series_review(self):
        self.start_preview_preparation()
        captures = tuple(self.series_captures)

        def previews():
            images = []
            for photo_bytes, rotation in captures:
                photo = rotate_photo(open_photo(photo_bytes), rotation)
                photo.thumbnail((640, 640))
                images.append(pil_qimage(photo))
            return images

        self.run_job(previews, self.show_series_review, self.processing_failed)

    def show_series_review(self, images):
        self.busy = False
        if self.quitting:
            return
        self.clear_series_review()
        columns = min(3, len(images))
        for index, image in enumerate(images):
            card, content = panel(compact=True)
            preview = ImageView(framed=False)
            preview.setMinimumHeight(240)
            preview.set_image(image)
            content.addWidget(preview, 1)
            control = button(f"Reprendre la photo {index + 1}",
                             lambda checked=False, index=index: self.retake_series_photo(index), True)
            control.setMinimumHeight(64)
            control.setEnabled(self.camera_thread is None)
            content.addWidget(control)
            self.series_retake_buttons.append(control)
            self.series_grid.addWidget(card, index // columns, index % columns)
        self.series_validate_button.setText("Valider et transformer" if self.manga else "Valider le tirage")
        self.show_page("series_review")
        self.arm_return()

    def retake_series_photo(self, index):
        if self.page_name != "series_review" or self.busy or self.quitting or self.camera_thread is not None:
            return
        self.series_retake = index
        self.open_camera()

    def validate_series(self):
        if self.page_name != "series_review" or self.busy or self.quitting:
            return
        captures = tuple(self.series_captures)
        self.series_captures.clear()
        self.clear_series_review()
        self.process_capture(captures[0][0], self.capture_settings(), captures=captures)

    def process_capture(self, photo_bytes, settings, *, captures=()):
        self.start_processing()
        settings.prompt = self.session_prompt
        manga = self.manga
        key = get_api_key(settings.ai_provider) if manga and settings.ai_provider in {"openai", "gemini"} else ""

        def work():
            session = create_series(captures, settings) if captures else create_session(photo_bytes, settings)
            return finish_session(session, settings, manga=manga, key=key)

        self.run_job(work, self.on_processed, self.processing_failed)

    def capture_settings(self):
        settings = copy.deepcopy(self.settings)
        if settings.camera == 'auto':
            settings.camera = 'canon' if self.canon_session else 'simulation'
        return settings

    def start_processing(self):
        self.return_timer.stop()
        self.result_duration.clear()
        self.result_duration.hide()
        self.processing_clock.start()
        self.busy = True
        self.processing_title.setText("Transformation…" if self.manga else "Préparation…")
        simulated = self.manga and self.settings.ai_provider == "simulation"
        local = self.manga and self.settings.ai_provider == "local"
        self.processing_note.setText("Calcul local sur ce PC…" if local else "Démo · sans IA" if simulated else "")
        self.processing_note.setVisible(simulated or local)
        self.show_page("processing")

    def process_existing(self, keep_original):
        if self.busy or self.quitting or not self.session:
            return
        self.start_processing()
        settings = self.capture_settings()
        settings.prompt = self.session_prompt
        key = get_api_key(settings.ai_provider) if settings.ai_provider in {"openai", "gemini"} else ""
        session = self.session
        self.run_job(lambda: finish_session(session, settings, manga=self.manga, key=key, keep_original=keep_original),
                     self.on_processed, self.processing_failed)

    def run_job(self, function, success, failure):
        job = Job(function, self)
        self.jobs.append(job)
        job.succeeded.connect(success, Qt.ConnectionType.QueuedConnection)
        job.failed.connect(failure, Qt.ConnectionType.QueuedConnection)
        job.finished.connect(lambda: self.release_job(job))
        job.start()

    def release_job(self, job):
        self.jobs.remove(job)
        job.deleteLater()

    def on_processed(self, session):
        self.result_duration.setText(self.processing_clock.stop())
        self.result_duration.setVisible(self.processing_clock.elapsed is not None)
        self.session = session
        self.busy = False
        if self.quitting:
            return
        self.print_state = "idle"
        failed = bool(session.ai_error)
        self.details_button.setVisible(failed and bool(session.ai_details))
        restyle(self.result_status, "tone", "error" if failed else "normal")
        self.retry_ai.setVisible(failed)
        self.keep_photo.setVisible(failed)
        self.print_button.setVisible(not failed)
        self.print_copies = self.settings.copies
        self.result_actions.removeWidget(self.restart_button)
        if failed:
            self.result_actions.addWidget(self.restart_button, 1, 0, 1, 2)
        else:
            self.result_actions.addWidget(self.restart_button, 0, 1)
        self.print_button.setEnabled(not failed)
        self.pending_prints = []
        if not failed:
            self.pending_prints.append(session.final)
            if session.original_print is not None:
                self.pending_prints.append(session.original_print)
        self.print_button.setText("Imprimer les deux" if session.original_print else "Imprimer")
        if failed:
            rotation = (session.capture_rotations[0] if session.capture_rotations else
                        self.settings.canon_rotation if self.canon_session else self.settings.capture_rotation())
            self.result_image.set_image(session.original, rotation)
        else:
            self.result_image.set_image(session.final)
        self.result_status.setText(session.ai_error if failed else (
            "Démo · sans IA" if session.simulated else ""))
        self.result_status.setVisible(bool(self.result_status.text()))
        self.show_page("result")
        self.arm_return()
        if self.settings.auto_print and not failed:
            QTimer.singleShot(0, self.submit_print)

    def show_ai_details(self):
        if self.session and self.session.ai_details:
            self.return_timer.stop()
            show_diagnostic(self, self.session.ai_details)
            if self.page_name == "result" and not self.busy and self.print_state != "failed":
                self.arm_return()

    def processing_failed(self, message):
        self.processing_clock.stop()
        self.busy = False
        if self.quitting:
            return
        self.go_home()
        QMessageBox.warning(self, "Traitement interrompu", message + "\nLes fichiers déjà enregistrés restent dans le dossier photos.")

    def can_submit_print(self):
        return (not self.quitting and not self.busy and self.copy_dialog is None
                and self.page_name == "result" and bool(self.pending_prints)
                and self.print_state in {"idle", "failed"})

    def choose_print_copies(self):
        if not self.can_submit_print():
            return
        if self.session.original_print == self.pending_prints[0]:
            self.submit_print()
            return
        was_returning = self.return_timer.isActive()
        self.return_timer.stop()
        dialog = self.copy_dialog = PrintCopiesDialog(self.print_copies, parent=self)
        accepted = dialog.exec()
        self.copy_dialog = None
        copies = dialog.copies
        dialog.deleteLater()
        if accepted:
            self.print_copies = copies
            self.submit_print()
        elif was_returning and self.page_name == "result":
            self.arm_return()

    def submit_print(self):
        if not self.can_submit_print():
            return
        if self.print_state == "failed":
            answer = QMessageBox.question(self, "Vérifier la file d’impression", "Le pilote peut avoir reçu le dernier tirage. Avez-vous vérifié la file avant de réessayer ?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.print_state = "submitting"
        self.busy = True
        self.return_timer.stop()
        self.print_button.setEnabled(False)
        self.restart_button.setEnabled(False)
        self.home_button.setEnabled(False)
        self.gear.setEnabled(False)
        self.result_status.setText("Envoi en cours…")
        self.result_status.show()
        restyle(self.result_status, "tone", "normal")
        settings = copy.deepcopy(self.settings)
        settings.copies = self.print_copies
        session = self.session
        pending_prints = self.pending_prints

        def work():
            target = settings.printer or "DNP DS620 (automatique)"
            write_print_receipt(session, "submitting", target)
            messages = []
            # Seul le worker modifie la file pendant l’envoi. Une reprise saute les tirages déjà envoyés.
            while pending_prints:
                messages.append(str(print_image(pending_prints[0], settings)))
                pending_prints.pop(0)
            try:
                write_print_receipt(session, "submitted", target)
            except OSError:
                logging.warning("Confirmation d’impression non enregistrée.")
            return "\n".join(messages)

        self.run_job(work, self.print_succeeded, self.print_failed)

    def print_succeeded(self, message):
        self.print_state = "submitted"
        self.busy = False
        self.result_status.setText("Envoyé à l’imprimante")
        self.result_status.setToolTip(str(message))
        restyle(self.result_status, "tone", "normal")
        self.print_button.setText("Travail envoyé")
        self.restart_button.setEnabled(True)
        self.show_page("result")
        self.arm_return()

    def print_failed(self, message):
        self.print_state = "failed"
        self.busy = False
        self.result_status.setText("Impression non confirmée. Photo conservée. " + message)
        self.result_status.show()
        restyle(self.result_status, "tone", "error")
        self.print_button.setEnabled(True)
        original_pending = self.pending_prints == [self.session.original_print]
        self.print_button.setText("Réessayer l’original" if original_pending else "Réimprimer")
        self.restart_button.setEnabled(True)
        self.show_page("result")
        # Pas de retour automatique : l'opérateur peut examiner l'incident.

    def choose_gallery_copies(self):
        if self.quitting or self.busy or self.copy_dialog is not None or self.page_name != "gallery":
            return
        photo = self.gallery.current_photo()
        layout = self.gallery.selected_layout
        if photo is None or photo.printable is None or layout is None:
            return
        dialog = self.copy_dialog = PrintCopiesDialog(self.settings.copies, parent=self, reprint_layout=layout)
        accepted = dialog.exec()
        self.copy_dialog = None
        copies = dialog.copies
        paper, orientation = dialog.reprint_settings()
        dialog.deleteLater()
        if not accepted or self.page_name != "gallery" or self.quitting:
            return
        path = photo.printable
        if path in self.uncertain_reprints:
            answer = QMessageBox.question(self, "Vérifier la file d’impression",
                                          "Le pilote peut avoir reçu le travail précédent. "
                                          "Avez-vous vérifié la file avant de réessayer ?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        settings = copy.deepcopy(self.settings)
        settings.copies = copies
        settings.paper_format, settings.orientation = paper, orientation
        self.busy = True
        self.gallery.set_printing(True)
        self.gallery.set_status("Envoi en cours…")
        self.show_page("gallery")
        self.run_job(lambda: print_image(path, settings),
                     lambda message: self.finish_reprint(path),
                     lambda message: self.finish_reprint(path, error=message))

    def finish_reprint(self, path, error=None):
        self.busy = False
        if error is not None:
            self.uncertain_reprints.add(path)
        else:
            self.uncertain_reprints.discard(path)
        if self.quitting:
            return
        self.gallery.set_printing(False)
        self.gallery.set_status("Impression non confirmée. " + error if error is not None
                                else "Envoyé à l’imprimante. Vérifie la sortie papier.",
                                error=error is not None)
        self.show_page("gallery")

    def arm_return(self):
        if not self.quitting:
            self.return_timer.start(self.settings.return_seconds * 1000)

    def go_home(self):
        if self.busy:
            return
        self.processing_clock.reset()
        self.result_duration.clear()
        self.result_duration.hide()
        self.return_timer.stop()
        self.countdown_timer.stop()
        if self.camera_thread and self.camera_thread.isRunning():
            self.camera_thread.stop()
            self.start_button.setEnabled(False)
        self.show_page("home")
        self.session = None
        self.series_captures.clear()
        self.series_retake = None
        self.next_capture_pending = False
        self.clear_series_review()

    def open_settings(self):
        if self.busy or self.page_name in {"capture", "photo_review", "series_review", "processing"}:
            return
        self.return_timer.stop()
        check_updates = self.desktop_updates.check if self.desktop_updates else None
        dialog = SettingsDialog(self.settings, self, check_updates=check_updates)
        accepted = dialog.exec()
        if accepted:
            self.settings = dialog.value
        self.refresh_settings()
        if accepted:
            self.go_home()
        elif self.page_name == "result" and self.print_state != "failed":
            self.arm_return()

    def toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and hasattr(self, "window_button"):
            symbol, name = ("window", "Fenêtre") if self.isFullScreen() else ("fullscreen", "Plein écran")
            self.window_button.setIcon(header_icon(symbol))
            self.window_button.setAccessibleName(name)
            self.window_button.setToolTip(f"{name} (F11)")

    def request_quit(self):
        if self.quitting:
            return
        was_returning = self.return_timer.isActive()
        was_counting = self.countdown_timer.isActive()
        self.return_timer.stop()
        self.countdown_timer.stop()
        message = "Voulez-vous quitter MySelfieAI ?"
        if self.page_name == "processing" or self.print_state == "submitting" or (self.page_name == "gallery" and self.busy):
            message += "\nL’opération en cours se terminera et sera sauvegardée avant la fermeture."
        answer = QMessageBox.question(self, "Quitter le photobooth", message,
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            if was_returning and self.page_name in {"photo_review", "series_review", "result"} and not self.busy:
                self.arm_return()
            if was_counting and self.page_name == "capture" and self.camera_thread and self.camera_thread.isRunning():
                self.countdown_timer.start(1000)
            return
        self.start_quit()

    def start_quit(self):
        self.quitting = True
        self.return_timer.stop()
        self.countdown_timer.stop()
        self.quit_button.setIcon(QIcon())
        self.quit_button.setText("Fermeture…")
        self.quit_button.setAccessibleName("Fermeture en cours")
        self.quit_button.setToolTip("Fermeture en cours")
        self.centralWidget().setEnabled(False)
        if self.camera_thread:
            self.camera_thread.stop()
        if self.page_name == "capture":
            self.busy = False  # Un compte à rebours arrêté ne laisse pas de tâche en attente.
        self.quit_timer.start()
        self.finish_quit()

    def finish_quit(self):
        if not self.quitting or self.busy or self.jobs:
            return
        # Attendre aussi la livraison des signaux captured/finished déjà en file.
        if self.camera_thread is not None:
            return
        self.quit_timer.stop()
        self.close()

    def closeEvent(self, event):
        if self.busy or any(job.isRunning() for job in self.jobs):
            event.ignore()
            return
        if self.camera_thread and self.camera_thread.isRunning():
            self.camera_thread.stop()
            if not self.camera_thread.wait(2000):
                event.ignore()
                return
        self.countdown_timer.stop()
        self.return_timer.stop()
        self.quit_timer.stop()
        event.accept()


def main():
    parser = argparse.ArgumentParser(description="MySelfieAI — photobooth Windows")
    parser.add_argument("--windowed", action="store_true", help="Démarrer en fenêtre (F11 bascule le plein écran)")
    parser.add_argument('--setup', action='store_true', help='Ouvrir la préparation du matériel')
    parser.add_argument('--diagnostic', type=Path, help='Écrire un diagnostic matériel JSON et quitter')
    parser.add_argument('--verify-installed-version', help=argparse.SUPPRESS)
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("MySelfieAI")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("assets") / "MySelfieAI.ico")))
    load_brand_fonts()
    app.setStyleSheet(STYLESHEET)
    if args.verify_installed_version:
        from . import __version__
        if args.verify_installed_version != __version__:
            sys.exit(1)
        return
    if args.diagnostic:
        import json
        import platform
        from . import __version__
        from .hardware_setup import discover
        from .printing import printer_names
        settings_warning = ''
        try:
            settings = Settings.load()
        except (OSError, ValueError, TypeError):
            settings = Settings()
            settings_warning = 'Réglages illisibles. Diagnostic effectué avec les valeurs par défaut.'
        report = discover(settings)
        report.update(application=__version__, settings_warning=settings_warning,
                      system=platform.platform(), python=platform.python_version(),
                      architecture=platform.machine(), queues=printer_names(),
                      canon_live_view=settings.canon_live_view, canon_wired_flash=settings.canon_wired_flash)
        args.diagnostic.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        return
    try:
        app_lock = acquire_app_lock()
    except RuntimeError as exc:
        QMessageBox.warning(None, "MySelfieAI indisponible", str(exc))
        sys.exit(1)
    data_dir().mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(data_dir() / "myselfieai.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
    load_failed = False
    try:
        settings = Settings.load()
    except Exception:
        load_failed = True
        QMessageBox.warning(None, "Réglages illisibles", "Les réglages enregistrés sont invalides. Le prototype démarre en simulation. Le fichier existant est conservé jusqu’au prochain enregistrement.")
        settings = Settings()
    if not load_failed and (args.setup or not settings.setup_completed):
        from .setup_ui import configure_on_start
        settings = configure_on_start(settings, force=args.setup)
    window = BoothWindow(settings)
    window.show() if args.windowed else window.showFullScreen()
    if os.environ.pop('MYSELFIEAI_UPDATE_RESULT', '') == 'failed' and platforms.is_linux():
        QTimer.singleShot(0, lambda: QMessageBox.warning(window, 'Mise à jour interrompue',
                                                        f'Consulter le journal {data_dir() / "mise-a-jour.log"}.'))
    if window.desktop_updates is not None and not os.environ.pop('MYSELFIEAI_SKIP_UPDATE_ONCE', ''):
        QTimer.singleShot(0, window.desktop_updates.check)
    # L’ancien .cmd peut avoir été déplacé par Git pendant sa propre exécution.
    if sys.platform == 'win32':
        window.run_job(repair_update_shortcut, lambda _: None, lambda _: None)
    result = app.exec()
    app_lock.unlock()
    sys.exit(result)
