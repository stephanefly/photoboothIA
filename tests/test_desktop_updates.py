import io
from hashlib import sha256
import json
from threading import Event

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QProgressBar, QPushButton
import pytest

from myselfieai import __version__, desktop_updates
from myselfieai.app import BoothWindow
from myselfieai.config import Settings, data_dir
from myselfieai.desktop_update_ui import DesktopUpdateController
from myselfieai.settings_ui import SettingsDialog
from test_app import wait_until


@pytest.fixture(autouse=True)
def windows_adapter(monkeypatch):
    monkeypatch.setattr("myselfieai.platforms.is_linux", lambda: False)


INSTALLER = b"MySelfieAI update installer"


def release(version, *, name=None, digest=None, url=None, draft=False, prerelease=False):
    tag = "booth-v" + version
    expected_name = f"MySelfieAI-Mise-a-jour-{version}-Windows-x64.exe"
    return {
        "tag_name": tag, "draft": draft, "prerelease": prerelease,
        "assets": [{
            "name": name or expected_name,
            "state": "uploaded",
            "browser_download_url": url or f"{desktop_updates._REPOSITORY}/releases/download/{tag}/{expected_name}",
            "size": len(INSTALLER),
            "digest": digest or f"sha256:{sha256(INSTALLER).hexdigest()}",
        }],
    }


def test_public_booth_channel_selects_the_latest_verified_release(monkeypatch):
    publications = [
        release("0.6.7", draft=True),
        release("0.6.6", prerelease=True),
        release("0.6.5", url="https://invalid.example/update.exe"),
        release("0.6.4", digest="md5:0"),
        release("0.6.3rc1"),
        release("0.6.2-beta.1"),
        release("0.6.0rc33"),
        release("0.6.0"),
        release("0.6.1"),
    ]
    monkeypatch.setattr(desktop_updates, "open_url", lambda *args: io.BytesIO(json.dumps(publications).encode()))
    assert desktop_updates.available_update("0.6.0rc32").version == "0.6.1"
    assert desktop_updates.available_update("0.6.0rc33").version == "0.6.1"
    assert desktop_updates.available_update("0.6.1") is None


def test_download_verifies_bytes_and_cleans_failed_attempts(monkeypatch):
    update = desktop_updates.release_update(release("0.6.1"))
    progress = []
    monkeypatch.setattr(desktop_updates, "open_url", lambda *args: io.BytesIO(INSTALLER))
    installer = desktop_updates.download_update(update, Event(), progress.append)
    assert installer.read_bytes() == INSTALLER and progress[-1] == 100
    monkeypatch.setattr(desktop_updates, "open_url", lambda *args: io.BytesIO(b"x" * len(INSTALLER)))
    with pytest.raises(ValueError, match="intégrité"):
        desktop_updates.download_update(update, Event(), lambda value: None)
    cancelled = Event()
    cancelled.set()
    with pytest.raises(desktop_updates.DownloadCancelled):
        desktop_updates.download_update(update, cancelled, lambda value: None)
    assert list((data_dir() / "updates").iterdir()) == [installer.parent]


def test_download_percentage_stays_readable_outside_the_progress_bar(qt_app, monkeypatch):
    window = BoothWindow(Settings())
    controller = DesktopUpdateController(window)
    monkeypatch.setattr(window, "run_job", lambda *_: None)
    try:
        controller.begin_download()
        dialog = controller.dialog
        bar = dialog.findChild(QProgressBar)
        cancel = dialog.findChild(QPushButton)
        assert dialog.width() >= 440 and bar.height() >= 18
        assert bar.geometry().bottom() < cancel.geometry().top()
        assert not bar.isTextVisible() and dialog.labelText().endswith("0 %")
        for value in (18, 100):
            controller.show_progress(value)
            assert bar.value() == value and dialog.labelText().endswith(f"{value} %")
        cancel.click()
        assert controller.cancelled.is_set()
    finally:
        controller.finish_download()
        window.close()


