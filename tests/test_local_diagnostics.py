"""Diagnostics du vrai worker et interface, sans installation de torch ni GPU."""
from contextlib import contextmanager
from pathlib import Path
import sys
from types import SimpleNamespace

from PIL import Image
from PySide6.QtWidgets import QApplication, QDialog, QPlainTextEdit, QPushButton

from local_manga import engine as local_engine
from myselfieai.ai_test_ui import AITestDialog
from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.widgets import show_diagnostic
from myselfieai.workflow import create_session, finish_session
from test_app import wait_until


def failure_worker(tmp_path, monkeypatch):
    monkeypatch.setattr('myselfieai.platforms.is_linux', lambda: False)
    runner = tmp_path / 'runner.py'
    worker = Path(__file__).resolve().parents[1] / 'local_manga' / 'worker.py'
    runner.write_text('''import runpy, sys
from types import ModuleType
stub = ModuleType('engine')
class Engine:
    stage = 'generate'
    device_name = 'AMD Radeon RX 580'
    def transform(self, source, output, prompt, *, resolution, steps):
        raise RuntimeError('Cannot set version_counter for inference tensor ' + prompt + ' ' + source + ' sk-private-example')
stub.MangaEngine = Engine
stub.download_model = lambda: None
stub.MODEL_ID = 'nitrosocke/Ghibli-Diffusion'
stub.REVISION = '7600fd7'
sys.modules['engine'] = stub
''' + f'runpy.run_path({str(worker)!r}, run_name="__main__")\n', encoding='utf-8')
    monkeypatch.setattr('myselfieai.local_ai.local_paths', lambda: (tmp_path, Path(sys.executable), runner))
    monkeypatch.setattr('myselfieai.local_ai.local_ready', lambda: True)


def test_worker_failure_is_saved_and_details_open_without_retry(qt_app, tmp_path, monkeypatch):
    failure_worker(tmp_path, monkeypatch)
    settings = Settings(ai_provider='local', output_dir=str(tmp_path / 'photos'), prompt='Mon prompt privé')
    session = create_session(jpeg_bytes(demo_photo()), settings)
    original = session.original.read_bytes()
    finish_session(session, settings, manga=True)
    details = (session.directory / 'diagnostic_ia.txt').read_text(encoding='utf-8')
    for expected in ('version_counter', 'RuntimeError', 'Étape : génération', 'RX 580',
                     'torch-directml', 'Python', 'worker.py:', 'no_grad'):
        assert expected in details
    for private in (settings.prompt, str(tmp_path), 'sk-private-example'):
        assert private not in details and private not in session.ai_error
    assert session.original.read_bytes() == original and session.final is None
    opened = []
    monkeypatch.setattr('myselfieai.app.show_diagnostic', lambda parent, text: opened.append(text))
    window = BoothWindow(settings)
    try:
        window.show()
        window.on_processed(session)
        assert window.details_button.isVisible() and not window.print_button.isVisible()
        window.details_button.click()
        assert opened == [details] and not window.jobs
        finish_session(session, settings, keep_original=True)
        window.on_processed(session)
        assert not window.details_button.isVisible() and session.final.exists()
        assert not session.ai_details  # L’historique sur disque est conservé.
    finally:
        window.close()


def test_operator_test_shows_local_error_details(qt_app, tmp_path, monkeypatch):
    failure_worker(tmp_path, monkeypatch)
    photo = tmp_path / 'portrait.jpg'
    demo_photo().save(photo)
    dialog = AITestDialog(Settings(ai_provider='local', output_dir=str(tmp_path / 'photos')), '')
    opened = []
    monkeypatch.setattr('myselfieai.ai_test_ui.show_diagnostic', lambda parent, text: opened.append(text))
    try:
        dialog.show()
        dialog.set_photo(photo)
        dialog.generate_button.click()
        wait_until(qt_app, lambda: dialog.job is None)
        assert dialog.details_button.isVisible()
        dialog.details_button.click()
        assert len(opened) == 1 and 'version_counter' in opened[0]
        assert dialog.session.original.exists() and dialog.session.final is None
        assert not dialog.session.original.with_suffix('.pdf').exists()
    finally:
        dialog.close()


def test_engine_encodes_and_generates_without_inference_mode(tmp_path, monkeypatch):
    state = {'no_grad': False, 'calls': 0}

    @contextmanager
    def no_grad():
        state['no_grad'] = True
        try:
            yield
        finally:
            state['no_grad'] = False

    class Generator:
        def __init__(self, device):
            assert device == 'cpu'

        def manual_seed(self, seed):
            assert seed == 42
            return self

    def encode(pipe, prompt):
        assert state['no_grad'] and prompt == 'Prompt exact'
        return 'positive', 'negative'

    def pipeline(**kwargs):
        assert state['no_grad']
        assert kwargs['prompt_embeds'] == 'positive' and kwargs['negative_prompt_embeds'] == 'negative'
        state['calls'] += 1
        return SimpleNamespace(images=[kwargs['image']], nsfw_content_detected=None)

    # Pas de module inference_mode : une régression échouerait immédiatement.
    monkeypatch.setitem(sys.modules, 'torch', SimpleNamespace(no_grad=no_grad, Generator=Generator))
    monkeypatch.setattr(local_engine, 'encode_prompts', encode)
    engine = local_engine.MangaEngine()
    engine.pipe = pipeline
    source, output = tmp_path / 'source.png', tmp_path / 'output.png'
    Image.new('RGB', (653, 811), 'green').save(source)
    engine.transform(source, output, 'Prompt exact')
    assert state == {'no_grad': False, 'calls': 1}
    with Image.open(output) as image:
        assert image.size == (653, 811)


def test_scrollable_diagnostic_can_be_copied_without_closing(qt_app, monkeypatch):
    text = '\n'.join(f'Ligne technique {i}' for i in range(100))
    seen, copied = [], []
    monkeypatch.setattr(QApplication, 'clipboard', lambda: SimpleNamespace(setText=copied.append))

    def inspect(dialog):
        dialog.show()
        qt_app.processEvents()
        editor = dialog.findChild(QPlainTextEdit)
        seen.append((editor.isReadOnly(), editor.toPlainText(), editor.verticalScrollBar().maximum()))
        buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
        buttons['Copier'].click()
        seen.append(dialog.isVisible())
        buttons['Fermer'].click()
        return dialog.result()

    monkeypatch.setattr(QDialog, 'exec', inspect)
    show_diagnostic(None, text)
    assert seen[0][0] and seen[0][1] == text and seen[0][2] > 0
    assert seen[1] and copied == [text]
