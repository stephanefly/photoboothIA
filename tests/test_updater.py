from pathlib import Path
import subprocess

import pytest

from myselfieai.instance import acquire_app_lock
from myselfieai.updater import update_checkout


def command(*args):
    result = subprocess.run(["git", *map(str, args)], capture_output=True, text=True, check=True)
    return result.stdout.strip()


@pytest.fixture
def repositories(tmp_path):
    remote = tmp_path / "remote.git"
    author = tmp_path / "author"
    installation = tmp_path / "installation"
    command("init", "--bare", "--initial-branch=main", remote)
    command("clone", remote, author)
    command("-C", author, "config", "user.name", "Test")
    command("-C", author, "config", "user.email", "test@example.invalid")
    (author / "version.txt").write_text("1\n")
    command("-C", author, "add", "version.txt")
    command("-C", author, "commit", "-m", "Initial test")
    command("-C", author, "push", "origin", "main")
    command("clone", remote, installation)
    return remote, author, installation


def publish(author, text):
    (author / "version.txt").write_text(text)
    command("-C", author, "add", "version.txt")
    command("-C", author, "commit", "-m", "New test version")
    command("-C", author, "push", "origin", "main")


def test_update_fast_forward_without_recompilation(repositories):
    remote, author, installation = repositories
    publish(author, "2\n")
    before, after = update_checkout(installation, expected_origin=str(remote))
    assert before != after
    assert (installation / "version.txt").read_text() == "2\n"
    assert update_checkout(installation, str(remote)) == (after, after)


def test_update_preserves_local_changes(repositories):
    remote, author, installation = repositories
    publish(author, "2\n")
    (installation / "version.txt").write_text("local user changes\n")
    with pytest.raises(RuntimeError, match="modifiés localement"):
        update_checkout(installation, str(remote))
    assert (installation / "version.txt").read_text() == "local user changes\n"


def test_divergence_does_not_merge_or_discard(repositories):
    remote, author, installation = repositories
    command("-C", installation, "config", "user.name", "Test")
    command("-C", installation, "config", "user.email", "test@example.invalid")
    (installation / "version.txt").write_text("local committed change\n")
    command("-C", installation, "commit", "-am", "Local branch")
    original_head = command("-C", installation, "rev-parse", "HEAD")
    publish(author, "remote change\n")
    with pytest.raises(RuntimeError):
        update_checkout(installation, str(remote))
    assert command("-C", installation, "rev-parse", "HEAD") == original_head
    assert (installation / "version.txt").read_text() == "local committed change\n"


def test_wrong_origin_rejected_without_fetch(repositories):
    remote, author, installation = repositories
    with pytest.raises(RuntimeError, match="dépôt distant"):
        update_checkout(installation, "https://example.invalid/another.git")


def test_non_main_branch_rejected(repositories):
    remote, author, installation = repositories
    command("-C", installation, "switch", "-c", "work")
    with pytest.raises(RuntimeError, match="branche main"):
        update_checkout(installation, str(remote))


def test_zip_installation_is_not_overwritten(tmp_path):
    marker = tmp_path / "user-file.txt"
    marker.write_text("keep")
    with pytest.raises(RuntimeError, match="ZIP"):
        update_checkout(tmp_path)
    assert marker.read_text() == "keep"


def test_application_and_updater_cannot_run_together(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr("myselfieai.instance.data_dir", lambda: tmp_path)
    first = acquire_app_lock()
    try:
        with pytest.raises(RuntimeError, match="déjà ouvert"):
            acquire_app_lock()
    finally:
        first.unlock()
    second = acquire_app_lock()
    second.unlock()


def test_update_preserves_ignored_yaml_key(repositories):
    remote, author, installation = repositories
    (author / ".gitignore").write_text("config.yaml\n")
    command("-C", author, "add", ".gitignore")
    command("-C", author, "commit", "-m", "Keep API settings local")
    command("-C", author, "push", "origin", "main")
    update_checkout(installation, str(remote))
    secret = installation / "config.yaml"
    secret.write_text('openai:\n  api_key: "private-example"\n')
    before = secret.read_bytes()
    publish(author, "new version\n")
    update_checkout(installation, str(remote))
    assert secret.read_bytes() == before
