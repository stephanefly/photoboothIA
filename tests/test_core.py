import base64
from io import BytesIO
import json
from urllib import error

from PIL import Image
import pytest

from myselfieai.ai import GeminiProvider
from myselfieai.config import DEFAULT_PROMPT, LEGACY_PROMPT, Settings
from myselfieai.images import compose, demo_photo, fit_without_crop, frame_fingerprint, jpeg_bytes, validate_template
from myselfieai.workflow import create_session, finish_session


def test_settings_roundtrip_without_secret(tmp_path):
    settings = Settings(countdown=5, orientation="portrait", photo_zone=[10, 10, 80, 80])
    settings.save(tmp_path)
    loaded = Settings.load(tmp_path)
    assert loaded == settings
    assert "key" not in (tmp_path / "settings.json").read_text()


def test_reject_out_of_page_zone():
    with pytest.raises(ValueError, match="zone photo"):
        Settings(photo_zone=[70, 0, 40, 100]).validate()


def test_template_is_above_photo_and_transparency_preserved(tmp_path):
    frame = Image.new("RGBA", (1500, 1000), (0, 0, 0, 0))
    frame.paste((255, 0, 0, 255), (0, 0, 1500, 60))
    path = tmp_path / "frame.png"
    frame.save(path)
    settings = Settings(template=str(path))
    final = compose(Image.new("RGB", (300, 200), "blue"), settings)
    assert final.size == (1772, 1181)
    assert final.getpixel((800, 20)) == (255, 0, 0)
    assert final.getpixel((800, 400)) == (0, 0, 255)
    settings.orientation = "portrait"
    with pytest.raises(ValueError, match="même format"):
        compose(demo_photo(), settings)


def test_opaque_template_rejected(tmp_path):
    path = tmp_path / "opaque.png"
    Image.new("RGBA", (150, 100), "red").save(path)
    with pytest.raises(ValueError, match="opaque"):
        validate_template(path)


def test_without_frame_keeps_original_size_and_entire_image():
    photo = Image.new("RGB", (300, 100), "blue")
    photo.paste("red", (0, 0, 100, 100))
    settings = Settings(orientation="portrait")
    final = compose(photo, settings)
    assert final.size == photo.size
    assert final.tobytes() == photo.tobytes()


