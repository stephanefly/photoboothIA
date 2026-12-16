"""Contrats du raccordement local, sans poids IA ni accès réseau."""
import json
from pathlib import Path
import subprocess
import sys
import time

from PIL import Image
import pytest
from PySide6.QtWidgets import QMessageBox

from myselfieai.ai import make_provider
from myselfieai.ai_test_ui import AITestDialog
from myselfieai.app import BoothWindow
from myselfieai.config import DEFAULT_PROMPT, LEGACY_PROMPT, Settings, get_api_key, read_yaml_api_key
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.local_ai import LocalMangaError, LocalMangaProvider
from myselfieai.settings_ui import SettingsDialog
from myselfieai.workflow import create_session, finish_session


@pytest.fixture(autouse=True)
def windows_adapter(monkeypatch):
    monkeypatch.setattr("myselfieai.platforms.is_linux", lambda: False)


def wait_until(qt_app, condition):
    deadline = time.monotonic() + 10
    while not condition():
        qt_app.processEvents()
        if time.monotonic() > deadline:
            raise AssertionError('Délai dépassé')
        time.sleep(0.01)
    qt_app.processEvents()


@pytest.fixture
def fake_worker(tmp_path, monkeypatch):
    # Vrai sous-processus de test, indépendant de torch et du GPU.
    root = tmp_path / 'dossier avec espaces'
    root.mkdir()
    worker = root / 'worker.py'
    worker.write_text('''import json, os, sys
from pathlib import Path
from PIL import Image
assert os.environ['HF_HUB_OFFLINE'] == '1'
assert os.environ['TRANSFORMERS_OFFLINE'] == '1'
payload = json.loads(Path(sys.argv[2]).read_text(encoding='utf-8'))
assert payload['prompt'] == "Portrait aquarelle, même pose."
with Image.open(payload['source']) as image:
    assert max(image.size) <= payload['resolution']
    Image.new('RGB', image.size, 'green').save(payload['output'])
Path(payload['response']).write_text(json.dumps({'ok': True}), encoding='utf-8')
''', encoding='utf-8')
    monkeypatch.setattr('myselfieai.local_ai.local_paths', lambda: (root, Path(sys.executable), worker))
    monkeypatch.setattr('myselfieai.local_ai.local_ready', lambda: True)
    def no_network(*args, **kwargs):
        raise AssertionError('Un mode local ne doit jamais appeler une API')
    monkeypatch.setattr('myselfieai.ai.request.urlopen', no_network)
    return root


def test_local_session_uses_real_subprocess_and_keeps_source_size(fake_worker, tmp_path):
    settings = Settings(ai_provider='local', output_dir=str(tmp_path / 'photos'),
                        prompt='Portrait aquarelle, même pose.')
    settings.validate()
    assert isinstance(make_provider(settings), LocalMangaProvider)
    session = create_session(jpeg_bytes(demo_photo()), settings)
    original = session.original.read_bytes()
    finish_session(session, settings, manga=True)
    assert not session.ai_error and not session.simulated
    assert session.final.exists() and session.transformed.exists()
    assert session.original.read_bytes() == original
    with Image.open(session.original) as source, Image.open(session.transformed) as result:
        assert source.size == result.size
        assert result.getpixel((0, 0)) == pytest.approx((0, 128, 0), abs=2)


def test_local_needs_no_secret_even_with_broken_yaml(tmp_path, monkeypatch):
    path = tmp_path / 'config.yaml'
    path.write_text('[:invalid yaml')
    monkeypatch.setattr('myselfieai.config.config_yaml_path', lambda: path)
    assert read_yaml_api_key('local') == '' and get_api_key('local') == ''
    settings = Settings(ai_provider='local')
    settings.save(tmp_path)
    assert Settings.load(tmp_path).ai_provider == 'local'


def test_missing_local_install_preserves_original(tmp_path, monkeypatch):
    monkeypatch.setattr('myselfieai.local_ai.local_ready', lambda: False)
    settings = Settings(ai_provider='local', output_dir=str(tmp_path))
    session = create_session(jpeg_bytes(demo_photo()), settings)
    original = session.original.read_bytes()
    finish_session(session, settings, manga=True)
    assert 'Installer_IA_locale.cmd' in session.ai_error
    assert session.final is None and session.transformed is None
    assert session.original.read_bytes() == original
    finish_session(session, settings, manga=True, keep_original=True)
    assert session.final.exists() and not session.ai_error


@pytest.mark.parametrize('failure', ['timeout', 'worker_error', 'crash', 'bad_size', 'bad_json', 'bad_structure'])
def test_local_errors_never_retry_and_clean_temporary_files(fake_worker, monkeypatch, failure):
    calls = []
    def run(command, **kwargs):
        payload_path = Path(command[-1])
        calls.append(payload_path)
        payload = json.loads(payload_path.read_text(encoding='utf-8'))
        if failure == 'timeout':
            raise subprocess.TimeoutExpired(command, kwargs['timeout'])
        if failure == 'worker_error':
            Path(payload['response']).write_text(json.dumps({'ok': False, 'error': 'GPU indisponible'}))
            return subprocess.CompletedProcess(command, 1)
        if failure in {'bad_json', 'bad_structure'}:
            Path(payload['response']).write_text('{' if failure == 'bad_json' else '[]')
            return subprocess.CompletedProcess(command, 1, stderr='RuntimeError: exemple technique')
        if failure == 'bad_size':
            Image.new('RGB', (32, 32)).save(payload['output'])
            Path(payload['response']).write_text(json.dumps({'ok': True}))
            return subprocess.CompletedProcess(command, 0)
        return subprocess.CompletedProcess(command, 1)
    monkeypatch.setattr('myselfieai.local_ai.subprocess.run', run)
    with pytest.raises(LocalMangaError) as caught:
        LocalMangaProvider().transform(demo_photo(), 'test')
    assert len(calls) == 1 and not calls[0].parent.exists()
    assert 'Fournisseur : Local' in caught.value.details
    assert 'Original conservé' in caught.value.details


