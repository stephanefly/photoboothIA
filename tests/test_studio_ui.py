"""Contrôles de la présentation réelle et des nouvelles commandes opérateur."""
from PySide6.QtCore import QPoint, QSize
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QTextEdit
import pytest

from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.settings_ui import SettingsDialog
from myselfieai.widgets import STYLESHEET
from myselfieai.workflow import create_session, finish_session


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
        assert window.start_button.width() >= 500 and window.start_button.height() >= 140
        center = window.start_button.mapTo(window, window.start_button.rect().center())
        assert abs(center.x() - window.width() / 2) <= 2
        assert abs(center.y() - window.height() / 2) < 70
        # L’accueil ne contient plus les paragraphes ni les données techniques.
        visible_words = " ".join(item.text() for item in window.findChildren(QLabel) if item.isVisible())
        assert "MYSELFIEBOOTH" in visible_words
        assert len(visible_words.split()) <= 6
        window.start_button.click()
        studio_app.processEvents()
        for control in (window.classic_button, window.manga_button):
            assert_inside(window, control)
        for control in (window.classic_button, window.manga_button):
            assert control.width() >= 320 and control.height() >= 200
        assert not window.findChildren(QComboBox)
        window.show_page("processing")
        studio_app.processEvents()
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
        assert dialog.tabs.count() == 3
        assert [dialog.tabs.tabText(i) for i in range(3)] == ["Caméra", "Manga / IA", "Impression / fichiers"]
        assert dialog.findChildren(QTextEdit) == [dialog.prompt]
        assert "animation japonaise des années 1990" in dialog.prompt.toPlainText()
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


def test_minimal_home_does_not_open_camera_or_call_ai(studio_app, monkeypatch):
    monkeypatch.setattr("myselfieai.app.get_api_key", lambda provider: "")
    window = BoothWindow(Settings(ai_provider="openai"))
    try:
        assert window.start_button.text() == "Commencer"
        assert "Manga indisponible" in window.choice_note.text()
        assert window.camera_thread is None and not window.jobs
        window.settings.camera = "webcam"
        window.settings.mode = "classique"
        window.settings.printer = "DNP test"
        window.refresh_settings()
        assert window.home_notice.isHidden()
        assert window.camera_thread is None and not window.jobs
    finally:
        window.close()


@pytest.mark.parametrize("failed", [False, True])
def test_result_buttons_fit_on_compact_touch_screen(studio_app, tmp_path, failed):
    settings = Settings(output_dir=str(tmp_path), ai_provider="openai" if failed else "simulation")
    session = create_session(jpeg_bytes(demo_photo()), settings)
    # L’absence de clé produit l’échec attendu sans aucun appel API.
    finish_session(session, settings, manga=True, key="")
    window = BoothWindow(settings)
    try:
        window.resize(900, 650)
        window.show()
        window.on_processed(session)
        studio_app.processEvents()
        assert window.size() == QSize(900, 650)
        controls = [window.retry_ai, window.keep_photo] if failed else [window.print_button]
        for control in controls + [window.restart_button]:
            assert_inside(window, control)
            assert control.height() >= 100
            assert control.fontMetrics().horizontalAdvance(control.text()) + 50 <= control.width()
        assert window.result_image.height() >= 160
    finally:
        window.close()