def test_simulation_and_classic_sessions(tmp_path):
    settings = Settings(output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    other = create_session(jpeg_bytes(demo_photo()), settings)
    assert session.directory != other.directory
    finish_session(session, settings, manga=True)
    assert session.simulated and not session.ai_error
    assert session.original.exists() and session.transformed.exists() and session.final.exists()
    assert session.transformed.name == "manga.jpg"
    with Image.open(session.transformed) as artwork, Image.open(session.final) as final:
        assert artwork.format == final.format == "JPEG"
        assert artwork.size == final.size == demo_photo().size
        assert final.info["dpi"] == (300, 300)
    finish_session(other, settings)
    assert other.final.exists() and other.transformed is None


def test_large_jpeg_is_archived_byte_for_byte_and_only_print_is_reduced(tmp_path):
    settings = Settings(output_dir=str(tmp_path))
    source = Image.new("RGB", (3000, 2000), "blue")
    exif = Image.Exif()
    exif[271] = "Canon"
    camera_file = BytesIO()
    source.save(camera_file, "JPEG", exif=exif)
    original = camera_file.getvalue()
    session = finish_session(create_session(original, settings), settings)
    assert session.original.read_bytes() == original
    with Image.open(session.original) as archived, Image.open(session.final) as print_photo:
        assert archived.size == (3000, 2000) and archived.getexif()[271] == "Canon"
        assert print_photo.width <= 1772 and print_photo.height <= 1181
        assert print_photo.width < archived.width
        assert print_photo.width / print_photo.height == pytest.approx(1.5, abs=.002)
        assert print_photo.info["dpi"] == (300, 300)
    assert {path.name for path in session.event_directory.iterdir()} == {"Originals", "Prints"}


def test_original_is_kept_when_print_folder_is_unavailable(tmp_path):
    settings = Settings(output_dir=str(tmp_path))
    blocked = settings.output_path() / "Prints"
    blocked.parent.mkdir()
    blocked.write_text("pas un dossier")
    original = jpeg_bytes(demo_photo())
    session = create_session(original, settings)
    with pytest.raises(OSError):
        finish_session(session, settings)
    assert session.final is None and session.original.read_bytes() == original


def test_missing_key_keeps_original_and_allows_fallback(tmp_path):
    settings = Settings(output_dir=str(tmp_path), ai_provider="gemini")
    session = create_session(jpeg_bytes(demo_photo()), settings)
    before = session.original.read_bytes()
    finish_session(session, settings, manga=True, key="")
    assert "clé" in session.ai_error
    assert session.final is None and session.original.read_bytes() == before
    finish_session(session, settings, manga=True, keep_original=True)
    assert not session.ai_error and session.final.exists()


def test_gemini_request_and_response_contract():
    image = BytesIO()
    Image.new("RGB", (24, 36), "green").save(image, "PNG")
    encoded = base64.b64encode(image.getvalue()).decode()
    def opener(req, timeout):
        assert req.full_url.endswith("/gemini-2.5-flash-image:generateContent")
        assert timeout == 100
        assert req.get_header("X-goog-api-key") == "test-only"
        assert "test-only" not in req.full_url
        body = json.loads(req.data)
        assert body["generationConfig"]["responseModalities"] == ["TEXT", "IMAGE"]
        source = body["contents"][0]["parts"][0]["inlineData"]
        assert source["mimeType"] == "image/jpeg"
        with Image.open(BytesIO(base64.b64decode(source["data"]))) as upload:
            assert upload.format == "JPEG" and upload.size == (1280, 853)
        assert body["contents"][0]["parts"][1]["text"] == "Manga."
        return BytesIO(json.dumps({"candidates": [{"content": {"parts": [{"inlineData": {"mimeType": "image/png", "data": encoded}}]}}]}).encode())
    result = GeminiProvider("test-only", "gemini-2.5-flash-image", opener).transform(demo_photo(), "Manga.")
    assert result.size == (24, 36)


def test_old_style_presets_become_one_animation_prompt(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"styles": {"Manga couleur": "old", "Anime doux": "other"},
                                "countdown": 6, "orientation": "portrait", "crop_x": 35}), encoding="utf-8")
    value = Settings.load(tmp_path)
    assert value.prompt == DEFAULT_PROMPT
    assert "années 1990" in value.prompt and "composition et les poses d'origine" in value.prompt
    assert value.countdown == 6 and value.orientation == "portrait"
    value.prompt = "My single modified prompt"
    value.save(tmp_path)
    assert Settings.load(tmp_path).prompt == "My single modified prompt"
    assert "styles" not in json.loads(path.read_text(encoding="utf-8"))
    assert "crop_x" not in json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("prompt,expected", [
    (LEGACY_PROMPT, DEFAULT_PROMPT),
    (DEFAULT_PROMPT, DEFAULT_PROMPT),
    ("A custom operator prompt", "A custom operator prompt"),
])
def test_prompt_update_preserves_custom_text(tmp_path, prompt, expected):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"prompt": prompt, "crop_x": 0, "crop_y": 100, "copies": 2}), encoding="utf-8")
    loaded = Settings.load(tmp_path)
    assert loaded.prompt == expected and loaded.copies == 2
    loaded.save(tmp_path)
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["prompt"] == expected and "crop_y" not in raw


