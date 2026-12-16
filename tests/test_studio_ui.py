"""Contrôles de la présentation réelle et des nouvelles commandes opérateur."""
from PySide6.QtCore import QPoint, QRectF, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox, QLabel, QLineEdit, QTextEdit
import pytest

from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.settings_ui import SettingsDialog
from myselfieai.style_catalog import FIXED_STYLE_PROMPTS
from myselfieai.widgets import PrintCopiesDialog, STYLESHEET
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
        controls = (window.home_button, window.gear, window.window_button, window.minimize_button, window.quit_button)
        assert [control.accessibleName() for control in controls] == [
            "Accueil", "Paramètres", "Plein écran", "Réduire", "Quitter",
        ]
        for control in controls:
            assert_inside(window, control)
            assert control.width() >= 64 and control.height() >= 64
            assert not control.text() and control.toolTip()
            assert not control.icon().isNull() and control.iconSize() == QSize(42, 42)
        assert_inside(window, window.start_button)
        assert_inside(window, window.gallery_button)
        assert window.start_button.width() >= 500 and window.start_button.height() >= 140
        center = window.start_button.mapTo(window, window.start_button.rect().center())
        assert abs(center.x() - window.width() / 2) <= 2
        assert abs(center.y() - window.height() / 2) < 70
        home = window.stack.currentWidget()
        logo = home.logo_rect()
        assert not home.logo.isNull() and logo.width() >= 120
        assert QRectF(home.rect()).contains(logo)
        assert logo.center().x() < center.x()
        assert not logo.intersects(QRectF(window.start_button.geometry()))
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
        assert not any(combo.isVisible() for combo in window.findChildren(QComboBox))
        window.show_page("processing")
        studio_app.processEvents()
        assert_inside(window, window.minimize_button)
    finally:
        window.close()


def test_custom_home_image_hides_logo_until_default_background_returns(studio_app, tmp_path):
    photo = tmp_path / "accueil.jpg"
    demo_photo().save(photo)
    window = BoothWindow(Settings(home_image=str(photo)))
    try:
        window.show()
        studio_app.processEvents()
        home = window.stack.currentWidget()
        assert not window.centralWidget().home_image.isNull()
        assert home.logo_rect().isEmpty()

        for fallback in ("", str(tmp_path / "introuvable.jpg")):
            window.settings.home_image = fallback
            window.refresh_settings()
            assert window.centralWidget().home_image.isNull()
            assert not home.logo_rect().isEmpty()

            window.settings.home_image = str(photo)
            window.refresh_settings()
            assert not window.centralWidget().home_image.isNull()
            assert home.logo_rect().isEmpty()
    finally:
        window.close()


@pytest.mark.parametrize("touch", [False, True])
def test_home_ignores_taps_on_the_background_and_logo(studio_app, touch):
    window = BoothWindow(Settings())
    try:
        window.show()
        studio_app.processEvents()
        home = window.stack.currentWidget()
        handle = window.windowHandle()
        device = QTest.createTouchDevice() if touch else None
        for home_point in (home.logo_rect().center().toPoint(), QPoint(home.width() - 12, 12)):
            point = home.mapTo(window, home_point)
            if touch:
                QTest.touchEvent(handle, device).press(0, point, handle).commit()
                QTest.touchEvent(handle, device).release(0, point, handle).commit()
            else:
                QTest.mouseClick(handle, Qt.MouseButton.LeftButton, pos=point)
            studio_app.processEvents()
            assert window.page_name == "home" and window.camera_thread is None
    finally:
        window.close()


@pytest.mark.parametrize(
    ("button_name", "expected_page"),
    [("gallery_button", "gallery"), ("start_button", "choice")],
)
@pytest.mark.parametrize("touch", [False, True])
def test_activating_home_buttons_uses_their_own_action(studio_app, monkeypatch, button_name, expected_page, touch):
    window = BoothWindow(Settings())
    gallery_loads = []
    monkeypatch.setattr(window.gallery, "load", gallery_loads.append)
    try:
        window.show()
        studio_app.processEvents()
        control = getattr(window, button_name)
        handle = window.windowHandle()
        point = control.mapTo(window, control.rect().center())
        if touch:
            device = QTest.createTouchDevice()
            QTest.touchEvent(handle, device).press(0, point, handle).commit()
            assert window.page_name == "home"
            QTest.touchEvent(handle, device).release(0, point, handle).commit()
        else:
            QTest.mouseClick(handle, Qt.MouseButton.LeftButton, pos=point)
        studio_app.processEvents()

        assert window.page_name == expected_page
        assert len(gallery_loads) == (expected_page == "gallery")
        assert window.camera_thread is None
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
        assert [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())] == [
            "Général", "Caméra", "Impression", "Templates", "Paramètres IA", "À propos",
        ]
        assert [dialog.ai_tabs.tabText(i) for i in range(dialog.ai_tabs.count())] == [
            "Moteur", "Styles fixes", "Styles personnels",
        ]
        manga = dialog.fixed_style_tabs.widget(0).findChild(QTextEdit)
        assert manga.toPlainText() == FIXED_STYLE_PROMPTS["Manga"]
        dialog.key_paste.click()
        assert dialog.key.text() == "fake-openai-test-key"
        assert dialog.key.echoMode() == QLineEdit.EchoMode.Password
        dialog.key_reveal.click()
        assert dialog.key.echoMode() == QLineEdit.EchoMode.Normal
        dialog.key_reveal.click()
        assert dialog.key.echoMode() == QLineEdit.EchoMode.Password
        assert dialog.key.text() == "fake-openai-test-key"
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
        window.start_processing()
        window.on_processed(session)
        studio_app.processEvents()
        assert_inside(window, window.result_duration)
        assert window.size() == QSize(900, 650)
        controls = [window.retry_ai, window.keep_photo] if failed else [window.print_button]
        for control in controls + [window.restart_button]:
            assert_inside(window, control)
            assert control.height() >= 100
            assert control.fontMetrics().horizontalAdvance(control.text()) + 50 <= control.width()
        assert window.result_image.height() >= 160
        assert window.copy_dialog is None
    finally:
        window.close()


def test_print_copies_dialog_has_touch_controls_and_bounds(studio_app):
    dialog = PrintCopiesDialog(1)
    try:
        dialog.show()
        studio_app.processEvents()
        for control in (dialog.copy_less, dialog.copy_more, dialog.cancel_button, dialog.confirm_button):
            assert_inside(dialog, control)
            assert control.width() >= 48 and control.height() >= 48
        assert dialog.copy_count.text() == "1 copie" and not dialog.copy_less.isEnabled()
        for _ in range(5):
            dialog.copy_more.click()
        assert dialog.copy_count.text() == "5 copies" and not dialog.copy_more.isEnabled()
        dialog.copy_less.click()
        assert dialog.copy_count.text() == "4 copies"
    finally:
        dialog.close()
