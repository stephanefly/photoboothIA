"""Mesure de la tentative, affichage figé et remise à zéro, sans API réelle."""
import pytest

from myselfieai.ai_test_ui import AITestDialog
from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.widgets import ElapsedTimeLabel
from test_app import wait_until


@pytest.fixture
def clock(monkeypatch):
    now = [0.0]
    monkeypatch.setattr('myselfieai.widgets.perf_counter', lambda: now[0])
    return now


def test_elapsed_clock_refreshes_freezes_and_resets(qt_app, clock):
    label = ElapsedTimeLabel()
    try:
        assert label.isHidden() and label.elapsed is None
        label.start()
        clock[0] = 7.3
        # Déclenche le vrai timer Qt ; aucun calcul ne doit bloquer ses mises à jour.
        wait_until(qt_app, lambda: label.text() == 'Traitement : 7,3 s')
        assert label.stop() == 'Traitement : 7,3 s'
        clock[0] = 30
        label.refresh()
        assert label.elapsed == 7.3 and not label.timer.isActive()
        label.reset()
        assert label.elapsed is None and not label.text() and label.isHidden()
        label.start()
        clock[0] = 32
        assert label.stop() == 'Traitement : 2,0 s'
    finally:
        label.close()


@pytest.mark.parametrize('manga', [False, True])
def test_capture_displays_elapsed_time_on_result(qt_app, tmp_path, clock, manga):
    window = BoothWindow(Settings(output_dir=str(tmp_path), auto_transform=True))
    try:
        window.show()
        window.manga = manga
        window.on_captured(jpeg_bytes(demo_photo()))
        assert window.page_name == 'processing' and window.processing_clock.timer.isActive()
        clock[0] = 6.4
        wait_until(qt_app, lambda: window.page_name == 'result' and not window.jobs)
        assert window.result_duration.isVisible()
        assert window.result_duration.text() == 'Traitement : 6,4 s'
        assert not window.processing_clock.timer.isActive()
        clock[0] = 50
        qt_app.processEvents()
        assert window.result_duration.text() == 'Traitement : 6,4 s'
        window.restart_button.click()
        assert window.page_name == 'home' and window.result_duration.isHidden()
        assert window.processing_clock.elapsed is None
    finally:
        window.close()


def test_failed_capture_and_manual_retry_have_separate_times(qt_app, tmp_path, monkeypatch, clock):
    attempts = []

    class Provider:
        def transform(self, image, prompt):
            attempts.append(prompt)
            if len(attempts) == 1:
                raise RuntimeError('Échec de test')
            return image

    monkeypatch.setattr('myselfieai.workflow.make_provider', lambda *args: Provider())
    window = BoothWindow(Settings(output_dir=str(tmp_path), auto_transform=True))
    try:
        window.show()
        window.manga = True
        window.on_captured(jpeg_bytes(demo_photo()))
        clock[0] = 10.4
        wait_until(qt_app, lambda: window.page_name == 'result' and not window.jobs)
        assert window.session.ai_error and window.result_duration.text() == 'Traitement : 10,4 s'
        clock[0] = 100
        window.retry_ai.click()
        assert window.result_duration.isHidden()
        assert window.processing_clock.text() == 'Traitement : 0,0 s'
        clock[0] = 103.1
        wait_until(qt_app, lambda: window.page_name == 'result' and not window.jobs)
        assert not window.session.ai_error and len(attempts) == 2
        assert window.result_duration.text() == 'Traitement : 3,1 s'
    finally:
        window.close()


def test_operator_clock_freezes_at_result_and_clears_on_new_photo(qt_app, tmp_path, clock):
    photo = tmp_path / 'photo.jpg'
    demo_photo().save(photo)
    dialog = AITestDialog(Settings(output_dir=str(tmp_path / 'photos')), '')
    try:
        dialog.show()
        dialog.set_photo(photo)
        assert dialog.processing_clock.isHidden()
        dialog.generate_button.click()
        assert dialog.processing_clock.timer.isActive()
        clock[0] = 5.8
        wait_until(qt_app, lambda: dialog.job is None)
        assert dialog.session.transformed.exists()
        assert dialog.processing_clock.text() == 'Traitement : 5,8 s'
        assert not dialog.processing_clock.timer.isActive()
        dialog.set_photo(photo)
        assert dialog.processing_clock.isHidden() and dialog.processing_clock.elapsed is None
    finally:
        dialog.close()
