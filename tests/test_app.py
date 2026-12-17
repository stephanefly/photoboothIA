import time

from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
import pytest

from myselfieai.app import BoothWindow
from myselfieai.camera import CanonCamera
from myselfieai.config import EventSettings, ORIGINALS_FOLDER, PRINTS_FOLDER, Settings
from myselfieai.images import demo_photo, jpeg_bytes, open_photo
from myselfieai.printing import print_image
from myselfieai.settings_ui import SettingsDialog
from myselfieai.widgets import Job, pil_qimage
from myselfieai.workflow import create_session, finish_session


def wait_until(qt_app, condition, seconds=10):
    deadline = time.monotonic() + seconds
    while not condition():
        qt_app.processEvents()
        if time.monotonic() > deadline:
            raise AssertionError("Délai de test dépassé")
        time.sleep(0.01)
    qt_app.processEvents()


def interact_with_print_dialog(window, interaction):
    def respond():
        if window.copy_dialog is not None:
            interaction(window.copy_dialog)

    QTimer.singleShot(0, respond)
    window.print_button.click()


def test_fast_second_tap_on_style_does_not_start_camera(qt_app, tmp_path, monkeypatch):
    window = BoothWindow(Settings(output_dir=str(tmp_path)))
    selections = []
    monkeypatch.setattr(window, "start_camera", lambda manga, style: selections.append(style))
    window.show()
    QTest.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
    assert window.page_name == "choice"

    style = window.manga_button
    QTest.mouseDClick(style, Qt.MouseButton.LeftButton)
    QTest.mouseClick(style, Qt.MouseButton.LeftButton)
    assert selections == []

    wait_until(qt_app, lambda: window.page_tap_guard.elapsed() >= max(500, qt_app.doubleClickInterval()))
    QTest.mouseClick(style, Qt.MouseButton.LeftButton)
    assert selections == [style.accessibleName()]
    window.close()


def test_fast_second_tap_on_home_does_not_restart_session(qt_app, tmp_path):
    settings = Settings(output_dir=str(tmp_path))
    window = BoothWindow(settings)
    session = create_session(jpeg_bytes(demo_photo()), settings)
    window.on_processed(finish_session(session, settings))
    window.show()

    QTest.mouseClick(window.restart_button, Qt.MouseButton.LeftButton)
    assert window.page_name == "home"
    QTest.mouseDClick(window.start_button, Qt.MouseButton.LeftButton)
    QTest.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
    assert window.page_name == "home"

    wait_until(qt_app, lambda: window.page_tap_guard.elapsed() >= max(500, qt_app.doubleClickInterval()))
    QTest.mouseClick(window.start_button, Qt.MouseButton.LeftButton)
    assert window.page_name == "choice"
    window.close()


@pytest.mark.parametrize("manga, auto_transform, print_original", [
    (False, True, False), (True, True, False), (False, False, True), (True, True, True),
])
def test_full_touch_flow_simulation_and_pdf(qt_app, tmp_path, manga, auto_transform, print_original,
                                           print_to_test_pdf):
    from pypdf import PdfReader

    settings = Settings(output_dir=str(tmp_path), countdown=1, copies=2, auto_transform=auto_transform,
                        print_original_with_ai=print_original)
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
    assert window.copy_dialog is None
    pdf = window.session.final.with_suffix(".pdf")
    interact_with_print_dialog(window, lambda dialog: dialog.cancel_button.click())
    assert not pdf.exists() and not window.jobs and window.print_state == "idle"
    assert window.return_timer.isActive()
    choices = []

    def confirm_three(dialog):
        choices.append((dialog.copy_count.text(), window.return_timer.isActive(), pdf.exists()))
        window.print_button.click()  # Aucun second dialogue pendant le premier.
        dialog.copy_more.click()
        choices.append(dialog.copy_count.text())
        dialog.confirm_button.click()

    interact_with_print_dialog(window, confirm_three)
    assert choices == [("2 copies", False, False), "3 copies"]
    window.print_button.click()  # Double appui tactile : un seul travail.
    wait_until(qt_app, lambda: window.print_state == "submitted")
    assert len(PdfReader(pdf).pages) == 3
    if manga and print_original:
        original_print = window.session.original_print
        assert original_print is not None
        assert len(PdfReader(original_print.with_suffix(".pdf")).pages) == 3
        assert open_photo(original_print).tobytes() != open_photo(window.session.final).tobytes()
    else:
        assert window.session.original_print is None
    assert not window.print_button.isEnabled()
    assert window.copy_dialog is None
    assert settings.copies == 2
    wait_until(qt_app, lambda: not window.jobs)
    window.restart_button.click()
    assert window.page_name == "home"
    session = create_session(jpeg_bytes(demo_photo()), settings)
    window.on_processed(finish_session(session, settings))
    assert window.print_copies == 2
    assert window.close()


