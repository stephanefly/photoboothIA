import base64
from email import policy
from email.parser import BytesParser
from io import BytesIO
import json
from urllib import error

from PIL import Image
import pytest

from myselfieai.ai import OpenAIProvider
from myselfieai.config import Settings, get_api_key, save_api_key
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.workflow import create_session, finish_session


def image_response():
    image = BytesIO()
    Image.new("RGB", (40, 60), "green").save(image, "PNG")
    return BytesIO(json.dumps({"data": [{"b64_json": base64.b64encode(image.getvalue()).decode()}]}).encode())


@pytest.mark.parametrize("model,fidelity", [("gpt-image-1.5", "high"), ("gpt-image-2", None)])
def test_openai_edit_multipart_contract(model, fidelity):
    def opener(req, timeout):
        assert req.full_url == "https://api.openai.com/v1/images/edits"
        assert req.get_header("Authorization") == "Bearer test-only"
        assert timeout == 180
        content = b"Content-Type: " + req.get_header("Content-type").encode() + b"\r\n\r\n" + req.data
        message = BytesParser(policy=policy.default).parsebytes(content)
        parts = {p.get_param("name", header="content-disposition"): p for p in message.iter_parts()}
        fields = {k: v.get_payload(decode=True).decode() for k, v in parts.items() if k != "image[]"}
        assert fields["model"] == model
        assert fields["n"] == "1" and fields["quality"] == "medium"
        assert fields["size"] == "1024x1536"
        assert fields["output_format"] == "png"
        assert "response_format" not in fields
        assert fields.get("input_fidelity") == fidelity
        assert "identity" in fields["prompt"] and "Manga français" in fields["prompt"]
        source = parts["image[]"]
        assert source.get_content_type() == "image/jpeg"
        image = Image.open(BytesIO(source.get_payload(decode=True)))
        assert image.size == (600, 900)
        return image_response()
    photo = Image.new("RGB", (600, 900), "blue")
    result = OpenAIProvider("test-only", model, opener=opener).transform(photo, "Manga français")
    assert result.size == (40, 60)


@pytest.mark.parametrize("code", [400, 401, 403, 404, 429, 503])
def test_openai_http_failures_keep_secret_private(code):
    calls = []
    def opener(req, timeout):
        calls.append(req)
        raise error.HTTPError(req.full_url, code, "private secret-test", {}, None)
    with pytest.raises(RuntimeError) as caught:
        OpenAIProvider("secret-test", opener=opener).transform(demo_photo(), "Manga")
    assert "secret-test" not in str(caught.value)
    assert len(calls) == 1


@pytest.mark.parametrize("body", [b'{}', b'{"data":[]}', b'{"data":[{"b64_json":"bad!"}]}', b'not-json'])
def test_invalid_openai_response_is_not_success(body):
    def opener(req, timeout):
        return BytesIO(body)
    with pytest.raises(RuntimeError):
        OpenAIProvider("test", opener=opener).transform(demo_photo(), "Manga")


def test_timeout_has_no_automatic_paid_retry():
    calls = []
    def opener(req, timeout):
        calls.append(1)
        raise TimeoutError()
    with pytest.raises(RuntimeError, match="aucun réessai"):
        OpenAIProvider("test", opener=opener).transform(demo_photo(), "Manga")
    assert calls == [1]


def test_openai_workflow_from_original_to_template(tmp_path, monkeypatch):
    calls = []
    def opener(req, timeout):
        calls.append(1)
        assert (session.directory / "original.jpg").exists()
        return image_response()
    monkeypatch.setattr("myselfieai.ai.request.urlopen", opener)
    settings = Settings(ai_provider="openai", output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    finish_session(session, settings, True, "Manga couleur", key="test")
    assert len(calls) == 1
    assert session.original.exists() and session.transformed.exists() and session.final.exists()
    assert not session.simulated and not session.ai_error


def test_openai_missing_key_fallback(tmp_path):
    settings = Settings(ai_provider="openai", output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    finish_session(session, settings, True, "Manga couleur")
    assert "clé API OpenAI" in session.ai_error and session.original.exists()
    assert session.final is None
    finish_session(session, settings, True, "Manga couleur", keep_original=True)
    assert session.final.exists() and not session.ai_error


def test_secrets_are_isolated_by_provider(monkeypatch):
    import keyring
    for name in ("OPENAI_API_KEY", "MYSELFIEAI_OPENAI_KEY", "MYSELFIEAI_GEMINI_KEY"):
        monkeypatch.delenv(name, raising=False)
    saved = {}
    monkeypatch.setattr(keyring, "get_password", lambda service, provider: saved.get((service, provider)))
    monkeypatch.setattr(keyring, "set_password", lambda service, provider, key: saved.update({(service, provider): key}))
    save_api_key("openai-test", "openai")
    save_api_key("gemini-test", "gemini")
    assert get_api_key("openai") == "openai-test"
    assert get_api_key("gemini") == "gemini-test"
    assert get_api_key("simulation") == ""
    monkeypatch.setenv("OPENAI_API_KEY", "env-test")
    assert get_api_key("openai") == "env-test"
    assert get_api_key("gemini") == "gemini-test"


def test_old_settings_load_without_mixing_models(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"ai_provider": "gemini", "ai_model": "gemini-2.5-flash-image"}))
    value = Settings.load(tmp_path)
    assert value.ai_provider == "gemini"
    assert value.ai_model == "gemini-2.5-flash-image"
    assert value.openai_model == "gpt-image-1.5"
