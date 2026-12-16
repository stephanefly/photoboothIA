import json
from pathlib import Path

from PIL import Image, ImageDraw
from PySide6.QtWidgets import QInputDialog, QMessageBox
import pytest

from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.images import demo_photo, frame_fingerprint, jpeg_bytes
from myselfieai.settings_ui import SettingsDialog
from myselfieai.workflow import create_session, finish_session


def frame(path, size, color):
    image = Image.new("RGBA", size, color)
    ImageDraw.Draw(image).rectangle((20, 20, size[0] - 21, size[1] - 21), fill=(0, 0, 0, 0))
    image.save(path)
    return str(path)


def test_events_keep_drafts_templates_and_capture_folders(qt_app, tmp_path, monkeypatch):
    root = tmp_path / "profile"
    root.mkdir()
    monkeypatch.setattr("myselfieai.config.data_dir", lambda: root)
    monkeypatch.setattr("myselfieai.settings_ui.data_dir", lambda: root)
    landscape = frame(tmp_path / "Mariage.png", (180, 120), "red")
    portrait = frame(tmp_path / "Gala.png", (120, 180), "green")
    welcome_landscape = tmp_path / "Accueil Mariage.jpg"
    welcome_portrait = tmp_path / "Accueil Gala.png"
    Image.new("RGB", (192, 108), "red").save(welcome_landscape)
    Image.new("RGB", (108, 192), "green").save(welcome_portrait)
    previous_photos = tmp_path / "ancien dossier"
    fingerprint = frame_fingerprint(landscape)
    placement = {"zone": [10, 10, 60, 70], "fill": False}
    (root / "settings.json").write_text(json.dumps({
        "output_dir": str(previous_photos), "template": landscape, "orientation": "paysage",
        "frame_layout_version": 1, "frame_layouts": {fingerprint: placement}, "camera": "webcam",
    }), encoding="utf-8")
    def unexpected_warning(parent, title, message):
        pytest.fail(f"{title} · {message}")

    monkeypatch.setattr(QMessageBox, "warning", unexpected_warning)
    names = iter(["Gala / 2026", "Mariage"])
    monkeypatch.setattr(QInputDialog, "getText", lambda *args, **kwargs: (next(names), True))
    dialog = SettingsDialog(Settings.load(root))
    try:
        default = dialog.value.active_event
        assert dialog.output.text() == str(previous_photos)
        assert dialog.template.text() == landscape
        assert not dialog.home_image.text()
        dialog.home_image.setText(str(welcome_landscape))
        dialog.add_event()
        gala = dialog.value.active_event
        new_folder = dialog.selected_event_folder()
        assert new_folder.parent == previous_photos and new_folder.name.startswith("Gala - 2026")
        assert not dialog.template.text() and not dialog.value.frame_layouts and not dialog.home_image.text()
        dialog.template.setText(portrait)
        dialog.home_image.setText(str(welcome_portrait))
        dialog.orientation.setCurrentIndex(dialog.orientation.findData("portrait"))
        dialog.event_picker.setCurrentIndex(dialog.event_picker.findData(default))
        assert dialog.template.text() == landscape and dialog.orientation.currentData() == "paysage"
        assert dialog.home_image.text() == str(welcome_landscape)
        assert dialog.value.frame_layouts[fingerprint] == placement
        dialog.rename_event()
        dialog.save()
        assert dialog.result() == dialog.DialogCode.Accepted
    finally:
        dialog.close()

    settings = Settings.load(root)
    assert settings.active_event == default and settings.events[default].name == "Mariage"
    assert settings.camera == "webcam" and settings.frame_layouts[fingerprint] == placement
    assert Path(settings.events[gala].template).parent == root / "assets"
    assert Path(settings.events[gala].template).is_file()
    assert Path(settings.events[default].home_image).parent == root / "assets"
    assert Path(settings.events[gala].home_image).parent == root / "assets"
    window = BoothWindow(settings)
    try:
        assert window.centralWidget().home_image.size().toTuple() == (192, 108)
        settings.activate_event(gala)
        window.refresh_settings()
        assert window.centralWidget().home_image.size().toTuple() == (108, 192)
    finally:
        window.close()
    assert previous_photos.is_dir() and new_folder.is_dir()
    for event_id, folder, size, pixel in [
        (default, previous_photos / "Mariage", (1772, 1181), (255, 0, 0)),
        (gala, new_folder, (1181, 1772), (0, 128, 0)),
    ]:
        settings.activate_event(event_id)
        session = create_session(jpeg_bytes(demo_photo()), settings)
        finish_session(session, settings)
        assert session.event_directory == folder
        assert session.original.parent == folder / "Originals" and session.final.parent == folder / "Prints"
        assert session.original.name == session.final.name
        with Image.open(session.final) as final:
            assert final.size == size
            assert all(abs(result - expected) < 3 for result, expected in zip(final.getpixel((0, 0)), pixel))
    settings.save(root)
    assert Settings.load(root).active_event == gala

    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Yes)
    dialog = SettingsDialog(Settings.load(root))
    try:
        dialog.remove_event()
        dialog.home_image.clear()
        dialog.save()
        assert dialog.result() == dialog.DialogCode.Accepted
        reloaded = Settings.load(root)
        assert set(reloaded.events) == {default} and not reloaded.home_image
        assert session.final.is_file()
    finally:
        dialog.close()


def test_previous_automatic_event_folder_is_preserved(tmp_path, monkeypatch):
    root = tmp_path / "profile"
    monkeypatch.setattr("myselfieai.config.data_dir", lambda: root)
    key = "1234567890abcdef"
    previous = root / "events" / "Mariage-12345678" / "photos" / "ancienne-session"
    previous.mkdir(parents=True)
    old_photo = previous / "original.jpg"
    old_photo.write_bytes(b"ancien original")
    (root / "settings.json").write_text(json.dumps({
        "active_event": key, "events": {key: {"name": "Mariage", "output_dir": str(previous.parent)}},
    }), encoding="utf-8")
    settings = Settings.load(root)
    session = finish_session(create_session(jpeg_bytes(demo_photo()), settings), settings)
    assert session.event_directory == root / "photos" / "Mariage"
    assert old_photo.read_bytes() == b"ancien original"