def test_ai_photo_review_allows_retake_and_waits_for_validation(qt_app, tmp_path, monkeypatch):
    from PIL import Image

    calls = []

    class FakeProvider:
        def transform(self, photo, prompt):
            calls.append(("transform", prompt))
            return photo

    def submit(path, settings):
        calls.append(("print", path))
        return "Envoyé"

    monkeypatch.setattr("myselfieai.workflow.make_provider", lambda *_: FakeProvider())
    monkeypatch.setattr("myselfieai.app.print_image", submit)
    frame = tmp_path / "frame.png"
    overlay = Image.new("RGBA", (1500, 1000))
    overlay.paste((255, 0, 0, 255), (0, 0, 750, 1000))
    overlay.save(frame)
    settings = Settings(output_dir=str(tmp_path), countdown=1, auto_print=True,
                        template=str(frame),
                        style_prompts={"BD": "Portrait de bande dessinée"})
    window = BoothWindow(settings)
    window.resize(900, 650)
    window.show()
    try:
        window.start_button.click()
        next(control for control in window.style_buttons if control.accessibleName() == "BD").click()

        def capture_for_review():
            wait_until(qt_app, lambda: window.shutter_button.isEnabled())
            window.shutter_button.click()
            wait_until(qt_app, lambda: window.page_name == "photo_review" and window.retake_button.isEnabled())
            assert window.original_preview.image == pil_qimage(open_photo(jpeg_bytes(demo_photo())))
            assert window.original_preview.height() > 300
            assert window.retake_button.height() >= 100 and window.transform_button.height() >= 100
            assert window.session is None and window.return_timer.isActive()
            assert not list((settings.output_path() / ORIGINALS_FOLDER).glob("*.jpg"))
            assert not list((settings.output_path() / PRINTS_FOLDER).glob("*.jpg"))
            window.submit_print()
            assert not calls

        capture_for_review()
        window.retake_button.click()
        assert window.page_name == "capture" and window.pending_photo is None
        assert not window.return_timer.isActive()
        capture_for_review()

        control = window.transform_button
        handle = window.windowHandle()
        device = QTest.createTouchDevice()
        point = control.mapTo(window, control.rect().center())
        QTest.touchEvent(handle, device).press(0, point, handle).commit()
        QTest.touchEvent(handle, device).release(0, point, handle).commit()
        wait_until(qt_app, lambda: window.page_name in {"processing", "result"})
        window.transform_button.click()  # Deuxième activation, même si le premier appui a déjà changé de page.
        wait_until(qt_app, lambda: window.print_state == "submitted" and not window.jobs)
        assert window.page_name == "result" and window.pending_photo is None
        assert calls == [("transform", "Portrait de bande dessinée"), ("print", window.session.final)]
        assert list((settings.output_path() / ORIGINALS_FOLDER).glob("*.jpg")) == [window.session.original]
    finally:
        window.close()


