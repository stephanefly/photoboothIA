"""Vérification et installation des mises à jour de la version Windows."""

import logging
import shutil
from threading import Event

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QProgressBar, QProgressDialog

from . import __version__
from .desktop_updates import available_update, download_update, schedule_update
from . import platforms


class DesktopUpdateController(QObject):
    progress = Signal(int)

    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.update = None
        self.dialog = None
        self.checking = False
        self.settings_dialog = None
        self.cancelled = Event()
        self.offer_timer = QTimer(self)
        self.offer_timer.setInterval(750)
        self.offer_timer.timeout.connect(self.offer_if_idle)
        self.progress.connect(self.show_progress, Qt.ConnectionType.QueuedConnection)

    def check(self, settings_dialog=None):
        if self.window.quitting or self.dialog is not None:
            return
        if settings_dialog is not None:
            self.settings_dialog = settings_dialog
            self.offer_timer.stop()
            settings_dialog.show_update_status("Recherche de mises à jour…", checking=True)
        if self.checking:
            return
        self.checking = True
        self.window.run_job(lambda: available_update(__version__), self.found, self.check_failed)

    def check_failed(self, message):
        settings = self.finish_check()
        if settings is not None:
            settings.show_update_status("Vérification impossible. Vérifie la connexion Internet puis réessaie.")
        logging.info("Recherche de mise à jour MySelfieAI indisponible.")

    def finish_check(self):
        self.checking = False
        settings, self.settings_dialog = self.settings_dialog, None
        if settings is not None and settings.isVisible() and not self.window.quitting:
            return settings
        return None

    def found(self, update):
        settings = self.finish_check()
        if settings is not None:
            if update is None:
                settings.show_update_status("MySelfieAI est à jour.")
            else:
                self.update = update
                settings.show_update_status(f"Version {update.version} disponible.")
                self.offer_update(settings)
            return
        if update is not None and not self.window.quitting:
            self.update = update
            self.offer_timer.start()
            self.offer_if_idle()

    def offer_if_idle(self):
        if self.window.quitting:
            self.offer_timer.stop()
            return
        if self.window.page_name != "home" or self.window.busy or self.window.camera_thread is not None:
            return
        if QApplication.activeModalWidget() is not None:
            return
        self.offer_timer.stop()
        self.offer_update()

    def offer_update(self, settings=None):
        offer = QMessageBox(QMessageBox.Icon.Information, "Mise à jour disponible",
                            f"MySelfieAI {self.update.version} est disponible.", parent=settings or self.window)
        offer.setInformativeText("L’application téléchargera la mise à jour puis redémarrera.")
        if platforms.is_linux():
            offer.setInformativeText('L’application téléchargera la mise à jour, puis Ubuntu demandera une autorisation d’installation.')
        install_text = "Enregistrer et mettre à jour" if settings is not None else "Mettre à jour"
        install = offer.addButton(install_text, QMessageBox.ButtonRole.AcceptRole)
        later = offer.addButton("Plus tard", QMessageBox.ButtonRole.RejectRole)
        offer.setDefaultButton(later)
        offer.exec()
        if offer.clickedButton() is install and not self.window.quitting:
            if settings is not None:
                settings.save()
            if settings is None or settings.result() == QDialog.DialogCode.Accepted:
                self.begin_download()
        offer.deleteLater()

    def begin_download(self):
        self.cancelled.clear()
        self.window.busy = True
        self.dialog = QProgressDialog("", "Annuler", 0, 100, self.window)
        self.dialog.setWindowTitle("Mise à jour MySelfieAI")
        self.dialog.setWindowModality(Qt.WindowModality.WindowModal)
        self.dialog.setMinimumWidth(440)
        bar = QProgressBar()
        bar.setStyleSheet("QProgressBar { min-height: 18px; max-height: 18px; height: 18px; }")
        bar.setTextVisible(False)
        self.dialog.setBar(bar)
        self.dialog.setMinimumDuration(0)
        self.dialog.setAutoClose(False)
        self.dialog.setAutoReset(False)
        self.dialog.canceled.connect(self.cancelled.set)
        self.show_progress(0)
        self.dialog.show()
        update = self.update
        self.window.run_job(lambda: download_update(update, self.cancelled, self.progress.emit),
                            self.downloaded, self.download_failed)

    def show_progress(self, value):
        if self.dialog is not None and not self.cancelled.is_set():
            self.dialog.setLabelText(f"Téléchargement de la mise à jour… {value} %")
            self.dialog.setValue(value)

    def finish_download(self):
        self.window.busy = False
        if self.dialog is not None:
            self.dialog.hide()
            self.dialog.deleteLater()
            self.dialog = None

    def downloaded(self, installer):
        self.finish_download()
        if self.window.quitting or self.cancelled.is_set():
            shutil.rmtree(installer.parent, ignore_errors=True)
            return
        try:
            schedule_update(installer, self.update, windowed=not self.window.isFullScreen())
        except (OSError, RuntimeError) as error:
            shutil.rmtree(installer.parent, ignore_errors=True)
            self.download_failed(str(error))
            return
        self.window.start_quit()

    def download_failed(self, message):
        self.finish_download()
        if not self.cancelled.is_set() and not self.window.quitting:
            QMessageBox.warning(self.window, "Mise à jour interrompue", message)
