from pathlib import Path
import subprocess

import pytest

from myselfieai.config import (Settings, ensure_yaml_config, get_api_key,
                              read_yaml_api_key)


@pytest.fixture(autouse=True)
def windows_adapter(monkeypatch):
    monkeypatch.setattr("myselfieai.platforms.is_linux", lambda: False)


@pytest.fixture
def yaml_file(tmp_path, monkeypatch):
    path = tmp_path / "config.yaml"
    monkeypatch.setattr("myselfieai.config.config_yaml_path", lambda: path)
    monkeypatch.setattr("keyring.get_password", lambda *args: None)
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


def test_legacy_yaml_keys_are_separate_and_only_used_as_fallback(yaml_file, monkeypatch):
    yaml_file.write_text('openai:\n  api_key: "openai-local-test"\ngemini:\n  api_key: "gemini-local-test"\n', encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "environment-test")
    assert get_api_key("openai") == "environment-test"
    monkeypatch.delenv("OPENAI_API_KEY")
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


def test_settings_has_no_yaml_controls_and_does_not_display_secret(qt_app, yaml_file):
    from myselfieai.settings_ui import SettingsDialog
    yaml_file.write_text('openai:\n  api_key: "private-example"\n', encoding="utf-8")
    dialog = SettingsDialog(Settings(ai_provider="openai"))
    assert "Clé disponible" in dialog.key_status.text()
    assert "private-example" not in dialog.key_status.text()
    assert not hasattr(dialog, "yaml_status") and not hasattr(dialog, "yaml_button")
    assert dialog.key.text() == ""
    dialog.close()


def test_ui_key_in_vault_overrides_environment_and_invalid_legacy_yaml(yaml_file, monkeypatch):
    yaml_file.write_text('openai: [broken-legacy-value]', encoding="utf-8")
    monkeypatch.setenv("OPENAI_API_KEY", "environment-test")
    monkeypatch.setattr("keyring.get_password", lambda service, provider: "ui-key" if provider == "openai" else None)
    assert get_api_key("openai") == "ui-key"


def test_saving_ui_key_needs_no_yaml_and_empty_field_keeps_it(qt_app, yaml_file, monkeypatch):
    from myselfieai.settings_ui import SettingsDialog
    stored = {}
    monkeypatch.setattr("keyring.set_password", lambda service, provider, key: stored.update({provider: key}))
    monkeypatch.setattr("keyring.get_password", lambda service, provider: stored.get(provider))
    monkeypatch.setattr("myselfieai.config.data_dir", lambda: yaml_file.parent)
    monkeypatch.setattr("myselfieai.settings_ui.data_dir", lambda: yaml_file.parent)
    dialog = SettingsDialog(Settings())
    dialog.key.setText("fake-ui-secret")
    dialog.save()
    assert dialog.result() == dialog.DialogCode.Accepted
    assert get_api_key("openai") == "fake-ui-secret"
    assert not yaml_file.exists()
    assert "fake-ui-secret" not in (yaml_file.parent / "settings.json").read_text()
    reopened = SettingsDialog(Settings.load(yaml_file.parent))
    assert reopened.key.text() == "" and "Clé disponible" in reopened.key_status.text()
    reopened.save()
    assert reopened.result() == reopened.DialogCode.Accepted
    assert get_api_key("openai") == "fake-ui-secret" and not yaml_file.exists()


def test_generated_archive_excludes_secret_yaml(tmp_path, monkeypatch):
    from zipfile import ZipFile
    from tools import package
    root = tmp_path / "project"
    (root / "tools").mkdir(parents=True)
    for name in ("main.py", "README.md", "MATERIEL.md", "windows/Aide_materiel.cmd", "windows/Configurer.cmd", "windows/Demarrer.ps1", "windows/Preparer_Python.cmd", "windows/Installer_et_lancer.cmd", "windows/Installer_IA_locale.cmd", "windows/Preparer_local.cmd", "VERIFICATION.md"):
        target = root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("test\n")
    (root / "config.yaml").write_text('openai:\n  api_key: "private-example"\n')
    (root / "config.yaml.example").write_text('openai:\n  api_key: ""\n')
    for name in ('canon_sdk/EDSDK.dll', 'drivers/DS620/setup.exe', 'unrelated/EDSDK.DLL', 'artifacts/private.png'):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'not for source archive')
    (root / "tests_results.xml").write_text('<testsuites><testsuite tests="1" failures="0" errors="0"/></testsuites>')
    monkeypatch.setattr(package, "__file__", str(root / "tools" / "package.py"))
    package.main()
    with ZipFile(tmp_path / "MySelfieAI_prototype_Windows11.zip") as archive:
        assert "MySelfieAI/config.yaml" not in archive.namelist()
        assert "MySelfieAI/config.yaml.example" in archive.namelist()
        assert not any(name.lower().endswith(('.dll', '.exe')) or '/artifacts/' in name for name in archive.namelist())
        scripts = [name for name in archive.namelist() if name.endswith(".cmd")]
        assert scripts and all(name.startswith("MySelfieAI/windows/") for name in scripts)
        assert all(archive.read(name) == b"test\r\n" for name in scripts)