@pytest.mark.parametrize("manga", [False, True])
def test_template_chains_captures_and_replaces_one_photo(qt_app, tmp_path, monkeypatch, manga):
    from PIL import Image
    from myselfieai.camera import SimulationCamera

    frame = tmp_path / "trois-cases.png"
    overlay = Image.new("RGBA", (600, 400), "white")
    for left in (25, 225, 425):
        overlay.paste((0, 0, 0, 0), (left, 80, left + 150, 320))
    overlay.save(frame)
    colors = iter(["red", "black", "blue", "gold", "lime"])
    monkeypatch.setattr(SimulationCamera, "capture", lambda _: Image.new("RGB", (150, 240), next(colors)))
    prompts = []
    prints = []

    class Provider:
        def transform(self, photo, prompt):
            prompts.append(prompt)
            return photo

    monkeypatch.setattr("myselfieai.workflow.make_provider", lambda *_: Provider())
    monkeypatch.setattr("myselfieai.app.print_image", lambda path, _: prints.append(path) or "Envoyé")
    window = BoothWindow(Settings(output_dir=str(tmp_path), template=str(frame), auto_print=True,
                                  auto_transform=True, countdown=1))
    try:
        window.start_camera(manga)
        wait_until(qt_app, lambda: window.shutter_button.isEnabled())
        assert window.shutter_button.text() == "Prendre la photo 1 / 3"
        window.shutter_button.click()
        wait_until(qt_app, lambda: window.page_name == "series_review" and window.camera_thread is None)
        first, middle, last = window.series_captures
        assert [control.text() for control in window.series_retake_buttons] == [
            "Reprendre la photo 1", "Reprendre la photo 2", "Reprendre la photo 3",
        ]
        assert not prompts and not prints
        for _ in range(2):
            window.series_retake_buttons[1].click()
            assert window.page_name == "capture"
            assert window.shutter_button.text() == "Prendre la photo 2 / 3"
            wait_until(qt_app, lambda: window.page_name == "series_review" and window.camera_thread is None)
            assert len(window.series_captures) == 3
            assert window.series_captures[0] == first and window.series_captures[2] == last
            assert window.series_captures[1] != middle
            middle = window.series_captures[1]
            assert not prompts and not prints
        assert not list(tmp_path.rglob("*.jpg"))
        window.series_validate_button.click()
        window.series_validate_button.click()
        wait_until(qt_app, lambda: window.print_state == "submitted" and not window.jobs)
        assert len(window.session.extra_originals) == 2
        assert len(prompts) == (3 if manga else 0)
        assert prints == [window.session.final]
        with Image.open(window.session.final) as montage:
            for channel, position in enumerate((100, 300, 500)):
                pixel = montage.getpixel((round(montage.width * position / 600), montage.height // 2))
                assert pixel[channel] > 240 and sum(pixel) - pixel[channel] < 24
    finally:
        window.close()


def test_ai_photo_review_timeout_discards_unvalidated_photo(qt_app, tmp_path):
    settings = Settings(output_dir=str(tmp_path), auto_transform=False)
    window = BoothWindow(settings)
    try:
        window.start_camera(True)
        wait_until(qt_app, lambda: window.shutter_button.isEnabled())
        window.camera_thread.shutter.set()
        wait_until(qt_app, lambda: window.page_name == "photo_review" and window.camera_thread is None)
        window.return_timer.start(20)
        wait_until(qt_app, lambda: window.page_name == "home" and not window.jobs)
        assert window.pending_photo is None and window.original_preview.image.isNull()
        assert not list(tmp_path.rglob("*.jpg"))
    finally:
        window.close()


def test_ai_failure_retry_and_keep_original(qt_app, tmp_path, monkeypatch):
    window = BoothWindow(Settings(output_dir=str(tmp_path), ai_provider="gemini"))
    window.show()
    window.manga = True
    session = create_session(jpeg_bytes(demo_photo()), window.settings)
    finish_session(session, window.settings, manga=True, key="")
    window.on_processed(session)
    assert window.retry_ai.isVisible() and window.keep_photo.isVisible()
    assert not window.print_button.isVisible()
    assert window.copy_dialog is None
    # Aucun appel externe : le connecteur échoue de nouveau sans clé.
    monkeypatch.setattr("myselfieai.app.get_api_key", lambda provider: "")
    window.retry_ai.click()
    wait_until(qt_app, lambda: window.page_name == "result")
    assert window.session.ai_error
    window.keep_photo.click()
    wait_until(qt_app, lambda: window.page_name == "result" and window.session.final is not None)
    assert not window.session.ai_error
    assert window.print_button.isVisible()
    assert window.copy_dialog is None
    wait_until(qt_app, lambda: not window.jobs)
    window.close()


def test_gallery_reprints_existing_photo_from_other_event(qt_app, tmp_path, print_to_test_pdf):
    from pypdf import PdfReader

    settings = Settings(events={
        "gala": EventSettings("Gala", output_dir=str(tmp_path), orientation="portrait"),
        "soirée": EventSettings("Soirée", output_dir=str(tmp_path)),
    }, active_event="gala")
    settings.activate_event("gala")
    gala = finish_session(create_session(jpeg_bytes(demo_photo()), settings), settings)
    settings.activate_event("soirée")
    current = create_session(jpeg_bytes(demo_photo()), settings)
    window = BoothWindow(settings)
    window.resize(900, 650)
    window.show()
    try:
        window.gallery_button.click()
        assert window.page_name == "gallery"
        wait_until(qt_app, lambda: window.gallery.current_photo() is not None and not window.jobs)
        assert window.gallery.current_photo().original == current.original
        tile = window.gallery.thumbnails.item(0)
        assert not tile.icon().isNull() and window.gallery.thumbnails.visualItemRect(tile).height() >= 108
        assert not window.gallery.reprint.isEnabled()

        window.gallery.events.setCurrentIndex(0)
        assert window.gallery.thumbnails.count() == 2
        row = next(index for index, photo in enumerate(window.gallery.page_photos) if photo.original == gala.original)
        window.gallery.thumbnails.setCurrentRow(row)
        wait_until(qt_app, lambda: window.gallery.reprint.isEnabled() and not window.jobs)
        assert window.gallery.selected_layout == (("photo", "portrait"), True)
        window.gallery.original.click()
        wait_until(qt_app, lambda: not window.gallery.preview.image.isNull() and not window.jobs)
        assert window.gallery.showing_original and window.gallery.reprint.isEnabled()
        pdf = gala.final.with_suffix(".pdf")
        QTimer.singleShot(0, lambda: window.copy_dialog.cancel_button.click())
        window.gallery.reprint.click()
        assert not pdf.exists()

        def reprint_two():
            window.gallery.reprint.click()  # Aucun second dialogue pendant le premier.
            window.copy_dialog.copy_more.click()
            window.copy_dialog.confirm_button.click()

        original_bytes, print_bytes = gala.original.read_bytes(), gala.final.read_bytes()
        QTimer.singleShot(0, reprint_two)
        window.gallery.reprint.click()
        window.gallery.reprint.click()  # Aucun double envoi.
        wait_until(qt_app, lambda: not window.busy and not window.jobs)
        assert window.page_name == "gallery" and window.settings.active_event == "soirée"
        assert "Envoyé" in window.gallery.status.text()
        document = PdfReader(pdf)
        assert len(document.pages) == 2
        size = document.pages[0].mediabox
        assert size.width < size.height
        assert gala.original.read_bytes() == original_bytes and gala.final.read_bytes() == print_bytes
        assert window.camera_thread is None and window.session is None
        window.home_button.click()
        assert window.page_name == "home"
    finally:
        wait_until(qt_app, lambda: not window.jobs)
        window.close()


def test_auto_print_exactly_once_and_return_timer(qt_app, tmp_path, monkeypatch):
    calls = []
    def fake_print(path, settings):
        calls.append(settings.copies)
        time.sleep(0.1)
        return "Envoyé"
    monkeypatch.setattr("myselfieai.app.print_image", fake_print)
    monkeypatch.setattr("myselfieai.app.PrintCopiesDialog",
                        lambda *args: pytest.fail("L’impression automatique ne doit pas ouvrir le choix des copies."))
    window = BoothWindow(Settings(output_dir=str(tmp_path), auto_print=True, copies=4))
    window.show()
    session = create_session(jpeg_bytes(demo_photo()), window.settings)
    finish_session(session, window.settings)
    window.on_processed(session)
    assert window.copy_dialog is None
    wait_until(qt_app, lambda: window.print_state == "submitted")
    window.submit_print()
    assert calls == [4]
    assert window.return_timer.isActive()
    window.return_timer.start(20)
    wait_until(qt_app, lambda: window.page_name == "home" and not window.jobs)
    window.close()


def test_print_failure_keeps_file_and_does_not_auto_retry(qt_app, tmp_path, monkeypatch):
    calls = []
    def offline(path, settings):
        calls.append(settings.copies)
        if len(calls) == 1:
            raise RuntimeError("Imprimante hors ligne")
        return "Envoyé"
    monkeypatch.setattr("myselfieai.app.print_image", offline)
    window = BoothWindow(Settings(output_dir=str(tmp_path)))
    session = create_session(jpeg_bytes(demo_photo()), window.settings)
    finish_session(session, window.settings)
    window.on_processed(session)
    window.submit_print()
    wait_until(qt_app, lambda: window.print_state == "failed" and not window.jobs)
    assert session.final.exists()
    assert calls == [1]
    assert not window.return_timer.isActive()
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    def confirm_two(dialog):
        dialog.copy_more.click()
        dialog.confirm_button.click()

    interact_with_print_dialog(window, confirm_two)
    wait_until(qt_app, lambda: window.print_state == "submitted" and not window.jobs)
    assert calls == [1, 2]
    window.close()


def test_second_print_failure_retries_only_original(qt_app, tmp_path, monkeypatch):
    calls = []

    def print_or_fail(path, settings):
        calls.append((path, settings.copies))
        if len(calls) == 2:
            raise RuntimeError("Imprimante hors ligne")
        return "Envoyé"

    monkeypatch.setattr("myselfieai.app.print_image", print_or_fail)
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    settings = Settings(output_dir=str(tmp_path), auto_print=True, print_original_with_ai=True, copies=2)
    window = BoothWindow(settings)
    session = create_session(jpeg_bytes(demo_photo()), settings)
    window.on_processed(finish_session(session, settings, manga=True))
    wait_until(qt_app, lambda: window.print_state == "failed" and not window.jobs)
    assert session.original_print.is_file()
    assert window.print_button.text() == "Réessayer l’original"

    window.print_button.click()
    wait_until(qt_app, lambda: window.print_state == "submitted" and not window.jobs)
    assert calls == [(session.final, 2), (session.original_print, 2), (session.original_print, 2)]
    window.close()


def test_pdf_format_portrait(qt_app, tmp_path):
    from pypdf import PdfReader
    path = tmp_path / "portrait.jpg"
    demo_photo().save(path)
    print_image(path, Settings(orientation="portrait", copies=2), path.with_suffix(".pdf"))
    document = PdfReader(path.with_suffix('.pdf'))
    assert len(document.pages) == 2
    size = document.pages[0].mediabox
    width, height = float(size.width), float(size.height)
    assert abs(width / height - 2 / 3) < 0.01
    assert abs(width / 72 * 25.4 - 100) < 0.5


def test_settings_preview_and_test_print(qt_app, tmp_path, monkeypatch, print_to_test_pdf):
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
    root.mkdir()
    (root / "settings.json").write_text('{"bundled_styles_version": 1}', encoding="utf-8")
    dialog = SettingsDialog(Settings.load(root))
    assert not dialog.auto_transform.isChecked()
    dialog.auto_transform.click()
    dialog.template.setText(str(frame))
    dialog.countdown.setValue(6)
    dialog.add_style("Mon style", "My custom manga prompt")
    dialog.save()
    loaded = Settings.load(root)
    assert loaded.countdown == 6
    assert loaded.auto_transform is True
    assert loaded.style_prompts == {"Mon style": "My custom manga prompt"}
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
    dialog.tabs.setCurrentIndex(4)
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
    assert window.window_button.accessibleName() == "Fenêtre"
    restore_icon = window.window_button.icon().pixmap(window.window_button.iconSize()).toImage()
    window.window_button.click()
    qt_app.processEvents()
    assert not window.isFullScreen() and window.window_button.accessibleName() == "Plein écran"
    assert window.window_button.icon().pixmap(window.window_button.iconSize()).toImage() != restore_icon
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
