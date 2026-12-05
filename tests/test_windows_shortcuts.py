import subprocess
from types import SimpleNamespace

from myselfieai.windows_shortcuts import repair_update_shortcut


def prepare(root):
    (root / ".git").mkdir()
    (root / "windows").mkdir()
    (root / "windows" / "Mettre_a_jour.cmd").write_text("@echo off\n")


def test_shortcut_repair_is_skipped_outside_windows(tmp_path, monkeypatch):
    prepare(tmp_path)
    monkeypatch.setattr("myselfieai.windows_shortcuts.sys.platform", "linux")
    monkeypatch.setattr("myselfieai.windows_shortcuts.subprocess.run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("Unexpected process")))
    assert not repair_update_shortcut(tmp_path)


def test_shortcut_migration_uses_project_path_as_data(tmp_path, monkeypatch):
    prepare(tmp_path)
    monkeypatch.setattr("myselfieai.windows_shortcuts.sys.platform", "win32")
    calls = []
    def run(arguments, **kwargs):
        calls.append(True)
        assert arguments[0] == "powershell.exe"
        assert str(tmp_path) not in arguments[-1]
        assert kwargs["env"]["MYSELFIEAI_SHORTCUT_PROJECT"] == str(tmp_path)
        assert "TargetPath -ieq $old" in arguments[-1]
        assert "windows\\Mettre_a_jour.cmd" in arguments[-1]
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr("myselfieai.windows_shortcuts.subprocess.run", run)
    assert repair_update_shortcut(tmp_path) and calls == [True]


def test_shortcut_repair_failure_does_not_prevent_app_start(tmp_path, monkeypatch):
    prepare(tmp_path)
    monkeypatch.setattr("myselfieai.windows_shortcuts.sys.platform", "win32")
    def timeout(*args, **kwargs):
        raise subprocess.TimeoutExpired("powershell.exe", 10)
    monkeypatch.setattr("myselfieai.windows_shortcuts.subprocess.run", timeout)
    assert not repair_update_shortcut(tmp_path)
