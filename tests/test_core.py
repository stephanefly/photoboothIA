import base64
from io import BytesIO
import json
from urllib import error

from PIL import Image
import pytest

from myselfieai.ai import GeminiProvider
from myselfieai.config import DEFAULT_PROMPT, Settings
from myselfieai.images import compose, demo_photo, jpeg_bytes, validate_template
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


def test_crop_position_changes_visible_area():
    photo = Image.new("RGB", (300, 100), "blue")
    photo.paste("red", (0, 0, 100, 100))
    settings = Settings(orientation="portrait", crop_x=0)
    left = compose(photo, settings)
    settings.crop_x = 100
    right = compose(photo, settings)
    assert left.getpixel((100, 100)) == (255, 0, 0)
    assert right.getpixel((100, 100)) == (0, 0, 255)


def test_simulation_and_classic_sessions(tmp_path):
    settings = Settings(output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    other = create_session(jpeg_bytes(demo_photo()), settings)
    assert session.directory != other.directory
    finish_session(session, settings, manga=True)
    assert session.simulated and not session.ai_error
    assert session.original.exists() and session.transformed.exists() and session.final.exists()
    assert Image.open(session.final).info["dpi"] == (300, 300)
    finish_session(other, settings)
    assert other.final.exists() and other.transformed is None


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
        assert body["contents"][0]["parts"][0]["inlineData"]["mimeType"] == "image/jpeg"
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
    assert "années 1990" in value.prompt and "poses d'origine" in value.prompt
    assert value.countdown == 6 and value.orientation == "portrait" and value.crop_x == 35
    value.prompt = "My single modified prompt"
    value.save(tmp_path)
    assert Settings.load(tmp_path).prompt == "My single modified prompt"
    assert "styles" not in json.loads(path.read_text(encoding="utf-8"))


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

