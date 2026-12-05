"""Essai opérateur : une photo, une génération explicite, aperçu avant/après."""
import copy

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QImage
from PySide6.QtWidgets import QComboBox, QDialog, QFileDialog, QHBoxLayout, QMessageBox, QProgressBar, QVBoxLayout

from .images import jpeg_bytes, open_photo
from .widgets import ImageView, Job, button, label, pil_qimage
from .workflow import create_session, finish_session


class AITestDialog(QDialog):
    def __init__(self, settings, key, parent=None):
        super().__init__(parent)
        self.setWindowTitle("MySelfieAI — Essai de transformation IA")
        self.setWindowFlag(Qt.WindowType.WindowMinimizeButtonHint, True)
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.resize(1100, 800)
        self.settings = copy.deepcopy(settings)
        self.settings.auto_print = False
        self.key = key
        self.photo_path = ""
        self.session = None
        self.job = None
        layout = QVBoxLayout(self)
        layout.addWidget(label("Votre photo, en version manga", "title", True))
        provider = {"openai": "OpenAI", "gemini": "Gemini", "simulation": "Simulation"}[settings.ai_provider]
        layout.addWidget(label(provider + " • Un clic sur Transformer lance une génération API. Aucun envoi ni aucune impression à l’import de la photo.", "muted", True))
        controls = QHBoxLayout()
        self.choose_button = button("Choisir une photo", self.choose_photo, True)
        controls.addWidget(self.choose_button)
        self.style = QComboBox()
        self.style.addItems(list(settings.styles))
        self.style.setMinimumHeight(54)
        controls.addWidget(self.style, 1)
        self.generate_button = button("Transformer en manga", self.transform)
        self.generate_button.setEnabled(False)
        controls.addWidget(self.generate_button)
        layout.addLayout(controls)
        previews = QHBoxLayout()
        self.before = ImageView("Choisissez une photo")
        self.after = ImageView("Le résultat apparaîtra ici")
        for title, view in [("AVANT — photo originale", self.before), ("APRÈS — transformation et cadre", self.after)]:
            column = QVBoxLayout()
            column.addWidget(label(title, "muted", True))
            column.addWidget(view, 1)
            previews.addLayout(column, 1)
        layout.addLayout(previews, 1)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setMaximumHeight(12)
        self.progress.hide()
        layout.addWidget(self.progress)
        self.status = label("Sélectionnez une photo JPG ou PNG pour commencer.", "status", True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.files_button = button("Ouvrir les fichiers", self.open_files, True)
        self.files_button.setEnabled(False)
        self.close_button = button("Fermer", self.reject, True)
        actions.addWidget(self.files_button)
        actions.addWidget(self.close_button)
        layout.addLayout(actions)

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
            self.generate_button.setEnabled(True)
            self.files_button.setEnabled(False)
            self.status.setText("Photo prête. Cliquez sur Transformer en manga pour lancer l’API.")
        except Exception:
            QMessageBox.warning(self, "Photo illisible", "Impossible d’ouvrir cette image. Choisir un JPG ou PNG valide.")

    def transform(self):
        if self.job or not self.photo_path:
            return
        settings = copy.deepcopy(self.settings)
        path, style = self.photo_path, self.style.currentText()
        self.after.set_image(QImage())
        self.files_button.setEnabled(False)
        self.status.setText("Transformation en cours… La photo originale sera conservée.")
        self.progress.show()
        for control in (self.choose_button, self.style, self.generate_button, self.close_button):
            control.setEnabled(False)

        def work():
            session = create_session(jpeg_bytes(open_photo(path)), settings)
            return finish_session(session, settings, manga=True, style=style, key=self.key)

        self.job = Job(work, self)
        self.job.succeeded.connect(self.on_result)
        self.job.failed.connect(self.on_failure)
        self.job.finished.connect(self.finished_job)
        self.job.start()

    def on_result(self, session):
        self.session = session
        self.files_button.setEnabled(True)
        if session.ai_error:
            self.status.setText("Échec IA — original conservé. " + session.ai_error)
            return
        self.after.set_image(session.final)
        self.status.setText("Transformation enregistrée. Aucune impression lancée.\n" + str(session.directory))

    def on_failure(self, message):
        self.status.setText("Test interrompu : " + message)

    def finished_job(self):
        job = self.job
        self.job = None
        job.deleteLater()
        self.progress.hide()
        for control in (self.choose_button, self.style, self.generate_button, self.close_button):
            control.setEnabled(True)

    def open_files(self):
        if self.session:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.session.directory)))

    def reject(self):
        if not self.job:
            super().reject()

    def closeEvent(self, event):
        if self.job:
            event.ignore()
        else:
            super().closeEvent(event)
