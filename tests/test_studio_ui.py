"""Contrôles de la présentation réelle et des nouvelles commandes opérateur."""
from PySide6.QtCore import QPoint, QSize
from PySide6.QtWidgets import QLineEdit
import pytest

from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.images import demo_photo
from myselfieai.settings_ui import SettingsDialog
from myselfieai.widgets import STYLESHEET


@pytest.fixture
def studio_app(qt_app):
    previous = qt_app.styleSheet()
    qt_app.setStyleSheet(STYLESHEET)
    yield qt_app
    qt_app.setStyleSheet(previous)


def assert_inside(window, widget):
    assert widget.isVisible()
    bounds = widget.rect().translated(widget.mapTo(window, QPoint(0, 0)))
    assert window.rect().contains(bounds)


def test_compact_studio_keeps_touch_actions_visible(studio_app):
    window = BoothWindow(Settings())
    try:
        window.resize(900, 650)
        window.show()
        studio_app.processEvents()
        assert window.size() == QSize(900, 650)
        for control in (window.start_button, window.gear, window.minimize_button, window.quit_button):
            assert_inside(window, control)
        assert not window.steps.isVisible()
        window.start_button.click()
        studio_app.processEvents()
        assert window.steps.isVisible()
        assert window.steps.items[0].property("active")
        for control in (window.classic_button, window.manga_button, window.style_combo):
            assert_inside(window, control)
        window.show_page("processing")
        studio_app.processEvents()
        assert window.steps.items[2].property("active")
        assert_inside(window, window.minimize_button)
    finally:
        window.close()


def test_operator_can_paste_and_reveal_key_without_saving(studio_app, monkeypatch):
    monkeypatch.setattr("myselfieai.settings_ui.get_api_key", lambda provider: "")
    # Presse-papiers de test : aucune lecture du presse-papiers utilisateur.
    class FakeClipboard:
        def text(self):
            return "  fake-openai-test-key  \n"
    monkeypatch.setattr("myselfieai.settings_ui.QApplication.clipboard", lambda: FakeClipboard())
    saved = []
    monkeypatch.setattr("myselfieai.settings_ui.save_api_key", lambda *args: saved.append(args))
    dialog = SettingsDialog(Settings(ai_provider="openai"))
    try:
        dialog.key_paste.click()
        assert dialog.key.text() == "fake-openai-test-key"
        assert dialog.key.echoMode() == QLineEdit.EchoMode.Password
        dialog.key_reveal.click()
        assert dialog.key.echoMode() == QLineEdit.EchoMode.Normal
        dialog.key_reveal.click()
        assert dialog.key.echoMode() == QLineEdit.EchoMode.Password
        dialog.provider.setCurrentIndex(dialog.provider.findData("simulation"))
        assert not dialog.key.text()
        assert not dialog.key_paste.isEnabled() and not dialog.key_reveal.isEnabled()
        assert not saved
    finally:
        dialog.close()


def test_home_preview_uses_only_configured_test_photo(studio_app, tmp_path, monkeypatch):
    monkeypatch.setattr("myselfieai.app.get_api_key", lambda provider: "")
    window = BoothWindow(Settings(ai_provider="openai"))
    try:
        assert window.home_image.image.isNull()
        assert "renseigner" in window.ai_tile.note.text()
        assert window.camera_thread is None and not window.jobs
        photo = tmp_path / "test.jpg"
        demo_photo().save(photo)
        window.settings.simulation_image = str(photo)
        window.refresh_settings()
        assert not window.home_image.image.isNull()
        assert "Photo de test importée" in window.home_preview_note.text()
        assert window.camera_thread is None and not window.jobs
        window.settings.simulation_image = str(tmp_path / "missing.jpg")
        window.refresh_settings()
        assert window.home_image.image.isNull()
        assert "indisponible" in window.home_preview_note.text()
    finally:
        window.close()
