from pathlib import Path
import subprocess

import pytest

from myselfieai.config import (Settings, ensure_yaml_config, get_api_key,
                              read_yaml_api_key)


@pytest.fixture
def yaml_file(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    monkeypatch.setattr("myselfieai.config.config_yaml_path", lambda: path)
    monkeypatch.setattr("myselfieai.settings_ui.config_yaml_path", lambda: path)
    for name in ("OPENAI_API_KEY", "MYSELFIEAI_OPENAI_KEY", "MYSELFIEAI_GEMINI_KEY"):
        monkeypatch.delenv(name, raising=False)
    return path


def test_template_creation_does_not_replace_existing_key(yaml_file):
    assert ensure_yaml_config() == yaml_file
    assert read_yaml_api_key("openai") == ""
    yaml_file.write_text('openai:\n  api_key: "local-test"\n', encoding="utf-8")
    before = yaml_file.read_bytes()
    ensure_yaml_config()
    assert yaml_file.read_bytes() == before


def test_yaml_keys_are_separate_and_override_environment(yaml_file, monkeypatch):
    yaml_file.write_text('openai:\n  api_key: "openai-local-test"\ngemini:\n  api_key: "gemini-local-test"\n', encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "environment-test")
    assert get_api_key("openai") == "openai-local-test"
    assert get_api_key("gemini") == "gemini-local-test"
    assert get_api_key("simulation") == ""


def test_empty_yaml_keeps_environment_fallback(yaml_file, monkeypatch):
    ensure_yaml_config()
    monkeypatch.setenv("OPENAI_API_KEY", "environment-test")
    assert get_api_key("openai") == "environment-test"


def test_utf8_bom_from_windows_editor(yaml_file):
    yaml_file.write_text('openai:\n  api_key: "local-test"\n', encoding="utf-8-sig")
    assert read_yaml_api_key("openai") == "local-test"


@pytest.mark.parametrize("content", [
    'openai:\n  api_key: "secret-example\n',
    'openai:\n  api_key: !!python/object/apply:builtins.str [secret-example]\n',
    '[secret-example]',
    'openai: secret-example',
    'openai:\n  api_key: [secret-example]',
])
def test_bad_yaml_disables_key_without_leaking_content(yaml_file, content, caplog):
    yaml_file.write_text(content, encoding="utf-8")
    with pytest.raises(ValueError) as caught:
        read_yaml_api_key("openai")
    assert "secret-example" not in str(caught.value)
    assert get_api_key("openai") == ""
    assert "secret-example" not in caplog.text


def test_git_excludes_real_config_but_allows_example():
    root = Path(__file__).resolve().parents[1]
    for name, ignored in [("config.yaml", True), ("config.yml", True), ("config.yaml.example", False)]:
        result = subprocess.run(["git", "check-ignore", "--no-index", name], cwd=root, capture_output=True)
        assert (result.returncode == 0) == ignored


def test_external_yaml_change_is_detected_before_guest_choice(qt_app, yaml_file):
    from myselfieai.app import BoothWindow
    ensure_yaml_config()
    window = BoothWindow(Settings(ai_provider="openai"))
    assert not window.manga_button.isEnabled()
    yaml_file.write_text('openai:\n  api_key: "local-test"\n', encoding="utf-8")
    window.begin()
    assert window.manga_button.isEnabled()
    assert window.page_name == "choice"
    window.close()


def test_settings_indicates_yaml_without_displaying_the_key(qt_app, yaml_file):
    from myselfieai.settings_ui import SettingsDialog
    yaml_file.write_text('openai:\n  api_key: "private-example"\n', encoding="utf-8")
    dialog = SettingsDialog(Settings(ai_provider="openai"))
    assert "Clé YAML chargée" in dialog.yaml_status.text()
    assert "private-example" not in dialog.yaml_status.text()
    assert dialog.key.text() == ""
    dialog.close()


def test_generated_archive_excludes_secret_yaml(tmp_path, monkeypatch):
    from zipfile import ZipFile
    from tools import package
    root = tmp_path / "project"
    (root / "tools").mkdir(parents=True)
    for name in ("main.py", "README.md", "windows/Installer_et_lancer.cmd", "windows/Installer_IA_locale.cmd", "windows/Preparer_local.cmd", "VERIFICATION.md"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("test\n")
    (root / "config.yaml").write_text('openai:\n  api_key: "private-example"\n')
    (root / "config.yaml.example").write_text('openai:\n  api_key: ""\n')
    (root / "tests_results.xml").write_text('<testsuites><testsuite tests="1" failures="0" errors="0"/></testsuites>')
    monkeypatch.setattr(package, "__file__", str(root / "tools" / "package.py"))
    package.main()
    with ZipFile(tmp_path / "MySelfieAI_prototype_Windows11.zip") as archive:
        assert "MySelfieAI/config.yaml" not in archive.namelist()
        assert "MySelfieAI/config.yaml.example" in archive.namelist()
        scripts = [name for name in archive.namelist() if name.endswith(".cmd")]
        assert scripts and all(name.startswith("MySelfieAI/windows/") for name in scripts)
        assert all(archive.read(name) == b"test\r\n" for name in scripts)
