import argparse
import copy
import logging
from logging.handlers import RotatingFileHandler
import sys

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtGui import QImage, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QComboBox, QHBoxLayout, QMainWindow,
                              QMessageBox, QProgressBar, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget)

from .camera import CameraThread
from .config import Settings, data_dir, get_api_key, ensure_yaml_config
from .images import open_photo
from .instance import acquire_app_lock
from .printing import PDF_PRINTER, print_image
from .settings_ui import SettingsDialog
from .widgets import ChoiceCard, ImageView, InfoTile, Job, StepBar, STYLESHEET, button, label, panel, pil_qimage, restyle
from .workflow import create_session, finish_session, write_print_receipt


class BoothWindow(QMainWindow):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or Settings.load()
        self.setWindowTitle("MySelfieAI · MySelfieBooth")
        self.setMinimumSize(900, 650)
        self.resize(1200, 800)
        self.jobs = []
        self.camera_thread = None
        self.busy = False
        self.quitting = False
        self.session = None
        self.manga = False
        self.selected_style = ""
        self.print_state = "idle"
        self.page_name = "home"
        self.remaining = 0
        self.countdown_timer = QTimer(self)
        self.countdown_timer.timeout.connect(self.tick_countdown)
        self.return_timer = QTimer(self)
        self.return_timer.setSingleShot(True)
        self.return_timer.timeout.connect(self.go_home)
        self.quit_timer = QTimer(self)
        self.quit_timer.setInterval(100)
        self.quit_timer.timeout.connect(self.finish_quit)

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 16, 24, 14)
        layout.setSpacing(14)
        header = QHBoxLayout()
        header.setSpacing(8)
        mark = label("MS", "brandMark", True)
        mark.setFixedSize(42, 42)
        header.addWidget(mark)
        identity = QVBoxLayout()
        identity.setSpacing(3)
        identity.addWidget(label("MYSELFIEBOOTH", "brand"))
        identity.addWidget(label("STUDIO PHOTO  /  IA", "eyebrow"))
        header.addLayout(identity)
        header.addStretch()
        self.home_button = button("Accueil", self.go_home, True)
        self.home_button.setMinimumHeight(44)
        self.gear = button("Paramètres", self.open_settings, True)
        self.gear.setMinimumHeight(44)
        self.gear.setToolTip("Paramètres opérateur")
        self.window_button = button("Plein écran", self.toggle_fullscreen, True)
        self.window_button.setToolTip("Basculer entre fenêtre redimensionnable et plein écran (F11)")
        self.minimize_button = button("Réduire", self.showMinimized, True)
        self.minimize_button.setToolTip("Réduire dans la barre des tâches sans quitter")
        for control in (self.window_button, self.minimize_button):
            control.setMinimumHeight(44)
        self.quit_button = button("Quitter", self.request_quit, True)
        self.quit_button.setMinimumHeight(44)
        for control in (self.home_button, self.gear, self.window_button, self.minimize_button):
            control.setObjectName("chromeButton")
        self.quit_button.setObjectName("quitButton")
        header.addWidget(self.home_button)
        header.addWidget(self.gear)
        header.addWidget(self.window_button)
        header.addWidget(self.minimize_button)
        header.addWidget(self.quit_button)
        layout.addLayout(header)
        self.steps = StepBar()
        layout.addWidget(self.steps)
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)
        self.pages = {}
        self.build_home()
        self.build_choice()
        self.build_capture()
        self.build_processing()
        self.build_result()
        footer = QHBoxLayout()
        self.mode_label = label("", "small")
        self.mode_label.setWordWrap(False)
        self.mode_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        footer.addWidget(self.mode_label, 1)
        version = label("MySelfieAI  /  0.2.0", "small")
        version.setWordWrap(False)
        footer.addWidget(version)
        layout.addLayout(footer)
        QShortcut(QKeySequence("F11"), self, activated=self.toggle_fullscreen)
        self.refresh_settings()
        self.show_page("home")

    def page(self, name):
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(14)
        layout.setContentsMargins(0, 10, 0, 8)
        self.pages[name] = self.stack.addWidget(widget)
        return layout

    def build_home(self):
        page = self.page("home")
        row = QHBoxLayout()
        row.setSpacing(24)
        words = QVBoxLayout()
        words.setSpacing(16)
        words.addStretch()
        words.addWidget(label("VOTRE INSTANT, VOTRE STYLE", "eyebrow"))
        words.addWidget(label("Votre photo,\nvotre univers.", "hero"))
        words.addWidget(label("Un portrait qui vous ressemble.\nUne nouvelle façon de le découvrir.", "muted"))
        self.home_modes = label("CLASSIQUE  /  MANGA IA", "eyebrow")
        words.addWidget(self.home_modes)
        self.start_button = button("Commencer la prise de vue  →", self.begin)
        self.start_button.setMinimumHeight(66)
        words.addWidget(self.start_button)
        words.addWidget(label("Choisissez un style. Prenez la pose.\nRetrouvez votre portrait prêt à imprimer.", "small"))
        words.addStretch()
        row.addLayout(words, 4)
        preview_card, preview_layout = panel("previewPanel", compact=True)
        preview_header = QHBoxLayout()
        preview_header.addWidget(label("APERÇU DU STUDIO", "eyebrow"), 1)
        self.format_badge = label("15 × 10 cm", "badge")
        preview_header.addWidget(self.format_badge)
        preview_layout.addLayout(preview_header)
        self.home_image = ImageView("Votre photo apparaîtra ici")
        preview_layout.addWidget(self.home_image, 1)
        self.home_preview_note = label("L’aperçu en direct s’ouvre au lancement de la prise de vue.", "small")
        preview_layout.addWidget(self.home_preview_note)
        row.addWidget(preview_card, 5)
        page.addLayout(row, 1)
        status = QHBoxLayout()
        status.setSpacing(12)
        self.capture_tile = InfoTile("Prise de vue")
        self.ai_tile = InfoTile("Transformation")
        self.print_tile = InfoTile("Sortie")
        for tile in (self.capture_tile, self.ai_tile, self.print_tile):
            status.addWidget(tile, 1)
        page.addLayout(status)

    def build_choice(self):
        page = self.page("choice")
        page.addStretch()
        page.addWidget(label("Quel portrait souhaitez-vous ?", "title", True))
        page.addWidget(label("Deux expériences, le même sourire.", "muted", True))
        row = QHBoxLayout()
        row.setSpacing(18)
        self.classic_button = ChoiceCard("Classique", "Une photo naturelle, habillée de votre cadre personnalisé.", "01  /  L’ESSENTIEL", lambda: self.start_camera(False))
        self.manga_button = ChoiceCard("Manga IA", "Votre portrait réinterprété dans un univers illustré.", "02  /  LA TRANSFORMATION", lambda: self.start_camera(True), featured=True)
        row.addWidget(self.classic_button)
        row.addWidget(self.manga_button)
        page.addLayout(row)
        self.style_combo = QComboBox()
        self.style_combo.setMinimumHeight(48)
        page.addWidget(label("STYLE DU PORTRAIT MANGA", "eyebrow"))
        page.addWidget(self.style_combo)
        self.choice_note = label("", "notice", True)
        page.addWidget(self.choice_note)
        page.addStretch()

    def build_capture(self):
        page = self.page("capture")
        page.addWidget(label("PRISE DE VUE", "eyebrow", True))
        self.capture_title = label("À vous de jouer", "title", True)
        page.addWidget(self.capture_title)
        self.live = ImageView()
        page.addWidget(self.live, 1)
        self.count_label = label("Placez-vous face à l’objectif", "countdown", True)
        page.addWidget(self.count_label)
        self.shutter_button = button("Prendre la photo", self.start_countdown)
        self.shutter_button.setMaximumWidth(520)
        page.addWidget(self.shutter_button, 0, Qt.AlignmentFlag.AlignHCenter)

    def build_processing(self):
        page = self.page("processing")
        page.addStretch()
        card, content = panel()
        card.setMaximumWidth(760)
        content.addWidget(label("CRÉATION DE VOTRE PORTRAIT", "eyebrow", True))
        self.processing_title = label("Votre photo se prépare…", "title", True)
        content.addWidget(self.processing_title)
        self.processing_note = label("Encore un instant", "muted", True)
        content.addWidget(self.processing_note)
        progress = QProgressBar()
        progress.setRange(0, 0)
        progress.setTextVisible(False)
        progress.setMaximumHeight(12)
        content.addWidget(progress)
        content.addWidget(label("Vous pourrez imprimer ou conserver votre portrait dès qu’il sera prêt.", "small", True))
        page.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        page.addStretch()

    def build_result(self):
        page = self.page("result")
        self.result_title = label("Votre portrait est prêt.", "title")
        page.addWidget(self.result_title)
        row = QHBoxLayout()
        row.setSpacing(18)
        self.result_image = ImageView()
        row.addWidget(self.result_image, 5)
        card, actions = panel(compact=True)
        card.setMinimumWidth(280)
        card.setMaximumWidth(340)
        actions.addWidget(label("À VOUS DE CHOISIR", "eyebrow"))
        actions.addWidget(label("Gardez cet instant.", "tileValue"))
        self.result_status = label("", "status")
        actions.addWidget(self.result_status)
        actions.addStretch()
        self.retry_ai = button("Réessayer l’IA", lambda: self.process_existing(False))
        self.keep_photo = button("Garder l’original", lambda: self.process_existing(True), True)
        self.print_button = button("Imprimer", self.submit_print)
        self.restart_button = button("Recommencer", self.go_home, True)
        for control in [self.print_button, self.retry_ai, self.keep_photo, self.restart_button]:
            control.setMinimumHeight(54)
            actions.addWidget(control)
        row.addWidget(card, 2)
        page.addLayout(row, 1)

    def show_page(self, name):
        self.page_name = name
        self.stack.setCurrentIndex(self.pages[name])
        self.steps.setVisible(name != "home")
        self.steps.set_step({"home": -1, "choice": 0, "capture": 1, "processing": 2, "result": 2}[name])
        self.gear.setEnabled(not self.busy and name not in {"capture", "processing"})
        self.home_button.setEnabled(not self.busy)

    def refresh_settings(self):
        self.style_combo.clear()
        self.style_combo.addItems(list(self.settings.styles))
        key_available = self.settings.ai_provider == "simulation" or bool(get_api_key(self.settings.ai_provider))
        self.manga_button.setEnabled(key_available)
        self.choice_note.setText(
            "DÉMONSTRATION : filtre local, aucune génération IA."
            if self.settings.ai_provider == "simulation" else
            "La photo sera envoyée au service IA pour être transformée." if key_available else
            "Le manga sera disponible après ajout de la clé API dans les paramètres."
        )
        camera_name = {"simulation": "Photo de simulation", "webcam": "Webcam USB", "canon": "Canon non intégré"}[self.settings.camera]
        ai_name = {"simulation": "IA simulée", "gemini": "IA Gemini", "openai": "IA OpenAI"}[self.settings.ai_provider]
        self.mode_label.setText(f"{camera_name}  ·  {ai_name}  ·  {self.settings.printer}")
        self.mode_label.setToolTip(self.mode_label.text())
        self.home_modes.setText({"choix": "CLASSIQUE  /  MANGA IA", "classique": "PHOTO CLASSIQUE", "manga": "PORTRAIT MANGA IA"}[self.settings.mode])
        self.format_badge.setText("15 × 10 cm · Paysage" if self.settings.orientation == "paysage" else "10 × 15 cm · Portrait")
        capture_note = "Photo d’essai, sans appareil" if self.settings.camera == "simulation" else "Connexion à l’ouverture de la prise de vue"
        if self.settings.camera == "canon":
            capture_note = "Connexion EDSDK restant à intégrer"
        self.capture_tile.set_value(camera_name, capture_note)
        ai_note = "Filtre local de démonstration" if self.settings.ai_provider == "simulation" else "Clé disponible · accès API à tester" if key_available else "Clé API à renseigner"
        self.ai_tile.set_value(ai_name, ai_note)
        self.print_tile.set_value("PDF de test" if self.settings.printer == PDF_PRINTER else self.settings.printer,
                                  "Aucune sortie papier" if self.settings.printer == PDF_PRINTER else "Pilote Windows sélectionné")
        self.home_image.set_image(QImage())
        self.home_preview_note.setText("L’aperçu en direct s’ouvre au lancement de la prise de vue.")
        if self.settings.camera == "simulation" and self.settings.simulation_image:
            try:
                photo = open_photo(self.settings.simulation_image)
                photo.thumbnail((1000, 1000))
                self.home_image.set_image(pil_qimage(photo))
                self.home_preview_note.setText("Photo de test importée · aucune capture caméra")
            except Exception:
                self.home_preview_note.setText("Photo de test indisponible · vérifier les paramètres")

    def begin(self):
        if self.busy or (self.camera_thread and self.camera_thread.isRunning()):
            return
        self.refresh_settings()  # Relire aussi une clé modifiée dans le YAML externe.
        self.session = None
        self.print_state = "idle"
        if self.settings.mode == "classique":
            self.start_camera(False)
        else:
            self.classic_button.setVisible(self.settings.mode != "manga")
            self.show_page("choice")

    def start_camera(self, manga):
        if self.busy or (self.camera_thread and self.camera_thread.isRunning()):
            return
        if manga and self.settings.ai_provider != "simulation" and not get_api_key(self.settings.ai_provider):
            QMessageBox.warning(self, "Manga indisponible", "Ajouter une clé API dans les paramètres. Le mode classique reste disponible.")
            return
        self.manga = manga
        self.selected_style = self.style_combo.currentText()
        self.shutter_button.setEnabled(False)
        self.live.set_image(QImage())
        self.count_label.setText("Placez-vous face à l’objectif")
        self.capture_title.setText(self.selected_style if manga else "Votre portrait classique")
        self.show_page("capture")
        thread = CameraThread(copy.deepcopy(self.settings), self)
        self.camera_thread = thread
        thread.preview.connect(self.on_preview)
        thread.captured.connect(self.on_captured)
        thread.failed.connect(self.camera_failed)
        thread.finished.connect(lambda: self.camera_finished(thread))
        thread.start()

    def on_preview(self, image):
        if self.page_name == "capture":
            self.live.set_image(image)
            if not self.busy:
                self.shutter_button.setEnabled(True)

    def camera_finished(self, thread):
        if self.camera_thread is thread:
            self.camera_thread = None
        self.start_button.setEnabled(True)
        thread.deleteLater()

    def camera_failed(self, message):
        self.countdown_timer.stop()
        self.busy = False
        if self.quitting:
            return
        self.shutter_button.setEnabled(False)
        self.count_label.setText("Caméra indisponible")
        self.show_page(self.page_name)
        QMessageBox.warning(self, "Caméra", message)

    def start_countdown(self):
        if self.busy or not self.camera_thread or not self.camera_thread.isRunning():
            return
        self.busy = True
        self.home_button.setEnabled(False)
        self.shutter_button.setEnabled(False)
        self.remaining = self.settings.countdown
        self.count_label.setText(str(self.remaining))
        self.countdown_timer.start(1000)

    def tick_countdown(self):
        self.remaining -= 1
        if self.remaining > 0:
            self.count_label.setText(str(self.remaining))
        else:
            self.countdown_timer.stop()
            self.count_label.setText("Souriez !")
            if self.camera_thread:
                self.camera_thread.shutter.set()

    def on_captured(self, photo_bytes):
        self.countdown_timer.stop()
        if self.quitting:
            # Si le déclenchement vient juste d'avoir eu lieu, conserver l'original
            # avant de fermer, sans démarrer de nouvel appel IA.
            self.busy = True
            settings = copy.deepcopy(self.settings)
            self.run_job(lambda: create_session(photo_bytes, settings), self.on_processed, self.processing_failed)
            return
        self.start_processing()
        settings = copy.deepcopy(self.settings)
        key = get_api_key(settings.ai_provider) if self.manga and settings.ai_provider != "simulation" else ""

        def work():
            session = create_session(photo_bytes, settings)
            return finish_session(session, settings, self.manga, self.selected_style, key)

        self.run_job(work, self.on_processed, self.processing_failed)

    def start_processing(self):
        self.return_timer.stop()
        self.busy = True
        self.processing_title.setText("Votre univers manga prend forme…" if self.manga else "Votre photo se prépare…")
        self.processing_note.setText("Démonstration locale, sans IA" if self.manga and self.settings.ai_provider == "simulation" else "La photo originale est conservée sur cette borne.")
        self.show_page("processing")

    def process_existing(self, keep_original):
        if self.busy or not self.session:
            return
        self.start_processing()
        settings = copy.deepcopy(self.settings)
        key = get_api_key(settings.ai_provider) if settings.ai_provider != "simulation" else ""
        session = self.session
        self.run_job(lambda: finish_session(session, settings, self.manga, self.selected_style, key, keep_original),
                     self.on_processed, self.processing_failed)

    def run_job(self, function, success, failure):
        job = Job(function, self)
        self.jobs.append(job)
        job.succeeded.connect(success)
        job.failed.connect(failure)
        job.finished.connect(lambda: self.release_job(job))
        job.start()

    def release_job(self, job):
        self.jobs.remove(job)
        job.deleteLater()

    def on_processed(self, session):
        self.session = session
        self.busy = False
        if self.quitting:
            return
        self.print_state = "idle"
        failed = bool(session.ai_error)
        self.result_title.setText("Votre photo originale est conservée." if failed else "Votre portrait est prêt.")
        restyle(self.result_status, "tone", "error" if failed else "normal")
        self.retry_ai.setVisible(failed)
        self.keep_photo.setVisible(failed)
        self.print_button.setVisible(not failed)
        self.print_button.setEnabled(not failed)
        self.print_button.setText("Créer le PDF de test" if self.settings.printer == PDF_PRINTER else "Imprimer")
        self.result_image.set_image(session.original if failed else session.final)
        self.result_status.setText(session.ai_error if failed else (
            "DÉMONSTRATION — filtre local, ce résultat n’est pas une génération IA."
            if session.simulated else "Votre photo est prête."))
        self.show_page("result")
        self.arm_return()
        if self.settings.auto_print and not failed:
            QTimer.singleShot(0, self.submit_print)

    def processing_failed(self, message):
        self.busy = False
        if self.quitting:
            return
        self.show_page("home")
        QMessageBox.warning(self, "Traitement interrompu", message + "\nLes fichiers déjà enregistrés restent dans le dossier photos.")

    def submit_print(self):
        if self.quitting or self.busy or not self.session or not self.session.final or self.print_state in {"submitting", "submitted"}:
            return
        if self.print_state == "failed":
            answer = QMessageBox.question(self, "Vérifier la file d’impression", "Le pilote peut avoir reçu le premier travail. Avez-vous vérifié la file avant de réessayer ?")
            if answer != QMessageBox.StandardButton.Yes:
                return
        self.print_state = "submitting"
        self.busy = True
        self.return_timer.stop()
        self.print_button.setEnabled(False)
        self.restart_button.setEnabled(False)
        self.home_button.setEnabled(False)
        self.gear.setEnabled(False)
        self.result_status.setText("Préparation de l’impression…")
        restyle(self.result_status, "tone", "normal")
        settings = copy.deepcopy(self.settings)
        session = self.session

        def work():
            write_print_receipt(session, "submitting", settings.printer)
            message = print_image(session.final, settings)
            write_print_receipt(session, "submitted", settings.printer)
            return message

        self.run_job(work, self.print_succeeded, self.print_failed)

    def print_succeeded(self, message):
        self.print_state = "submitted"
        self.busy = False
        self.result_status.setText(str(message))
        restyle(self.result_status, "tone", "normal")
        self.print_button.setText("PDF créé" if self.settings.printer == PDF_PRINTER else "Travail envoyé")
        self.restart_button.setEnabled(True)
        self.show_page("result")
        self.arm_return()

    def print_failed(self, message):
        self.print_state = "failed"
        self.busy = False
        self.result_status.setText("Impression non confirmée. Photo conservée. " + message)
        restyle(self.result_status, "tone", "error")
        self.print_button.setEnabled(True)
        self.print_button.setText("Réessayer l’impression")
        self.restart_button.setEnabled(True)
        self.show_page("result")
        # Pas de retour automatique : l'opérateur peut examiner l'incident.

    def arm_return(self):
        if not self.quitting:
            self.return_timer.start(self.settings.return_seconds * 1000)

    def go_home(self):
        if self.busy:
            return
        self.return_timer.stop()
        self.countdown_timer.stop()
        if self.camera_thread and self.camera_thread.isRunning():
            self.camera_thread.stop()
            self.start_button.setEnabled(False)
        self.show_page("home")
        self.session = None

    def open_settings(self):
        if self.busy or self.page_name in {"capture", "processing"}:
            return
        self.return_timer.stop()
        dialog = SettingsDialog(self.settings, self)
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
            self.window_button.setText("Fenêtre" if self.isFullScreen() else "Plein écran")

    def request_quit(self):
        if self.quitting:
            return
        was_returning = self.return_timer.isActive()
        was_counting = self.countdown_timer.isActive()
        self.return_timer.stop()
        self.countdown_timer.stop()
        message = "Voulez-vous quitter MySelfieAI ?"
        if self.page_name == "processing" or self.print_state == "submitting":
            message += "\nL’opération en cours se terminera et sera sauvegardée avant la fermeture."
        answer = QMessageBox.question(self, "Quitter le photobooth", message,
                                      QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                      QMessageBox.StandardButton.No)
        if answer != QMessageBox.StandardButton.Yes:
            if was_returning and self.page_name == "result" and not self.busy:
                self.arm_return()
            if was_counting and self.page_name == "capture" and self.camera_thread and self.camera_thread.isRunning():
                self.countdown_timer.start(1000)
            return
        self.quitting = True
        self.return_timer.stop()
        self.quit_button.setText("Fermeture…")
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
    args = parser.parse_args()
    app = QApplication(sys.argv[:1])
    app.setApplicationName("MySelfieAI")
    app.setStyleSheet(STYLESHEET)
    try:
        app_lock = acquire_app_lock()
    except RuntimeError as exc:
        QMessageBox.warning(None, "MySelfieAI indisponible", str(exc))
        sys.exit(1)
    data_dir().mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(data_dir() / "myselfieai.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    logging.basicConfig(level=logging.INFO, handlers=[handler], format="%(asctime)s %(levelname)s %(message)s")
    try:
        ensure_yaml_config()
    except ValueError as exc:
        logging.warning("%s", exc)
    try:
        settings = Settings.load()
    except Exception:
        QMessageBox.warning(None, "Réglages illisibles", "Les réglages enregistrés sont invalides. Le prototype démarre en simulation. Le fichier existant est conservé jusqu’au prochain enregistrement.")
        settings = Settings()
    window = BoothWindow(settings)
    window.show() if args.windowed else window.showFullScreen()
    result = app.exec()
    app_lock.unlock()
    sys.exit(result)