def test_frame_fits_whole_photo_without_cropping_edges(tmp_path):
    photo = Image.new("RGB", (300, 100), "blue")
    photo.paste("red", (0, 0, 50, 100))
    photo.paste("green", (250, 0, 300, 100))
    frame = tmp_path / "transparent.png"
    Image.new("RGBA", (1200, 1800), (0, 0, 0, 0)).save(frame)
    placement = {"zone": None, "fill": False}
    result = compose(photo, Settings(template=str(frame), orientation="portrait",
                                     frame_layouts={frame_fingerprint(frame): placement}))
    assert result.getpixel((10, result.height // 2)) == (255, 0, 0)
    assert result.getpixel((result.width - 10, result.height // 2)) == (0, 128, 0)
    assert result.getpixel((result.width // 2, 10)) == (255, 255, 255)


@pytest.mark.parametrize("preview", [False, True])
def test_new_frame_fills_opening_even_when_source_is_portrait(tmp_path, preview):
    frame = tmp_path / "paysage.png"
    overlay = Image.new("RGBA", (450, 300), "gold")
    overlay.paste((0, 0, 0, 0), (25, 30, 425, 230))
    overlay.save(frame)
    photo = Image.new("RGB", (90, 160), "blue")
    photo.paste("red", (0, 0, 90, 30))
    photo.paste("red", (0, 130, 90, 160))
    result = compose(photo, Settings(template=str(frame)), preview=preview)
    middle = round(result.height * 130 / 300)
    assert result.getpixel((round(result.width * 35 / 450), middle)) == (0, 0, 255)
    assert result.getpixel((round(result.width * 415 / 450), middle)) == (0, 0, 255)
    assert result.getpixel((result.width // 2, round(result.height * 40 / 300))) == (0, 0, 255)
    assert result.getpixel((result.width // 2, round(result.height * 245 / 300))) == (255, 215, 0)


def test_legacy_automatic_frame_defaults_fill_and_new_photo_entire_choice_sticks(tmp_path):
    automatic, manual = "a" * 64, "b" * 64
    layouts = {
        automatic: {"zone": None, "fill": False},
        manual: {"zone": [10, 10, 70, 60], "fill": False},
    }
    (tmp_path / "settings.json").write_text(json.dumps({"frame_layouts": layouts}), encoding="utf-8")
    loaded = Settings.load(tmp_path)
    assert loaded.frame_layouts[automatic]["fill"] is True
    assert loaded.frame_layouts[manual] == layouts[manual]
    loaded.frame_layouts[automatic]["fill"] = False
    loaded.save(tmp_path)
    assert Settings.load(tmp_path).frame_layouts == layouts


def test_portrait_photo_centers_in_transparent_opening(tmp_path):
    frame = tmp_path / "portrait.png"
    overlay = Image.new("RGBA", (300, 450), "gold")
    overlay.paste((0, 0, 0, 0), (60, 15, 240, 285))
    overlay.save(frame)
    photo = Image.new("RGB", (200, 300), "blue")
    photo.paste("red", (0, 0, 200, 20))
    photo.paste("green", (0, 280, 200, 300))
    settings = Settings(template=str(frame), orientation="portrait")

    for preview in (False, True):
        rendered = compose(photo, settings, preview=preview)
        center = rendered.width // 2
        assert rendered.getpixel((center, round(rendered.height * 25 / 450))) == (255, 0, 0)
        assert rendered.getpixel((center, round(rendered.height * 275 / 450))) == (0, 128, 0)
        assert rendered.getpixel((center, round(rendered.height * 300 / 450))) == (255, 215, 0)
    settings.photo_zone = [20, 20, 60, 60]
    rendered = compose(photo, settings)
    assert rendered.getpixel((rendered.width // 2, 100)) == (255, 255, 255)


def test_restore_size_uses_margins_without_stretching_or_cutting():
    photo = Image.new("RGB", (200, 100), "red")
    restored = fit_without_crop(photo, (120, 180))
    assert restored.size == (120, 180)
    assert restored.getpixel((60, 10)) == (255, 255, 255)
    assert restored.getpixel((0, 90)) == (255, 0, 0)
    assert restored.getpixel((119, 90)) == (255, 0, 0)


def test_empty_ai_prompt_rejected():
    with pytest.raises(ValueError, match="prompt IA"):
        Settings(prompt="  ").validate()


@pytest.mark.parametrize("code", [400, 403, 404, 429, 503])
def test_gemini_errors_do_not_expose_key(code):
    def opener(req, timeout):
        raise error.HTTPError(req.full_url, code, "private secret-test", {}, None)
    with pytest.raises(RuntimeError) as caught:
        GeminiProvider("secret-test", "gemini-2.5-flash-image", opener).transform(demo_photo(), "Manga")
    assert "secret-test" not in str(caught.value)


def test_gemini_text_response_is_not_fake_success():
    def opener(req, timeout):
        return BytesIO(b'{"candidates":[{"content":{"parts":[{"text":"No image"}]}}]}')
    with pytest.raises(RuntimeError, match="Aucune image"):
        GeminiProvider("test", "gemini-2.5-flash-image", opener).transform(demo_photo(), "Manga")