def test_local_operator_backend_works_without_key(qt_app, fake_worker, tmp_path):
    # Le moteur choisi dans les réglages non enregistrés est utilisé.
    photo = tmp_path / 'portrait.jpg'
    demo_photo().save(photo)
    operator = SettingsDialog(Settings(ai_provider='openai', output_dir=str(tmp_path / 'output')))
    operator.provider.setCurrentIndex(operator.provider.findData('local'))
    operator.prompt.setPlainText('Portrait aquarelle, même pose.')
    dialog = AITestDialog(operator.collect(test_prompt=operator.prompt.toPlainText()), '')
    try:
        dialog.set_photo(photo)
        dialog.generate_button.click()
        wait_until(qt_app, lambda: dialog.job is None)
        assert not dialog.session.ai_error
        assert dialog.session.original.exists() and dialog.session.transformed.exists()
        assert dialog.session.final is None and not dialog.after.image.isNull()
        assert not dialog.session.transformed.with_suffix('.pdf').exists()
    finally:
        dialog.close()
        operator.close()


@pytest.mark.parametrize('installed', [False, True])
def test_local_style_test_checks_installation_without_reading_any_key(qt_app, monkeypatch, installed):
    opened, messages = [], []

    class FakeTest:
        def __init__(self, settings, key, parent, *, style_name):
            assert style_name == 'Manga'
            opened.append((settings, key))

        def exec(self):
            pass

    def forbidden(*args):
        raise AssertionError('Le mode local ne doit pas lire de clé API')

    monkeypatch.setattr('myselfieai.settings_ui.get_api_key', forbidden)
    monkeypatch.setattr('myselfieai.settings_ui.local_ready', lambda: installed)
    monkeypatch.setattr('myselfieai.settings_ui.AITestDialog', FakeTest)
    monkeypatch.setattr(QMessageBox, 'information', lambda *args: messages.append(args[2]))
    operator = SettingsDialog(Settings(ai_provider='local'))
    try:
        operator.show()
        operator.tabs.setCurrentIndex(4)
        qt_app.processEvents()
        assert operator.provider.currentData() == 'local'
        assert not operator.key.isVisible() and not operator.key.isEnabled()
        assert not operator.openai_model.isVisible() and not operator.openai_quality.isVisible()
        assert operator.local_status.isVisible()
        operator.prompt.setPlainText('Mon prompt local non enregistré')
        operator.open_ai_test()
        if installed:
            tested, key = opened[0]
            assert tested.ai_provider == 'local' and key == ''
            assert tested.prompt == 'Mon prompt local non enregistré' and not messages
        else:
            assert not opened and 'Installer_IA_locale.cmd' in messages[0]
    finally:
        operator.close()


def test_local_touch_flow_and_pdf_without_api_key(qt_app, fake_worker, tmp_path, monkeypatch, print_to_test_pdf):
    monkeypatch.setattr('myselfieai.app.local_ready', lambda: True)
    settings = Settings(ai_provider='local', countdown=1, auto_transform=True, output_dir=str(tmp_path / 'output'),
                        style_prompts={'Manga': 'Premier style', 'Aquarelle': 'Portrait aquarelle, même pose.'})
    window = BoothWindow(settings)
    window.show()
    assert window.manga_button.isEnabled()
    assert 'sur ce PC' in window.choice_note.text()
    window.start_button.click()
    window.style_buttons[1].click()
    wait_until(qt_app, lambda: window.shutter_button.isEnabled())
    window.shutter_button.click()
    wait_until(qt_app, lambda: window.page_name == 'result' and not window.jobs)
    assert not window.session.ai_error
    assert window.session.transformed.exists() and window.session.final.exists()
    window.submit_print()
    wait_until(qt_app, lambda: window.print_state == 'submitted' and not window.jobs)
    assert window.session.final.with_suffix('.pdf').exists()
    window.close()


def test_local_failure_never_auto_prints_or_retries(qt_app, fake_worker, tmp_path, monkeypatch):
    attempts, printed = [], []

    def timeout(command, **kwargs):
        attempts.append(command)
        raise subprocess.TimeoutExpired(command, kwargs['timeout'])

    monkeypatch.setattr('myselfieai.local_ai.subprocess.run', timeout)
    monkeypatch.setattr('myselfieai.app.local_ready', lambda: True)
    monkeypatch.setattr('myselfieai.app.print_image', lambda *args: printed.append(args))
    window = BoothWindow(Settings(ai_provider='local', auto_print=True, auto_transform=True,
                                  output_dir=str(tmp_path / 'photos')))
    try:
        window.begin()
        window.manga_button.click()
        wait_until(qt_app, lambda: window.shutter_button.isEnabled())
        window.camera_thread.shutter.set()
        wait_until(qt_app, lambda: window.page_name == 'result' and not window.jobs)
        assert window.session.ai_error and window.session.original.exists()
        assert window.session.final is None and not window.print_button.isVisible()
        qt_app.processEvents()
        assert len(attempts) == 1 and not printed
    finally:
        window.close()


def test_legacy_default_prompt_migrates_but_custom_prompt_survives(tmp_path):
    path = tmp_path / 'settings.json'
    path.write_text(json.dumps({'prompt': LEGACY_PROMPT}), encoding='utf-8')
    assert Settings.load(tmp_path).prompt == DEFAULT_PROMPT
    path.write_text(json.dumps({'prompt': 'Mon style personnalisé'}), encoding='utf-8')
    assert Settings.load(tmp_path).prompt == 'Mon style personnalisé'