def test_offer_waits_for_home_and_installs_only_after_confirmation(qt_app, tmp_path, monkeypatch):
    window = BoothWindow(Settings())
    window.show()
    controller = DesktopUpdateController(window)
    update = desktop_updates.release_update(release("0.6.1"))
    installer = tmp_path / "installer.exe"
    sent = []
    closed = []

    def download(release, cancelled, progress):
        assert release == update and not cancelled.is_set()
        progress(100)
        return installer

    monkeypatch.setattr("myselfieai.desktop_update_ui.download_update", download)
    monkeypatch.setattr("myselfieai.desktop_update_ui.schedule_update",
                        lambda path, release, windowed: sent.append((path, release, windowed)))
    monkeypatch.setattr(window, "start_quit", lambda: closed.append(True))
    def select(label):
        offer = QApplication.activeModalWidget()
        assert isinstance(offer, QMessageBox)
        next(button for button in offer.buttons() if button.text() == label).click()

    try:
        window.show_page("choice")
        controller.found(update)
        assert controller.offer_timer.isActive() and not sent
        window.go_home()
        QTimer.singleShot(0, lambda: select("Plus tard"))
        controller.offer_if_idle()
        assert not controller.offer_timer.isActive() and not sent
        QTimer.singleShot(0, lambda: select("Mettre à jour"))
        controller.found(update)
        wait_until(qt_app, lambda: not window.jobs and bool(closed))
        assert sent == [(installer, update, True)]
        assert not window.busy and window.page_name == "home"
    finally:
        wait_until(qt_app, lambda: not window.jobs)
        window.close()


def test_about_shows_version_and_reuses_an_in_progress_startup_check(qt_app, monkeypatch):
    window = BoothWindow(Settings())
    controller = DesktopUpdateController(window)
    requests = []
    unblock = Event()

    def check(version):
        requests.append(version)
        assert unblock.wait(3)
        return None

    monkeypatch.setattr("myselfieai.desktop_update_ui.available_update", check)
    dialog = SettingsDialog(window.settings, window, check_updates=controller.check)
    try:
        dialog.show()
        about = next(i for i in range(dialog.tabs.count()) if dialog.tabs.tabText(i) == "À propos")
        dialog.tabs.setCurrentIndex(about)
        assert dialog.installed_version.text() == __version__ and dialog.update_button.isVisible()
        controller.check()
        dialog.update_button.click()
        assert not dialog.update_button.isEnabled() and "Recherche" in dialog.update_status.text()
        unblock.set()
        wait_until(qt_app, lambda: not window.jobs and dialog.update_button.isEnabled())
        assert dialog.update_status.text() == "MySelfieAI est à jour."
        assert requests == [__version__]

        def offline(_):
            raise OSError("Internet indisponible")

        monkeypatch.setattr("myselfieai.desktop_update_ui.available_update", offline)
        dialog.update_button.click()
        wait_until(qt_app, lambda: not window.jobs and dialog.update_button.isEnabled())
        assert "Vérification impossible" in dialog.update_status.text()
    finally:
        unblock.set()
        wait_until(qt_app, lambda: not window.jobs)
        dialog.close()
        window.close()


def test_manual_install_confirms_and_saves_operator_edits(qt_app, tmp_path, monkeypatch):
    window = BoothWindow(Settings())
    controller = DesktopUpdateController(window)
    update = desktop_updates.release_update(release("0.6.1"))
    installer = tmp_path / "installer.exe"
    downloaded, scheduled, quit_calls = [], [], []
    monkeypatch.setattr("myselfieai.desktop_update_ui.available_update", lambda _: update)

    def download(release, cancelled, progress):
        downloaded.append(release)
        return installer

    monkeypatch.setattr("myselfieai.desktop_update_ui.download_update", download)
    monkeypatch.setattr("myselfieai.desktop_update_ui.schedule_update",
                        lambda path, release, **kw: scheduled.append((path, release)))
    monkeypatch.setattr(window, "start_quit", lambda: quit_calls.append(True))
    dialog = SettingsDialog(window.settings, window, check_updates=controller.check)
    action = ["Plus tard"]

    def offer_with_response(settings):
        def respond():
            offer = QApplication.activeModalWidget()
            next(control for control in offer.buttons() if control.text() == action[0]).click()

        QTimer.singleShot(0, respond)
        DesktopUpdateController.offer_update(controller, settings)

    monkeypatch.setattr(controller, "offer_update", offer_with_response)
    try:
        dialog.show()
        dialog.countdown.setValue(6)
        dialog.update_button.click()
        wait_until(qt_app, lambda: not window.jobs)
        assert not downloaded and dialog.isVisible() and "Version 0.6.1" in dialog.update_status.text()
        assert not (data_dir() / "settings.json").exists()

        action[0] = "Enregistrer et mettre à jour"
        dialog.update_button.click()
        wait_until(qt_app, lambda: not window.jobs and bool(quit_calls))
        assert dialog.result() == QDialog.DialogCode.Accepted
        assert Settings.load().countdown == 6
        assert downloaded == [update] and scheduled == [(installer, update)]
    finally:
        wait_until(qt_app, lambda: not window.jobs)
        dialog.close()
        window.close()
