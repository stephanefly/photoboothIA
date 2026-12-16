import time

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QMessageBox
import pytest

from myselfieai.app import BoothWindow
from myselfieai.camera import CanonCamera
from myselfieai.config import Settings
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.printing import print_image
from myselfieai.settings_ui import SettingsDialog
from myselfieai.widgets import Job
from myselfieai.workflow import create_session, finish_session


def wait_until(qt_app, condition, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition():
        qt_app.processEvents()
        if time.monotonic() > deadline:
            raise AssertionError("Délai de test dépassé")
        time.sleep(0.01)
    qt_app.processEvents()


@pytest.mark.parametrize("manga, auto_transform", [(False, True), (True, True), (False, False)])
def test_full_touch_flow_simulation_and_pdf(qt_app, tmp_path, manga, auto_transform):
    settings = Settings(output_dir=str(tmp_path), countdown=1, copies=2, auto_transform=auto_transform)
    window = BoothWindow(settings)
    window.show()
    window.start_button.click()
    (window.manga_button if manga else window.classic_button).click()
    wait_until(qt_app, lambda: window.shutter_button.isEnabled())
    window.shutter_button.click()
    assert not window.home_button.isEnabled()
    wait_until(qt_app, lambda: window.page_name == "result")
    assert window.session.final.exists()
    assert window.session.simulated == manga
    window.print_button.click()
    window.print_button.click()  # Double appui tactile : un seul travail.
    wait_until(qt_app, lambda: window.print_state == "submitted")
    assert window.session.final.with_suffix(".pdf").read_bytes().startswith(b"%PDF")
    assert not window.print_button.isEnabled()
    wait_until(qt_app, lambda: not window.jobs)
    window.restart_button.click()
    assert window.page_name == "home"
    assert window.close()


def test_ai_photo_review_allows_retake_and_waits_for_validation(qt_app, tmp_path, monkeypatch):
    transforms = []
    prints = []

    def transform(session, settings, **kwargs):
        transforms.append((session.original, settings.prompt))
        return finish_session(session, settings, **kwargs)

    monkeypatch.setattr("myselfieai.app.finish_session", transform)
    monkeypatch.setattr("myselfieai.app.print_image", lambda path, settings: prints.append(path))
    settings = Settings(output_dir=str(tmp_path), countdown=1, auto_transform=False, auto_print=True,
                        style_prompts={"BD": "Portrait de bande dessinée", "Manga": "Portrait manga"})
    window = BoothWindow(settings)
    window.show()
    window.start_button.click()
    window.style_buttons[0].click()

    def capture_for_review():
        wait_until(qt_app, lambda: window.shutter_button.isEnabled())
        window.shutter_button.click()
        wait_until(qt_app, lambda: window.page_name == "photo_review" and window.retake_button.isEnabled())
        assert not window.original_preview.image.isNull()
        assert window.session.final is None
        assert not transforms and not prints

    capture_for_review()
    first_original = window.session.original
    window.retake_button.click()
    capture_for_review()
    second_original = window.session.original
    assert second_original != first_original
    window.transform_button.click()
    window.transform_button.click()
    wait_until(qt_app, lambda: window.print_state == "submitted" and not window.jobs)
    assert transforms == [(second_original, "Portrait de bande dessinée")]
    assert prints == [window.session.final]
    assert window.close()


def test_ai_failure_retry_and_keep_original(qt_app, tmp_path, monkeypatch):
    window = BoothWindow(Settings(output_dir=str(tmp_path), ai_provider="gemini"))
    window.show()
    window.manga = True
    session = create_session(jpeg_bytes(demo_photo()), window.settings)
    finish_session(session, window.settings, manga=True, key="")
    window.on_processed(session)
    assert window.retry_ai.isVisible() and window.keep_photo.isVisible()
    assert not window.print_button.isVisible()
    # Aucun appel externe : le connecteur échoue de nouveau sans clé.
    monkeypatch.setattr("myselfieai.app.get_api_key", lambda provider: "")
    window.retry_ai.click()
    wait_until(qt_app, lambda: window.page_name == "result")
    assert window.session.ai_error
    window.keep_photo.click()
    wait_until(qt_app, lambda: window.page_name == "result" and window.session.final is not None)
    assert not window.session.ai_error
    assert window.print_button.isVisible()
    wait_until(qt_app, lambda: not window.jobs)
    window.close()


def test_auto_print_exactly_once_and_return_timer(qt_app, tmp_path, monkeypatch):
    calls = []
    def fake_print(path, settings):
        calls.append(path)
        time.sleep(0.1)
        return "Envoyé"
    monkeypatch.setattr("myselfieai.app.print_image", fake_print)
    window = BoothWindow(Settings(output_dir=str(tmp_path), auto_print=True))
    session = create_session(jpeg_bytes(demo_photo()), window.settings)
    finish_session(session, window.settings)
    window.on_processed(session)
    wait_until(qt_app, lambda: window.print_state == "submitted")
    window.submit_print()
    assert len(calls) == 1
    assert window.return_timer.isActive()
    window.return_timer.start(20)
    wait_until(qt_app, lambda: window.page_name == "home" and not window.jobs)
    window.close()


def test_print_failure_keeps_file_and_does_not_auto_retry(qt_app, tmp_path, monkeypatch):
    calls = []
    def offline(path, settings):
        calls.append(path)
        raise RuntimeError("Imprimante hors ligne")
    monkeypatch.setattr("myselfieai.app.print_image", offline)
    window = BoothWindow(Settings(output_dir=str(tmp_path)))
    session = create_session(jpeg_bytes(demo_photo()), window.settings)
    finish_session(session, window.settings)
    window.on_processed(session)
    window.submit_print()
    wait_until(qt_app, lambda: window.print_state == "failed" and not window.jobs)
    assert session.final.exists()
    assert len(calls) == 1
    assert not window.return_timer.isActive()
    window.close()


def test_pdf_format_portrait(qt_app, tmp_path):
    from PySide6.QtPdf import QPdfDocument
    path = tmp_path / "portrait.jpg"
    demo_photo().save(path)
    print_image(path, Settings(orientation="portrait", copies=2))
    doc = QPdfDocument()
    assert doc.load(str(path.with_suffix(".pdf"))) == QPdfDocument.Error.None_
    assert doc.pageCount() == 2
    size = doc.pagePointSize(0)
    assert abs(size.width() / size.height() - 2 / 3) < 0.01
    assert abs(size.width() / 72 * 25.4 - 100) < 0.5


def test_settings_preview_and_test_print(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr("myselfieai.settings_ui.data_dir", lambda: tmp_path)
    dialog = SettingsDialog(Settings())
    dialog.update_preview()
    assert not dialog.preview.image.isNull()
    dialog.test_print()
    wait_until(qt_app, lambda: not dialog.jobs)
    assert "PDF créé" in dialog.test_status.text()
    assert len(list((tmp_path / "tests").glob("*.pdf"))) == 1
    dialog.close()


def test_ui_remains_responsive_during_background_job(qt_app):
    ticks = []
    timer = QTimer()
    timer.setInterval(10)
    timer.timeout.connect(lambda: ticks.append(1))
    done = []
    job = Job(lambda: time.sleep(0.2))
    job.finished.connect(lambda: done.append(True))
    timer.start()
    job.start()
    wait_until(qt_app, lambda: done)
    timer.stop()
    job.wait()
    assert len(ticks) >= 5


def test_canon_requires_real_windows_sdk(tmp_path, monkeypatch):
    monkeypatch.setattr('myselfieai.canon.sdk_folder', lambda settings: tmp_path / 'sdk_absent')
    with pytest.raises(RuntimeError, match="EDSDK"):
        CanonCamera(Settings(camera="canon"))


def test_camera_failure_releases_guest_flow(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: QMessageBox.StandardButton.Ok)
    window = BoothWindow(Settings(camera="canon", canon_sdk_dir=str(tmp_path / 'sdk_absent')))
    window.start_camera(False)
    wait_until(qt_app, lambda: window.camera_thread is None)
    assert not window.busy
    assert window.home_button.isEnabled()
    assert not window.shutter_button.isEnabled()
    window.go_home()
    assert window.page_name == "home"
    window.close()


def test_settings_save_imports_frame_and_preserves_single_prompt(qt_app, tmp_path, monkeypatch):
    from PIL import Image
    root = tmp_path / "appdata"
    monkeypatch.setattr("myselfieai.settings_ui.data_dir", lambda: root)
    monkeypatch.setattr("myselfieai.config.data_dir", lambda: root)
    frame = tmp_path / "frame.png"
    Image.new("RGBA", (1500, 1000), (0, 0, 0, 0)).save(frame)
    dialog = SettingsDialog(Settings())
    dialog.template.setText(str(frame))
    dialog.countdown.setValue(6)
    dialog.auto_transform.setChecked(False)
    dialog.prompt.setPlainText("My custom manga prompt")
    dialog.save()
    loaded = Settings.load(root)
    assert loaded.countdown == 6
    assert loaded.auto_transform is False
    assert loaded.prompt == "My custom manga prompt"
    assert loaded.template != str(frame)
    assert loaded.template.startswith(str(root / "assets"))
    assert loaded.template.endswith(".png")
    dialog.close()


def test_live_preview_continues_during_countdown(qt_app, tmp_path):
    window = BoothWindow(Settings(output_dir=str(tmp_path), countdown=2))
    window.start_camera(False)
    wait_until(qt_app, lambda: window.shutter_button.isEnabled())
    window.start_countdown()
    image = window.live.image.copy()
    window.live.set_image(type(image)())
    wait_until(qt_app, lambda: not window.live.image.isNull())
    assert window.busy and not window.shutter_button.isEnabled()
    wait_until(qt_app, lambda: window.page_name == "result" and not window.jobs)
    window.close()


def test_ai_panel_offers_only_openai_and_local_and_keeps_legacy_data_on_cancel(qt_app, monkeypatch):
    monkeypatch.setattr("myselfieai.settings_ui.get_api_key", lambda provider: "" if provider == "openai" else "gemini-test")
    original = Settings(ai_provider="gemini")
    dialog = SettingsDialog(original)
    dialog.show()
    dialog.tabs.setCurrentIndex(2)
    qt_app.processEvents()
    assert dialog.key.text() == ""
    assert "déjà disponible" not in dialog.key.placeholderText()
    assert dialog.openai_model.isVisible()
    assert [dialog.provider.itemData(i) for i in range(dialog.provider.count())] == ["openai", "local"]
    assert not hasattr(dialog, "model")
    value = dialog.collect()
    assert value.ai_provider == "openai" and value.openai_model == "gpt-image-2.6-sunburst"
    assert value.ai_model == "gemini-2.5-flash-image"
    dialog.reject()
    assert original.ai_provider == "gemini"
    dialog.close()


def test_gemini_key_does_not_enable_openai_guest_mode(qt_app, monkeypatch):
    monkeypatch.setattr("myselfieai.app.get_api_key", lambda provider: "gemini-key" if provider == "gemini" else "")
    window = BoothWindow(Settings(ai_provider="openai"))
    assert not window.manga_button.isEnabled()
    assert "Manga indisponible" in window.choice_note.text()
    window.close()


def test_quit_button_confirm_and_cancel(qt_app, monkeypatch):
    window = BoothWindow(Settings())
    window.show()
    assert window.quit_button.isVisible()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    window.quit_button.click()
    assert window.isVisible() and not window.quitting
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window.quit_button.click()
    assert not window.isVisible() and window.quitting


def test_quit_during_countdown_releases_camera_without_capture(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    window = BoothWindow(Settings(output_dir=str(tmp_path), countdown=3))
    window.show()
    window.start_camera(False)
    wait_until(qt_app, lambda: window.shutter_button.isEnabled())
    window.start_countdown()
    window.quit_button.click()
    wait_until(qt_app, lambda: not window.isVisible())
    assert not window.countdown_timer.isActive()
    assert window.camera_thread is None
    assert not list(tmp_path.iterdir())


def test_quit_waits_for_processing_and_prevents_auto_print(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    printed = []
    monkeypatch.setattr("myselfieai.app.print_image", lambda *args: printed.append(True))
    settings = Settings(output_dir=str(tmp_path), auto_print=True)
    window = BoothWindow(settings)
    window.show()
    session = create_session(jpeg_bytes(demo_photo()), settings)
    def work():
        time.sleep(0.2)
        return finish_session(session, settings)
    window.start_processing()
    window.run_job(work, window.on_processed, window.processing_failed)
    window.quit_button.click()
    assert window.isVisible() and window.quitting
    wait_until(qt_app, lambda: not window.isVisible())
    assert session.final.exists()
    assert not printed
    assert not window.jobs and not window.return_timer.isActive()


def test_cancel_quit_resumes_result_timer(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.No)
    settings = Settings(output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    finish_session(session, settings)
    window = BoothWindow(settings)
    window.show()
    window.on_processed(session)
    window.quit_button.click()
    assert window.return_timer.isActive()
    assert window.isVisible() and not window.quitting
    window.close()


def test_window_button_exits_fullscreen_and_allows_resize(qt_app):
    window = BoothWindow(Settings())
    window.showFullScreen()
    qt_app.processEvents()
    assert window.window_button.text() == "Fenêtre"
    window.window_button.click()
    qt_app.processEvents()
    assert not window.isFullScreen() and window.window_button.text() == "Plein écran"
    window.resize(1150, 780)
    qt_app.processEvents()
    assert window.width() == 1150 and window.height() == 780
    window.window_button.click()
    qt_app.processEvents()
    assert window.isFullScreen()
    window.close()


def test_minimize_keeps_processing_running(qt_app, tmp_path):
    settings = Settings(output_dir=str(tmp_path))
    window = BoothWindow(settings)
    window.showFullScreen()
    session = create_session(jpeg_bytes(demo_photo()), settings)
    def work():
        time.sleep(0.2)
        return finish_session(session, settings)
    window.start_processing()
    window.run_job(work, window.on_processed, window.processing_failed)
    assert window.minimize_button.isEnabled() and window.window_button.isEnabled()
    window.minimize_button.click()
    qt_app.processEvents()
    assert window.isMinimized()
    wait_until(qt_app, lambda: window.page_name == "result" and not window.jobs)
    assert window.isMinimized() and session.final.exists()
    window.showNormal()
    window.close()


def test_api_diagnostic_is_accessible_and_saved_without_secret(qt_app, tmp_path, monkeypatch):
    import json
    from io import BytesIO
    from urllib.error import HTTPError
    def opener(req, timeout):
        body = {"error": {"code": "billing_hard_limit_reached", "message": "private-test-key private-prompt"}}
        raise HTTPError(req.full_url, 400, "private-test-key", {"x-request-id": "req_demo"},
                        BytesIO(json.dumps(body).encode()))
    monkeypatch.setattr("myselfieai.ai.request.urlopen", opener)
    settings = Settings(output_dir=str(tmp_path), ai_provider="openai")
    session = create_session(jpeg_bytes(demo_photo()), settings)
    finish_session(session, settings, manga=True, key="private-test-key")
    details = (session.directory / "diagnostic_ia.txt").read_text(encoding="utf-8")
    assert "billing_hard_limit_reached" in details and "HTTP : 400" in details
    assert "private-test-key" not in details and "private-prompt" not in details
    window = BoothWindow(settings)
    window.show()
    window.on_processed(session)
    opened = []
    def show(parent, value):
        assert not window.return_timer.isActive()
        opened.append(value)
    monkeypatch.setattr("myselfieai.app.show_diagnostic", show)
    assert window.details_button.isVisible()
    window.details_button.click()
    assert opened == [details]
    assert window.return_timer.isActive()
    # Garder l’original retire le diagnostic courant et conserve l’historique local.
    finish_session(session, settings, keep_original=True)
    window.on_processed(session)
    assert not window.details_button.isVisible() and not session.ai_details
    assert session.final.exists()
    window.close()
