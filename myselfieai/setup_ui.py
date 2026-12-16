"""Préparation en quelques clics, sans modifier les réglages à la détection."""
import copy
from pathlib import Path

from PySide6.QtCore import QTimer, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QMessageBox, QVBoxLayout

from .camera import open_canon
from . import platforms
from .hardware_setup import apply_discovery, discover, import_canon_sdk, install_dnp
from .printing import DNP_DRIVER_URL
from .widgets import Job, button, label


class QuickSetupDialog(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setWindowTitle('MySelfieAI — Installation rapide')
        self.resize(900, 690)
        self.setMinimumSize(780, 600)
        self.setAcceptDrops(not platforms.is_linux())
        self.original = copy.deepcopy(settings)
        self.value = copy.deepcopy(settings)
        self.report = None
        self.job = None
        self.action_message = ''
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(10)
        layout.addWidget(label('Préparons votre photobooth', 'title'))
        layout.addWidget(label('Branchez et allumez le Canon et la DS620.', 'muted'))
        self.camera_status = label('Canon : recherche en cours…', 'muted')
        self.sdk_status = label('SDK Canon : recherche en cours…', 'muted')
        self.printer_status = label('DS620 : recherche en cours…', 'muted')
        self.ai_status = label('', 'muted')
        for control in (self.camera_status, self.sdk_status, self.printer_status, self.ai_status):
            control.setWordWrap(True)
            layout.addWidget(control)
        sdk_actions = QHBoxLayout()
        self.sdk_zip = button('Importer le ZIP Canon', self.choose_sdk_zip, True)
        self.sdk_dir = button('Importer un dossier Canon', self.choose_sdk_folder, True)
        self.sdk_site = button('Obtenir le SDK', lambda: self.open_url('https://developers.canon-europe.com/'), True)
        for control in (self.sdk_zip, self.sdk_dir, self.sdk_site):
            sdk_actions.addWidget(control)
        layout.addLayout(sdk_actions)
        if not platforms.is_linux():
            layout.addWidget(label('Vous pouvez aussi déposer le ZIP Canon dans cette fenêtre.', 'muted'))
        driver_actions = QHBoxLayout()
        self.driver_install = button('Installer le pilote DS620', lambda: self.install_driver(), True)
        self.driver_offline = button('Pilote déjà téléchargé', self.choose_driver, True)
        self.driver_site = button('Site DNP', lambda: self.open_url(DNP_DRIVER_URL), True)
        driver_actions.addWidget(self.driver_install)
        driver_actions.addWidget(self.driver_offline)
        driver_actions.addWidget(self.driver_site)
        layout.addLayout(driver_actions)
        tests = QHBoxLayout()
        self.scan_button = button('Rechercher le matériel', self.scan, True)
        self.camera_test = button('Tester l’aperçu Canon', self.test_camera, True)
        tests.addWidget(self.scan_button)
        tests.addWidget(self.camera_test)
        layout.addLayout(tests)
        self.status = label('Recherche…', 'muted')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        actions = QHBoxLayout()
        self.continue_button = button('Garder mes réglages', self.continue_existing, True)
        self.apply_button = button('Utiliser le matériel trouvé', self.apply)
        self.apply_button.setEnabled(False)
        actions.addWidget(self.continue_button)
        actions.addWidget(self.apply_button)
        layout.addLayout(actions)
        self.controls = [self.sdk_zip, self.sdk_dir, self.sdk_site, self.driver_install,
                         self.driver_offline, self.driver_site, self.scan_button, self.camera_test,
                         self.continue_button, self.apply_button]
        if platforms.is_linux():
            for control in (self.sdk_zip, self.sdk_dir, self.sdk_site, self.driver_install, self.driver_offline,
                            self.driver_site):
                control.hide()
        for control in self.controls:
            control.setMinimumHeight(44)
        QTimer.singleShot(0, self.scan)

    def run_task(self, work, success, rescan=False):
        if self.job:
            return
        for control in self.controls:
            control.setEnabled(False)
        job = Job(lambda: work(job.progress.emit), self)
        self.job = job
        succeeded = [False]
        job.progress.connect(self.status.setText)

        def done(value):
            succeeded[0] = True
            success(value)

        def failed(message):
            self.action_message = 'Échec : ' + message
            self.status.setText(self.action_message)

        job.succeeded.connect(done)
        job.failed.connect(failed)

        def finish():
            self.job = None
            job.deleteLater()
            if rescan and succeeded[0]:
                self.scan()
                return
            for control in self.controls:
                control.setEnabled(True)
            self.camera_test.setEnabled(self.camera_available())
            self.apply_button.setEnabled(bool(self.report and (self.camera_available() or self.report.get('printers'))))

        job.finished.connect(finish)
        job.start()

    def scan(self):
        if self.job:
            return
        self.status.setText('Recherche du Canon USB et de la file d’impression…')
        self.run_task(lambda progress: discover(self.value), self.show_report)

    def show_report(self, report):
        self.report = report
        models = report['cameras']
        source = report['camera_source']
        if models and source in {'edsdk', 'gphoto2'}:
            library = 'libgphoto2' if source == 'gphoto2' else 'EDSDK'
            camera = f'{models[0]} · détecté par {library} · aperçu et capture à tester'
            if len(models) > 1:
                camera += '\nAutres boîtiers détectés : ' + ', '.join(models[1:])
        elif models:
            camera = 'Présence USB signalée par Windows : ' + ', '.join(models)
        else:
            camera = 'Canon : allumer le boîtier et le brancher en USB'
        self.camera_status.setText(camera)
        if platforms.is_linux():
            self.sdk_status.setText('Canon USB · libgphoto2')
        else:
            self.sdk_status.setText('SDK Canon : trouvé automatiquement' if report['sdk'] else 'SDK Canon : importer le ZIP obtenu auprès de Canon')
        printers = report['printers']
        self.printer_status.setText(
            'DS620 : ' + printers[0] + ' · papier à tester' if len(printers) == 1 else
            'Plusieurs DS620 : choisir la file dans Impression' if len(printers) > 1 else
            'DS620 : pilote sans papier 4 × 6 compatible' if report['printer_errors'] else
            'DS620 : configurer la file CUPS/Gutenprint' if platforms.is_linux() else
            'DS620 : installer le pilote ou brancher l’imprimante')
        self.ai_status.setText(report['ai'])
        self.status.setText(self.action_message or report['camera_note'] or 'Aucune photo ni impression lancée pendant cette recherche.')

    def choose_sdk_zip(self):
        path, _ = QFileDialog.getOpenFileName(self, 'ZIP officiel Canon', str(Path.home() / 'Downloads'), 'ZIP (*.zip)')
        if path:
            self.import_sdk(path)

    def choose_sdk_folder(self):
        path = QFileDialog.getExistingDirectory(self, 'Dossier du SDK Canon')
        if path:
            self.import_sdk(path)

    def import_sdk(self, path):
        self.action_message = ''
        self.status.setText('Import du SDK et sélection automatique des DLL compatibles…')

        def imported(folder):
            self.value.canon_sdk_dir = folder
            self.action_message = 'SDK importé. Tester l’aperçu Canon avant la première photo.'

        self.run_task(lambda progress: import_canon_sdk(path), imported, rescan=True)

    def choose_driver(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Paquet DNP DS620 Windows 11 officiel', str(Path.home() / 'Downloads'), 'ZIP (*.zip)')
        if path:
            self.install_driver(path)

    def install_driver(self, path=None):
        self.action_message = ''
        def installed(message):
            self.action_message = message
        self.run_task(lambda progress: install_dnp(path, progress), installed, rescan=True)

    def camera_available(self):
        return bool(self.report and (self.report.get('sdk') or self.report.get('camera_source') == 'gphoto2'))

    def test_camera(self):
        if not self.camera_available():
            return
        settings = copy.deepcopy(self.value)
        settings.canon_sdk_dir = self.report['sdk']
        settings.canon_live_view = True
        settings.canon_exposure = {}
        self.status.setText('Ouverture du live view Canon, sans déclencher…')

        def work(progress):
            import time
            camera = open_canon(settings)
            try:
                while camera.live_view and camera.read() is None:
                    time.sleep(0.06)
                return camera.model_name, camera.live_view, camera.preview_note
            finally:
                camera.close()

        def tested(result):
            name, preview, note = result
            self.camera_status.setText(f'{name} · ' + ('aperçu reçu · photo et flash à tester' if preview else note))
            self.status.setText('Connexion testée sans prendre de photo.')

        self.run_task(work, tested)

    def apply(self):
        if self.report and not self.job:
            self.value = apply_discovery(self.value, self.report)
            self.accept()

    def continue_existing(self):
        if not self.job:
            self.value = copy.deepcopy(self.original)
            self.value.setup_completed = True
            self.accept()

    def open_url(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            self.status.setText('Ouvrir cette adresse : ' + url)

    def dragEnterEvent(self, event):
        urls = event.mimeData().urls()
        if not self.job and len(urls) == 1 and urls[0].isLocalFile():
            event.acceptProposedAction()

    def dropEvent(self, event):
        urls = event.mimeData().urls()
        if not self.job and len(urls) == 1 and urls[0].isLocalFile():
            self.import_sdk(urls[0].toLocalFile())
            event.acceptProposedAction()

    def reject(self):
        if not self.job:
            super().reject()

    def closeEvent(self, event):
        event.ignore() if self.job else super().closeEvent(event)


def configure_on_start(settings, force=False):
    if settings.setup_completed and not force:
        return settings
    dialog = QuickSetupDialog(settings)
    if dialog.exec() == QDialog.DialogCode.Accepted:
        try:
            dialog.value.save()
            return dialog.value
        except Exception:
            QMessageBox.warning(None, 'Préparation non enregistrée', 'Impossible d’enregistrer les réglages. La configuration précédente reste utilisée.')
    return settings
