import base64
from email import policy
from email.parser import BytesParser
from io import BytesIO
import json
from urllib import error

from PIL import Image
import pytest

from myselfieai.ai import OpenAIProvider, openai_output_size
from myselfieai.config import Settings, get_api_key, save_api_key
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.workflow import create_session, finish_session


def image_response():
    image = BytesIO()
    Image.new("RGB", (40, 60), "green").save(image, "JPEG")
    return BytesIO(json.dumps({"data": [{"b64_json": base64.b64encode(image.getvalue()).decode()}]}).encode())


@pytest.mark.parametrize("model,expected", [
    ("gpt-image-2.6-sunburst", "gpt-image-2.6-sunburst"),
    ("gpt-image-2", "gpt-image-2"),
    ("gpt-image-1.5", "gpt-image-2.6-sunburst"),
])
@pytest.mark.parametrize("size,expected_size,expected_quality", [
    ("auto", "1024x1536", "medium"),
    ("fast", "720x1088", "low"),
    ("1024x1024", "1024x1024", "medium"),
])
def test_openai_edit_multipart_contract(model, expected, size, expected_size, expected_quality):
    def opener(req, timeout):
        assert req.full_url == "https://api.openai.com/v1/images/edits"
        assert req.get_header("Authorization") == "Bearer test-only"
        assert timeout == 180
        content = b"Content-Type: " + req.get_header("Content-type").encode() + b"\r\n\r\n" + req.data
        message = BytesParser(policy=policy.default).parsebytes(content)
        parts = {p.get_param("name", header="content-disposition"): p for p in message.iter_parts()}
        fields = {k: v.get_payload(decode=True).decode() for k, v in parts.items() if k != "image[]"}
        assert fields["model"] == expected
        assert fields["n"] == "1" and fields["quality"] == expected_quality
        assert fields["size"] == expected_size
        assert fields["output_format"] == "jpeg" and fields["output_compression"] == "95"
        assert "response_format" not in fields
        assert "input_fidelity" not in fields
        assert fields["prompt"] == "Manga français"
        source = parts["image[]"]
        assert source.get_content_type() == "image/jpeg"
        with Image.open(BytesIO(source.get_payload(decode=True))) as image:
            assert image.format == "JPEG" and image.size == (853, 1280)
        return image_response()
    photo = Image.new("RGB", (1800, 2700), "blue")
    result = OpenAIProvider("test-only", model, opener=opener, size=size).transform(photo, "Manga français")
    assert result.size == (40, 60)
    assert photo.size == (1800, 2700)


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
        assert session.original.exists()
        return image_response()
    monkeypatch.setattr("myselfieai.ai.request.urlopen", opener)
    settings = Settings(ai_provider="openai", output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    finish_session(session, settings, manga=True, key="test")
    assert len(calls) == 1
    assert session.original.exists() and session.transformed.exists() and session.final.exists()
    assert not session.simulated and not session.ai_error
    assert Image.open(session.transformed).size == Image.open(session.original).size
    assert Image.open(session.final).size == Image.open(session.original).size


@pytest.mark.parametrize("size", [(800, 600), (600, 800), (1000, 1000), (12000, 100), (100, 12000)])
@pytest.mark.parametrize("fast", [False, True])
def test_output_dimensions_follow_input_ratio_within_api_limits(size, fast):
    photo = Image.new("RGB", size)
    width, height = map(int, openai_output_size(photo, "gpt-image-2.6-sunburst", fast=fast).split("x"))
    assert width % 16 == 0 and height % 16 == 0
    assert 655360 <= width * height <= 8294400
    assert 1 / 3 <= width / height <= 3
    expected_ratio = min(3, max(1 / 3, size[0] / size[1]))
    assert abs(width / height - expected_ratio) < 0.03
    if fast:
        assert width * height < 850000


@pytest.mark.parametrize("stage", ["input", "output", "unknown"])
def test_moderation_metadata_is_optional_filtered_and_does_not_retry(stage):
    calls = []
    def opener(req, timeout):
        calls.append(True)
        body = {"error": {"code": "moderation_blocked", "moderation_details": {
            "moderation_stage": stage, "categories": ["violence", "private-prompt", "secret-test"]}}}
        raise error.HTTPError(req.full_url, 400, "secret-test", None, BytesIO(json.dumps(body).encode()))
    with pytest.raises(RuntimeError) as caught:
        OpenAIProvider("secret-test", opener=opener).transform(demo_photo(), "private-prompt")
    assert "Catégories publiques : violence" in caught.value.details
    assert "private-prompt" not in caught.value.details and "secret-test" not in caught.value.details
    assert len(calls) == 1


def test_openai_missing_key_fallback(tmp_path):
    settings = Settings(ai_provider="openai", output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    finish_session(session, settings, manga=True)
    assert "clé API OpenAI" in session.ai_error and session.original.exists()
    assert session.final is None
    finish_session(session, settings, manga=True, keep_original=True)
    assert session.final.exists() and not session.ai_error


def test_secrets_are_isolated_by_provider(monkeypatch):
    from myselfieai import platforms
    if platforms.is_linux():
        from myselfieai.platforms.linux import secrets as keyring
    else:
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
    assert get_api_key("openai") == "openai-test"
    saved.pop(("MySelfieAI", "openai"))
    assert get_api_key("openai") == "env-test"
    assert get_api_key("gemini") == "gemini-test"


def test_old_settings_load_without_mixing_models(tmp_path):
    (tmp_path / "settings.json").write_text(json.dumps({"ai_provider": "gemini", "ai_model": "gemini-2.5-flash-image"}))
    value = Settings.load(tmp_path)
    assert value.ai_provider == "gemini"
    assert value.ai_model == "gemini-2.5-flash-image"
    assert value.openai_model == "gpt-image-2.6-sunburst"


@pytest.mark.parametrize("model,expected", [
    ("gpt-image-1.5", "gpt-image-2.6-sunburst"),
    ("gpt-image-1.5-2025-12-16", "gpt-image-2.6-sunburst"),
    ("my-custom-model", "my-custom-model"),
])
def test_saved_model_migration_preserves_operator_choices(tmp_path, model, expected):
    path = tmp_path / "settings.json"
    previous = {"ai_provider": "openai", "openai_model": model, "countdown": 6,
                "openai_quality": "low", "printer": "DNP test", "copies": 2}
    path.write_text(json.dumps(previous), encoding="utf-8")
    value = Settings.load(tmp_path)
    assert value.openai_model == expected
    assert value.countdown == 6 and value.copies == 2 and value.printer == "DNP test"
    assert value.openai_quality == "low"
    assert json.loads(path.read_text(encoding="utf-8")) == previous
    value.save(tmp_path)
    assert json.loads(path.read_text(encoding="utf-8"))["openai_model"] == expected


@pytest.mark.parametrize("status,body,expected", [
    (400, {"code": "billing_hard_limit_reached"}, "Crédit ou plafond"),
    (429, {"code": "credit_balance_exhausted"}, "Crédit ou plafond"),
    (400, {"message": "Your organization must be verified to use this model"}, "Vérification"),
    (400, {"code": "content_policy_violation"}, "Transformation refusée"),
    (400, {"code": "invalid_image"}, "Photo refusée"),
    (400, {"code": "unsupported_parameter", "param": "input_fidelity"}, "input_fidelity"),
])
def test_openai_explains_http_cause_without_automatic_retry(status, body, expected):
    calls = []
    def opener(req, timeout):
        calls.append(True)
        raise error.HTTPError(req.full_url, status, "private", {"x-request-id": "req_example123"},
                              BytesIO(json.dumps({"error": body}).encode()))
    with pytest.raises(RuntimeError) as caught:
        OpenAIProvider("secret-test", opener=opener).transform(demo_photo(), "Manga")
    assert expected in str(caught.value)
    assert f"HTTP : {status}" in caught.value.details
    assert "req_example123" in caught.value.details
    assert len(calls) == 1


@pytest.mark.parametrize("raw", [b'not-json', b'{"error":null}', b'x' * (16 * 1024 + 1)])
def test_openai_diagnostic_survives_invalid_or_oversized_error_body(raw):
    def opener(req, timeout):
        raise error.HTTPError(req.full_url, 400, "private secret-test", None, BytesIO(raw))
    with pytest.raises(RuntimeError) as caught:
        OpenAIProvider("secret-test", opener=opener).transform(demo_photo(), "Manga")
    assert "HTTP 400" in str(caught.value)
    assert "non communiqué" in caught.value.details
    assert "secret-test" not in caught.value.details


def test_openai_never_displays_raw_response_prompt_photo_or_secret():
    body = {"error": {"message": "secret-test Bearer sk-proj-hidden private-prompt data:image/jpeg;base64,private-photo",
                      "code": "secret-test", "param": "private-prompt", "type": "invalid_request_error"}}
    def opener(req, timeout):
        raise error.HTTPError(req.full_url, 400, "secret-test", {"x-request-id": "secret-test"},
                              BytesIO(json.dumps(body).encode()))
    with pytest.raises(RuntimeError) as caught:
        OpenAIProvider("secret-test", opener=opener).transform(demo_photo(), "private-prompt")
    output = str(caught.value) + caught.value.details
    for private in ("secret-test", "sk-proj-hidden", "private-prompt", "private-photo", "data:image"):
        assert private not in output
    assert "invalid_request_error" in caught.value.details
