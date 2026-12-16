import base64
from io import BytesIO
import json
from pathlib import Path
import time
from urllib.error import HTTPError

from PIL import Image
import pytest
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QMessageBox

from myselfieai.ai_test_ui import AITestDialog
from myselfieai.config import Settings
from myselfieai.images import demo_photo
from myselfieai.settings_ui import SettingsDialog


def wait_until(qt_app, condition):
    end = time.monotonic() + 10
    while not condition():
        qt_app.processEvents()
        if time.monotonic() > end:
            raise AssertionError("Délai de test dépassé")
        time.sleep(0.01)
    qt_app.processEvents()


def response():
    output = BytesIO()
    Image.new("RGB", (300, 200), "green").save(output, "PNG")
    return BytesIO(json.dumps({"data": [{"b64_json": base64.b64encode(output.getvalue()).decode()}]}).encode())


@pytest.mark.parametrize(("filename", "exif_orientation", "expected_size"), [
    ("portrait.jpg", 6, (300, 450)),
    ("paysage.png", None, (450, 300)),
])
def test_operator_can_transform_photo_without_capture_or_print(
    qt_app, tmp_path, monkeypatch, filename, exif_orientation, expected_size,
):
    calls = []
    printed = []
    folders = []
    def opener(req, timeout):
        calls.append(req)
        time.sleep(0.15)
        assert req.full_url.endswith("/images/edits")
        assert list((tmp_path / "output").glob("*/Essais IA/*/original.*"))
        assert b"Single operator prompt" in req.data
        return response()
    monkeypatch.setattr("myselfieai.ai.request.urlopen", opener)
    monkeypatch.setattr("myselfieai.printing.print_image", lambda *args: printed.append(True))
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: folders.append(Path(url.toLocalFile())))
    photo = tmp_path / filename
    image = Image.new("RGB", (450, 300), "navy")
    if exif_orientation:
        image.getexif()[274] = exif_orientation
        image.save(photo, exif=image.getexif())
    else:
        image.save(photo)
    template = tmp_path / "cadre.png"
    overlay = Image.new("RGBA", (1500, 1000))
    overlay.paste((255, 0, 0, 255), (0, 0, 750, 1000))
    overlay.save(template)
    settings = Settings(ai_provider="openai", output_dir=str(tmp_path / "output"), auto_print=True,
                        camera="canon", canon_rotation=90, template=str(template), paper_format="strip",
                        prompt="Single operator prompt")
    dialog = AITestDialog(settings, "test-only")
    dialog.show()
    assert not dialog.generate_button.isEnabled()
    dialog.set_photo(photo)
    assert not calls and dialog.before.image.size().toTuple() == expected_size
    dialog.generate_button.click()
    dialog.generate_button.click()
    assert not dialog.choose_button.isEnabled() and not dialog.close_button.isEnabled()
    dialog.reject()
    assert dialog.isVisible()
    wait_until(qt_app, lambda: dialog.job is None)
    assert len(calls) == 1 and not printed
    assert dialog.after.image.size().toTuple() == expected_size
    assert dialog.session.original.read_bytes() == photo.read_bytes()
    assert dialog.session.final is None
    with Image.open(dialog.session.transformed) as result:
        assert result.size == expected_size and result.getpixel((result.width // 3, result.height // 2))[0] < 16
    assert not (settings.output_path() / "Prints").exists()
    assert dialog.files_button.isEnabled()
    dialog.files_button.click()
    assert folders == [dialog.session.directory]
    assert not dialog.settings.auto_print and settings.auto_print
    assert "test-only" not in dialog.status.text()
    dialog.close()


def test_failed_api_keeps_original_and_never_retries_automatically(qt_app, tmp_path, monkeypatch):
    calls = []
    def opener(req, timeout):
        calls.append(req)
        raise HTTPError(req.full_url, 401, "test-only", {}, None)
    monkeypatch.setattr("myselfieai.ai.request.urlopen", opener)
    photo = tmp_path / "photo.jpg"
    demo_photo().save(photo)
    dialog = AITestDialog(Settings(ai_provider="openai", output_dir=str(tmp_path / "output")), "test-only")
    dialog.set_photo(photo)
    dialog.generate_button.click()
    wait_until(qt_app, lambda: dialog.job is None)
    assert len(calls) == 1
    assert dialog.session.original.exists() and dialog.session.final is None
    assert "Clé API OpenAI refusée" in dialog.status.text()
    assert "test-only" not in dialog.status.text()
    assert dialog.generate_button.isEnabled() and dialog.files_button.isEnabled()
    assert dialog.after.image.isNull()
    opened = []
    monkeypatch.setattr("myselfieai.ai_test_ui.show_diagnostic", lambda parent, details: opened.append(details))
    assert not dialog.details_button.isHidden()
    dialog.details_button.click()
    assert len(opened) == 1 and "HTTP : 401" in opened[0]
    assert len(calls) == 1
    dialog.close()


def test_settings_requires_openai_key_in_the_ai_panel(qt_app, monkeypatch):
    messages = []
    monkeypatch.setattr(QMessageBox, "information", lambda *args: messages.append(args[2]))
    monkeypatch.setattr("myselfieai.settings_ui.get_api_key", lambda provider: "")
    dialog = SettingsDialog(Settings())
    dialog.open_ai_test()
    assert "Coller la clé OpenAI" in messages[-1]
    assert not dialog.jobs
    dialog.close()


def test_settings_test_uses_current_field_key_and_prompt(qt_app, monkeypatch):
    opened = []
    class FakeTestDialog:
        def __init__(self, settings, key, parent, *, style_name):
            opened.append((settings, key))
        def exec(self):
            return 0
    monkeypatch.setattr("myselfieai.settings_ui.AITestDialog", FakeTestDialog)
    monkeypatch.setattr("myselfieai.settings_ui.get_api_key", lambda provider: "vault-example")
    dialog = SettingsDialog(Settings(ai_provider="openai"))
    dialog.key.setText("field-example")
    dialog.prompt.setPlainText("My custom manga style")
    dialog.open_ai_test()
    assert opened[0][1] == "field-example"
    assert opened[0][0].prompt == "My custom manga style"
    dialog.close()
