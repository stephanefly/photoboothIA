"""Préparation de démarrage et préférences, sans accès au matériel ni Internet."""
import copy

from PySide6.QtWidgets import QDialog

from myselfieai.config import Settings
from myselfieai import config
from myselfieai.settings_ui import SettingsDialog
from myselfieai import setup_ui
from test_app import wait_until


def report():
    return {'sdk': 'C:/Canon/EDSDK_64', 'cameras': ['Canon EOS 550D'], 'camera_source': 'edsdk', 'camera_note': '',
            'printers': ['DP-DS620'], 'printer_errors': [], 'ai': 'Clé OpenAI disponible'}


def ready_dialog(qt_app, monkeypatch, settings=None):
    monkeypatch.setattr(setup_ui, 'discover', lambda settings: report())
    dialog = setup_ui.QuickSetupDialog(settings or Settings())
    dialog.show()
    wait_until(qt_app, lambda: dialog.report is not None and dialog.job is None)
    return dialog


def test_detection_is_read_only_until_apply(qt_app, monkeypatch):
    settings = Settings(camera='webcam', ai_provider='openai', copies=3, auto_print=True,
                        style_prompts={'Manga': 'Mon portrait personnalisé'})
    before = copy.deepcopy(settings)
    dialog = ready_dialog(qt_app, monkeypatch, settings)
    assert dialog.value == before and settings == before
    dialog.apply_button.click()
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.value.camera == 'canon' and dialog.value.printer == 'DP-DS620'
    assert dialog.value.copies == 3 and dialog.value.auto_print and dialog.value.style_prompts == settings.style_prompts
    assert settings == before
    dialog.close()


def test_keep_settings_does_not_apply_detected_hardware(qt_app, monkeypatch):
    settings = Settings(camera='webcam')
    dialog = ready_dialog(qt_app, monkeypatch, settings)
    dialog.continue_button.click()
    assert dialog.value.camera == 'webcam' and dialog.value.printer == 'PDF (test)'
    assert dialog.value.setup_completed and not settings.setup_completed
    dialog.close()


def test_fresh_windows_settings_offer_auto_and_existing_webcam_stays_selected(tmp_path, monkeypatch):
    monkeypatch.setattr(config.sys, 'platform', 'win32')
    assert Settings.load(tmp_path).camera == 'auto'
    Settings(camera='webcam').save(tmp_path)
    assert Settings.load(tmp_path).camera == 'webcam'


def test_invalid_sdk_message_survives_without_automatic_rescan(qt_app, monkeypatch):
    dialog = ready_dialog(qt_app, monkeypatch)
    monkeypatch.setattr(setup_ui, 'import_canon_sdk', lambda path: (_ for _ in ()).throw(ValueError('SDK Windows x64 nécessaire')))
    dialog.import_sdk('wrong.zip')
    wait_until(qt_app, lambda: dialog.job is None)
    qt_app.processEvents()
    assert 'SDK Windows x64 nécessaire' in dialog.status.text()
    assert not dialog.value.canon_sdk_dir
    dialog.close()


def test_imported_sdk_is_rediscovered_before_applying(qt_app, monkeypatch):
    dialog = ready_dialog(qt_app, monkeypatch)
    monkeypatch.setattr(setup_ui, 'import_canon_sdk', lambda path: 'C:/AppData/SDK importé')

    def updated(settings):
        value = report()
        value['sdk'] = settings.canon_sdk_dir
        return value

    monkeypatch.setattr(setup_ui, 'discover', updated)
    dialog.import_sdk('Canon.zip')
    wait_until(qt_app, lambda: dialog.job is None)
    assert dialog.report['sdk'] == 'C:/AppData/SDK importé'
    assert 'SDK importé' in dialog.status.text()
    dialog.apply_button.click()
    assert dialog.value.canon_sdk_dir == 'C:/AppData/SDK importé' and dialog.value.camera == 'canon'
    dialog.close()


def test_operator_quick_setup_can_be_cancelled_before_save(qt_app, tmp_path, monkeypatch):
    class Detected:
        def __init__(self, value, parent):
            self.value = copy.deepcopy(value)
            self.value.camera = 'canon'
            self.value.canon_sdk_dir = 'C:/SDK'
            self.value.printer = 'DP-DS620'
            self.value.printer_profile = 'dnp_ds620'
            self.value.setup_completed = True

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(setup_ui, 'QuickSetupDialog', Detected)
    monkeypatch.setattr('myselfieai.settings_ui.data_dir', lambda: tmp_path)
    settings = Settings()
    dialog = SettingsDialog(settings)
    dialog.quick_setup_button.click()
    assert dialog.camera.currentData() == 'canon' and dialog.canon_sdk.text() == 'C:/SDK'
    assert dialog.printer.currentData() == 'DP-DS620'
    dialog.reject()
    assert settings.camera == 'simulation' and not (tmp_path / 'settings.json').exists()
    dialog.close()


def test_first_run_is_saved_once_and_can_be_reopened(qt_app, tmp_path, monkeypatch):
    opened = []

    class Completed:
        def __init__(self, value):
            opened.append(True)
            self.value = copy.deepcopy(value)
            self.value.setup_completed = True

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(setup_ui, 'QuickSetupDialog', Completed)
    monkeypatch.setattr('myselfieai.config.data_dir', lambda: tmp_path)
    configured = setup_ui.configure_on_start(Settings())
    assert configured.setup_completed and Settings.load(tmp_path).setup_completed
    assert setup_ui.configure_on_start(configured) is configured and len(opened) == 1
    setup_ui.configure_on_start(configured, force=True)
    assert len(opened) == 2


def test_cancelled_first_run_does_not_save(qt_app, tmp_path, monkeypatch):
    class Cancelled:
        def __init__(self, settings):
            pass

        def exec(self):
            return QDialog.DialogCode.Rejected

    monkeypatch.setattr(setup_ui, 'QuickSetupDialog', Cancelled)
    monkeypatch.setattr('myselfieai.config.data_dir', lambda: tmp_path)
    original = Settings()
    assert setup_ui.configure_on_start(original) is original
    assert not (tmp_path / 'settings.json').exists()
