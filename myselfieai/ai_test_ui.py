"""Essai opérateur : une photo, une génération explicite, aperçu avant/après."""
import copy

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QMessageBox, QProgressBar, QVBoxLayout

from .images import jpeg_bytes, open_photo
from .widgets import ElapsedTimeLabel, ImageView, Job, button, label, pil_qimage, restyle, show_diagnostic
from .workflow import create_session, finish_session


class AITestDialog(QDialog):
    def __init__(self, settings, key, parent=None, *, style_name="Manga"):
        super().__init__(parent)
        self.setObjectName("aiTestDialog")
        self.setWindowTitle("MySelfieAI — Essai de transformation IA")
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, True)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1100, 800)
        self.setMinimumSize(900, 650)
        self.settings = copy.deepcopy(settings)
        self.settings.auto_print = False
        self.key = key
        self.photo_path = ""
        self.session = None
        self.job = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        layout.addWidget(label("ATELIER DE TRANSFORMATION", "eyebrow"))
        heading = label(f"Essai du style « {style_name} »", "title")
        heading.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(heading)
        provider = {"openai": "OpenAI", "gemini": "Gemini", "simulation": "Simulation", "local": "Local — Radeon RX 580"}[settings.ai_provider]
        note = (" • La photo est traitée sur ce PC, sans envoi à un service IA." if settings.ai_provider == "local" else
                " • Choisissez une photo, puis lancez une génération. L’import seul n’envoie rien au service IA.")
        layout.addWidget(label(provider + note, "muted"))
        controls = QHBoxLayout()
        self.choose_button = button("Choisir une photo", self.choose_photo, True)
        controls.addWidget(self.choose_button, 1)
        self.generate_button = button("Lancer la transformation", self.transform)
        self.generate_button.setEnabled(False)
        controls.addWidget(self.generate_button, 1)
        layout.addLayout(controls)
        previews = QHBoxLayout()
        self.before = ImageView("Choisissez une photo")
        self.after = ImageView("Le résultat apparaîtra ici")
        for title, view in [("01  /  PHOTO ORIGINALE", self.before), ("02  /  PORTRAIT TRANSFORMÉ", self.after)]:
            column = QVBoxLayout()
            column.setSpacing(10)
            column.addWidget(label(title, "eyebrow"))
            column.addWidget(view, 1)
            previews.addLayout(column, 1)
        layout.addLayout(previews, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(12)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.processing_clock = ElapsedTimeLabel()
        layout.addWidget(self.processing_clock)
        self.status = label("Sélectionnez une photo JPG ou PNG pour commencer.", "status", True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.files_button = button("Ouvrir les fichiers", self.open_files, True)
        self.files_button.setEnabled(False)
        self.close_button = button("Fermer", self.reject, True)
        self.details_button = button("Détails", self.show_ai_details, True)
        self.details_button.hide()
        actions.addWidget(self.files_button)
        actions.addWidget(self.details_button)
        actions.addWidget(self.close_button)
        layout.addLayout(actions)
        for control in (self.choose_button, self.generate_button, self.files_button, self.close_button, self.details_button):
            control.setMinimumHeight(48)

    def choose_photo(self):
        if self.job:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Photo à transformer", "", "Photo (*.jpg *.jpeg *.png)")
        if path:
            self.set_photo(path)

    def set_photo(self, path):
        if self.job:
            return
        try:
            photo = open_photo(path)
            photo.thumbnail((1000, 1000))
            self.before.set_image(pil_qimage(photo))
            self.after.set_image(QImage())
            self.photo_path = str(path)
            self.session = None
            self.processing_clock.reset()
            self.details_button.hide()
            restyle(self.status, "tone", "normal")
            self.generate_button.setEnabled(True)
            self.files_button.setEnabled(False)
            self.status.setText(f"Photo prête. Cliquez sur « {self.generate_button.text()} ».")
        except Exception:
            QMessageBox.warning(self, "Photo illisible", "Impossible d’ouvrir cette image. Choisir un JPG ou PNG valide.")

    def transform(self):
        if self.job or not self.photo_path:
            return
        self.processing_clock.start()
        settings = copy.deepcopy(self.settings)
        path = self.photo_path
        self.after.set_image(QImage())
        self.details_button.hide()
        self.files_button.setEnabled(False)
        self.status.setText("Transformation en cours… La photo originale sera conservée.")
        restyle(self.status, "tone", "normal")
        self.progress.show()
        for control in (self.choose_button, self.generate_button, self.close_button):
            control.setEnabled(False)

        def work():
            session = create_session(jpeg_bytes(open_photo(path)), settings)
            return finish_session(session, settings, manga=True, key=self.key)

        self.job = Job(work, self)
        self.job.succeeded.connect(self.on_result)
        self.job.failed.connect(self.on_failure)
        self.job.finished.connect(self.finished_job)
        self.job.start()

    def on_result(self, session):
        self.processing_clock.stop()
        self.session = session
        self.details_button.setVisible(bool(session.ai_error and session.ai_details))
        self.files_button.setEnabled(True)
        if session.ai_error:
            restyle(self.status, "tone", "error")
            self.status.setText("Échec IA — original conservé. " + session.ai_error)
            return
        self.after.set_image(session.final)
        self.status.setText("Transformation enregistrée. Aucune impression lancée.\n" + str(session.event_directory))

    def on_failure(self, message):
        self.processing_clock.stop()
        restyle(self.status, "tone", "error")
        self.status.setText("Test interrompu : " + message)

    def show_ai_details(self):
        if self.session and self.session.ai_details and not self.job:
            show_diagnostic(self, self.session.ai_details)

    def finished_job(self):
        job = self.job
        self.job = None
        job.deleteLater()
        self.progress.hide()
        for control in (self.choose_button, self.generate_button, self.close_button):
            control.setEnabled(True)

    def open_files(self):
        if self.session:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.session.event_directory)))

    def reject(self):
        if not self.job:
            super().reject()

    def closeEvent(self, event):
        if self.job:
            event.ignore()
        else:
            super().closeEvent(event)
