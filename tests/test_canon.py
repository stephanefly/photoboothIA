"""Contrats EDSDK avec SDK de test : aucune DLL ni caméra physique."""
import ctypes as C
from io import BytesIO
import json
import threading
from types import SimpleNamespace

from PIL import Image
import pytest

from myselfieai import canon
from myselfieai.app import BoothWindow
from myselfieai.config import Settings
from myselfieai.settings_ui import SettingsDialog
from test_app import wait_until


@pytest.fixture(autouse=True)
def windows_adapter(monkeypatch):
    monkeypatch.setattr("myselfieai.platforms.is_linux", lambda: False)


def number(ref):
    return getattr(ref, 'value', ref) or 0


def put(pointer, kind, value):
    C.cast(pointer, C.POINTER(kind))[0] = value


def jpeg(size):
    output = BytesIO()
    Image.new('RGB', size, 'green').save(output, 'JPEG')
    return output.getvalue()


class FakeSdk:
    EdsCreateEvfImageRef = True
    EdsGetPropertyDesc = True

    def __init__(self):
        self.dll = self
        self.properties = {canon.SAVE_TO: 1, canon.EVF_MODE: 0, canon.EVF_OUTPUT: 1}
        self.properties[canon.EXPOSURE['iso']] = 0x48
        self.original = self.properties.copy()
        self.names = [b'Canon EOS 550D']
        self.ports = []
        self.released, self.commands, self.cancelled = [], [], []
        self.streams, self.evf, self.queue = {}, {}, []
        self.handler = None
        self.next_ref = 20
        self.closed = False
        self.ready = True
        self.no_transfer = False
        self.raw_first = False
        self.fail_download = False
        self.raw_only = False

    def call(self, name, *args):
        if name == 'EdsGetCameraList':
            put(args[0], canon.REF, 1)
        elif name == 'EdsGetChildCount':
            put(args[1], canon.U32, len(self.names))
        elif name == 'EdsGetChildAtIndex':
            put(args[2], canon.REF, args[1] + 2)
        elif name == 'EdsGetDeviceInfo':
            index = number(args[0]) - 2
            info = C.cast(args[1], C.POINTER(canon.DeviceInfo)).contents
            info.description = self.names[index]
            info.port = self.ports[index] if self.ports else b''
        elif name == 'EdsGetPropertyData':
            put(args[4], canon.U32, self.properties[args[1]])
        elif name == 'EdsSetPropertyData':
            self.properties[args[1]] = C.cast(args[4], C.POINTER(canon.U32)).contents.value
        elif name == 'EdsGetPropertyDesc':
            desc = C.cast(args[2], C.POINTER(canon.PropertyDesc)).contents
            if args[1] == canon.EXPOSURE['iso']:
                desc.count = 2
                desc.codes[:2] = [0x48, 0x50]
        elif name == 'EdsSetObjectEventHandler':
            self.handler = args[2]
        elif name == 'EdsCreateMemoryStream':
            self.next_ref += 1
            put(args[1], canon.REF, self.next_ref)
        elif name == 'EdsCreateEvfImageRef':
            self.next_ref += 1
            put(args[1], canon.REF, self.next_ref)
            self.evf[self.next_ref] = number(args[0])
        elif name == 'EdsGetLength':
            put(args[1], canon.U64, len(self.streams[number(args[0])].raw) - 1)
        elif name == 'EdsGetPointer':
            put(args[1], canon.REF, C.addressof(self.streams[number(args[0])]))
        elif name == 'EdsSendCommand':
            self.commands.append(args[1:])
            if not self.no_transfer and (args[1] == canon.TAKE_PICTURE
                                        or args[2] in {canon.COMPLETELY, canon.COMPLETELY_WITHOUT_AF}):
                self.queue.extend([98] if self.raw_only else [98, 99] if self.raw_first else [99])
        elif name == 'EdsGetEvent' and self.queue:
            ref = self.queue.pop(0)
            canon.CALLBACK(number(self.handler))(canon.REQUEST_TRANSFER, ref, None)
        elif name == 'EdsGetDirectoryItemInfo':
            info = C.cast(args[1], C.POINTER(canon.DirectoryInfo)).contents
            info.size = len(jpeg((321, 215)))
            info.filename = b'IMG_0001.CR2' if number(args[0]) == 98 else b'IMG_0001.JPG'
        elif name == 'EdsDownload':
            if self.fail_download:
                raise RuntimeError('Déconnexion pendant le transfert')
            self.streams[number(args[2])] = C.create_string_buffer(jpeg((321, 215)))
        elif name == 'EdsDownloadCancel':
            self.cancelled.append(number(args[0]))
        elif name in {'EdsOpenSession', 'EdsCloseSession', 'EdsSetCapacity', 'EdsDownloadComplete'}:
            pass
        elif name != 'EdsGetEvent':
            raise AssertionError(name)

    def EdsDownloadEvfImage(self, camera, evf):
        if not self.ready:
            return canon.NOT_READY
        self.streams[self.evf[number(evf)]] = C.create_string_buffer(jpeg((64, 48)))
        return 0

    def release(self, ref):
        if ref:
            self.released.append(number(ref))

    def close(self):
        self.closed = True


@pytest.fixture
def sdk(monkeypatch):
    sdk = FakeSdk()
    monkeypatch.setattr(canon, 'EdsSdk', lambda folder: sdk)
    return sdk


def test_preview_is_distinct_from_full_capture_and_state_is_restored(sdk, tmp_path):
    camera = canon.CanonCamera(Settings(output_dir=str(tmp_path)))
    assert camera.read().size == (64, 48)
    assert camera.capture().size == (321, 215)
    assert sdk.commands == [(canon.PRESS_SHUTTER, canon.COMPLETELY), (canon.PRESS_SHUTTER, 0)]
    assert 99 in sdk.released
    camera.close()
    camera.close()
    assert sdk.closed and sdk.handler is None and sdk.properties == sdk.original
    assert 1 in sdk.released and 2 in sdk.released
    assert not canon._sdk_lock.locked()


def test_missing_device_releases_sdk(sdk):
    sdk.names = []
    with pytest.raises(canon.CanonDisconnected, match='Aucun Canon reconnu'):
        canon.CanonCamera(Settings())
    assert sdk.closed and not canon._sdk_lock.locked()


@pytest.mark.parametrize('name', [b'Canon EOS 550D', b'Canon EOS 600D', b'Canon EOS R6 Mark II', b'Description EDSDK', b''])
def test_any_model_enumerated_by_sdk_can_capture(sdk, name):
    sdk.names = [name]
    camera = canon.CanonCamera(Settings())
    try:
        assert camera.model_name == (name.decode() or 'Canon (modèle non communiqué)')
        assert camera.capture().size == (321, 215)
    finally:
        camera.close()


def test_priority_and_session_reconnect_match_model_and_port(sdk):
    sdk.names = [b'Canon EOS R6', b'Canon EOS Rebel T3i', b'Canon EOS Kiss X4', b'Canon EOS Kiss X4']
    sdk.ports = [b'USB C', b'USB B', b'USB D', b'USB A']
    assert canon.detect_canon('sdk') == ['Canon EOS Kiss X4', 'Canon EOS Kiss X4', 'Canon EOS Rebel T3i', 'Canon EOS R6']
    assert sorted(sdk.released) == [1, 2, 3, 4, 5]
    camera = canon.CanonCamera(Settings())
    selected = camera.device
    assert selected == canon.CanonDevice('Canon EOS Kiss X4', 'usb a')
    camera.close()
    sdk.ports.pop()
    sdk.names.pop()
    with pytest.raises(canon.CanonDisconnected, match='même port'):
        canon.CanonCamera(Settings(), preferred_device=selected)
    sdk.names.insert(0, b'Canon EOS Kiss X4')
    sdk.ports.insert(0, b'USB A')
    camera = canon.CanonCamera(Settings(), preferred_device=selected)
    try:
        assert camera.device == selected and number(camera.camera) == 2
    finally:
        camera.close()


def test_preview_is_optional_but_jpeg_capture_still_works(sdk, monkeypatch):
    call = sdk.call

    def unsupported(name, *args):
        if name == 'EdsSetPropertyData' and args[1] == canon.EVF_OUTPUT:
            raise canon.CanonError(name, 0x50)
        return call(name, *args)

    monkeypatch.setattr(sdk, 'call', unsupported)
    camera = canon.CanonCamera(Settings(canon_wired_flash=True))
    try:
        assert not camera.live_view and '0x00000050' in camera.preview_note
        assert sdk.properties[canon.EVF_MODE] == 0  # Le flash ne dépend plus de l'EVF.
        assert camera.read() is None and camera.capture().size == (321, 215)
    finally:
        camera.close()


@pytest.mark.parametrize('autofocus,code', [(True, 0x07), (False, 0x07), (True, 0x8D01)])
def test_shutter_fallback_needs_explicit_unsupported_and_af_enabled(sdk, monkeypatch, autofocus, code):
    call = sdk.call

    def unavailable_press(name, *args):
        if name == 'EdsSendCommand' and args[1] == canon.PRESS_SHUTTER and args[2] != 0:
            sdk.commands.append(args[1:])
            raise canon.CanonError(name, code)
        return call(name, *args)

    monkeypatch.setattr(sdk, 'call', unavailable_press)
    camera = canon.CanonCamera(Settings(canon_autofocus=autofocus))
    try:
        if autofocus and code == 0x07:
            assert camera.capture().size == (321, 215)
            assert sdk.commands == [(canon.PRESS_SHUTTER, canon.COMPLETELY), (canon.TAKE_PICTURE, 0)]
        else:
            with pytest.raises(RuntimeError, match='Autofocus impossible' if autofocus else 'sans autofocus'):
                camera.capture()
            assert all(command != canon.TAKE_PICTURE for command, _ in sdk.commands)
    finally:
        camera.close()


def test_unavailable_host_transfer_identifies_model_and_sdk_error(sdk, monkeypatch):
    call = sdk.call

    def reject_save_to(name, *args):
        if name == 'EdsSetPropertyData' and args[1] == canon.SAVE_TO:
            raise canon.CanonError(name, 0x200A)
        return call(name, *args)

    sdk.names = [b'Canon EOS M50 Mark II']
    monkeypatch.setattr(sdk, 'call', reject_save_to)
    with pytest.raises(RuntimeError, match='EOS M50 Mark II.*Transfert vers le PC.*0x0000200A'):
        canon.CanonCamera(Settings())
    assert sdk.closed and not sdk.commands


def test_sdk_shutdown_event_is_detected_without_a_preview(sdk, monkeypatch):
    sdk.EdsSetCameraStateEventHandler = True
    call = sdk.call
    handler = None

    def with_state(name, *args):
        nonlocal handler
        if name == 'EdsSetCameraStateEventHandler':
            handler = args[2]
        elif name == 'EdsGetEvent' and handler:
            canon.STATE_CALLBACK(number(handler))(canon.STATE_SHUTDOWN, 0, None)
        else:
            return call(name, *args)

    monkeypatch.setattr(sdk, 'call', with_state)
    camera = canon.CanonCamera(Settings(canon_live_view=False))
    try:
        with pytest.raises(canon.CanonDisconnected, match='550D déconnecté'):
            camera.read()
    finally:
        camera.close()
    assert handler is None


def test_busy_connection_is_not_opened_twice(sdk):
    camera = canon.CanonCamera(Settings())
    try:
        with pytest.raises(RuntimeError, match='déjà active'):
            canon.CanonCamera(Settings())
    finally:
        camera.close()


def test_unavailable_network_root_fails_before_capture_and_closes_sdk(sdk):
    class MissingRoot:
        def exists(self):
            return False

        @property
        def parent(self):
            return self

    settings = Settings()
    settings.output_path = lambda: MissingRoot()
    with pytest.raises(RuntimeError, match='NAS'):
        canon.CanonCamera(settings)
    assert sdk.closed and not sdk.commands and not canon._sdk_lock.locked()


def test_raw_is_cancelled_and_jpeg_downloaded(sdk):
    sdk.raw_first = True
    camera = canon.CanonCamera(Settings())
    try:
        assert camera.capture().size == (321, 215)
        assert sdk.cancelled == [98]
    finally:
        camera.close()


def test_callback_error_is_propagated_and_never_escapes_native_callback(sdk):
    sdk.fail_download = True
    camera = canon.CanonCamera(Settings())
    try:
        with pytest.raises(RuntimeError, match='Déconnexion'):
            camera.capture()
        assert sdk.cancelled == [99]
    finally:
        camera.close()


def test_live_view_wait_and_capture_timeouts_do_not_trigger_again(sdk, monkeypatch):
    now = [0.0]
    monkeypatch.setattr(canon, 'monotonic', lambda: now[0])
    camera = canon.CanonCamera(Settings(canon_wired_flash=False))
    try:
        sdk.ready = False
        assert camera.read() is None
        now[0] = 16
        assert camera.read() is None and not camera.live_view
        assert '15 s' in camera.preview_note and sdk.properties[canon.EVF_MODE] == 0
        sdk.raw_only = True
        original_call = sdk.call

        def advance(name, *args):
            if name == 'EdsGetEvent':
                now[0] += 31
            return original_call(name, *args)

        sdk.call = advance
        with pytest.raises(RuntimeError, match='30 s.*IMG_0001.CR2'):
            camera.capture()
        assert len(sdk.commands) == 2  # Une pression et son relâchement, sans nouvel essai.
    finally:
        camera.close()


def test_capture_stop_releases_shutter(sdk):
    stop = threading.Event()
    camera = canon.CanonCamera(Settings(canon_wired_flash=False), stop)
    original_call = sdk.call

    def cancel(name, *args):
        if name == 'EdsGetEvent':
            stop.set()
        return original_call(name, *args)

    sdk.call = cancel
    sdk.no_transfer = True
    try:
        with pytest.raises(RuntimeError, match='annulée'):
            camera.capture()
        assert sdk.commands[-1] == (canon.PRESS_SHUTTER, 0)
    finally:
        camera.close()


def test_stopped_camera_does_not_trigger_a_picture(sdk):
    stop = threading.Event()
    camera = canon.CanonCamera(Settings(), stop)
    stop.set()
    try:
        with pytest.raises(RuntimeError, match='avant déclenchement'):
            camera.capture()
        assert not sdk.commands
    finally:
        camera.close()


def test_sdk_structures_and_dll_architecture(tmp_path):
    assert C.sizeof(canon.DeviceInfo) == 520
    assert C.sizeof(canon.DirectoryInfo) == 288
    assert C.sizeof(canon.Capacity) == 12
    dll = tmp_path / 'EDSDK.dll'
    data = bytearray(256)
    data[0:2], data[0x3C:0x40] = b'MZ', (128).to_bytes(4, 'little')
    data[128:134] = b'PE\0\0' + (0x8664 if C.sizeof(canon.REF) == 8 else 0x14C).to_bytes(2, 'little')
    dll.write_bytes(data)
    canon.check_dll_architecture(dll)
    data[132:134] = (0x14C if C.sizeof(canon.REF) == 8 else 0x8664).to_bytes(2, 'little')
    dll.write_bytes(data)
    with pytest.raises(RuntimeError, match='architecture'):
        canon.check_dll_architecture(dll)
    dll.write_bytes(b'Not a DLL')
    with pytest.raises(RuntimeError, match='invalide'):
        canon.check_dll_architecture(dll)


@pytest.mark.parametrize("wired_flash", [False, True])
def test_canon_guest_flow_reaches_pdf_with_sdk_double(qt_app, sdk, tmp_path, wired_flash, print_to_test_pdf):
    sdk.names = [b'Canon EOS 600D']
    window = BoothWindow(Settings(camera='canon', output_dir=str(tmp_path), countdown=1,
                                  canon_wired_flash=wired_flash))
    try:
        window.show()
        window.begin()
        window.classic_button.click()
        wait_until(qt_app, lambda: window.shutter_button.isEnabled())
        assert 'Canon EOS 600D' in window.canon_status.text()
        window.shutter_button.click()
        wait_until(qt_app, lambda: window.page_name == 'result' and not window.jobs)
        assert window.session.final.exists() and sdk.closed
        window.submit_print()
        wait_until(qt_app, lambda: window.print_state == 'submitted' and not window.jobs)
        assert window.session.final.with_suffix('.pdf').exists()
    finally:
        window.close()


def test_automatic_canon_can_take_a_photo_with_no_live_view_export(qt_app, sdk, tmp_path, monkeypatch):
    from myselfieai import camera

    monkeypatch.setattr(camera, 'find_sdk', lambda settings: str(tmp_path / 'sdk'))
    sdk.dll = SimpleNamespace(EdsGetPropertyDesc=True)
    window = BoothWindow(Settings(camera='auto', output_dir=str(tmp_path), countdown=1, canon_rotation=-90))
    try:
        window.show()
        window.begin()
        window.classic_button.click()
        wait_until(qt_app, lambda: window.shutter_button.isEnabled())
        assert 'Aperçu indisponible' in window.canon_status.text()
        assert window.capture_settings().capture_rotation() == -90
        window.shutter_button.click()
        wait_until(qt_app, lambda: window.page_name == 'result' and not window.jobs)
        assert window.session.final.exists() and sdk.closed
        assert window.settings.camera == 'auto'
    finally:
        window.close()


def test_explicit_webcam_does_not_use_canon_detection(qt_app, monkeypatch):
    from myselfieai import camera

    class UsbCamera:
        def __init__(self, settings):
            assert settings.webcam_index == 2

        def read(self):
            return Image.new('RGB', (32, 24))

        def capture(self):
            return self.read()

        def close(self):
            pass

    monkeypatch.setattr(camera, 'WebcamCamera', UsbCamera)
    found = []
    monkeypatch.setattr(camera, 'find_sdk', lambda settings: found.append(True))
    thread = camera.CameraThread(Settings(camera='webcam', webcam_index=2))
    captured = []
    thread.ready.connect(thread.shutter.set)
    thread.captured.connect(captured.append)
    try:
        thread.start()
        wait_until(qt_app, lambda: bool(captured))
        assert captured[0].startswith(b'\xff\xd8') and not found
    finally:
        thread.stop()
        assert thread.wait(2000)


def test_operator_canon_check_is_preview_only(qt_app, sdk):
    dialog = SettingsDialog(Settings())
    try:
        dialog.canon_test_button.click()
        wait_until(qt_app, lambda: not dialog.jobs)
        assert 'aperçu reçu' in dialog.canon_status.text()
        assert not dialog.canon_preview.image.isNull()
        assert not sdk.commands and sdk.closed
    finally:
        dialog.close()


def test_camera_panel_shows_only_selected_source_fields(qt_app):
    from PySide6.QtCore import QPoint, QRect
    from PySide6.QtWidgets import QLabel
    from myselfieai.widgets import STYLESHEET

    dialog = SettingsDialog(Settings())
    try:
        dialog.setStyleSheet(STYLESHEET)
        dialog.resize(900, 650)
        dialog.tabs.setCurrentIndex(1)
        dialog.show()
        qt_app.processEvents()
        assert dialog.simulation_row.isVisible() and not dialog.canon_sdk_row.isVisible()
        assert not dialog.canon_capture_button.isVisible()
        dialog.camera.setCurrentIndex(dialog.camera.findData('canon'))
        qt_app.processEvents()
        assert dialog.canon_sdk_row.isVisible() and dialog.canon_test_button.isVisible()
        assert dialog.canon_capture_button.isVisible()
        assert dialog.canon_live_view.isVisible() and dialog.canon_live_view.isChecked()
        assert dialog.canon_wired_flash.isVisible() and dialog.canon_wired_flash.isChecked()
        dialog.canon_live_view.setChecked(False)
        assert not dialog.canon_wired_flash.isEnabled()
        dialog.canon_live_view.setChecked(True)
        assert dialog.canon_wired_flash.isEnabled()
        assert "Mode Canon" not in {label.text() for label in dialog.tabs.widget(1).findChildren(QLabel)}
        assert dialog.canon_capture_button.y() < dialog.canon_test_button.y() < dialog.canon_sdk_row.y()
        viewport = dialog.tabs.widget(1).viewport()
        for control in (dialog.canon_capture_button, dialog.canon_test_button):
            position = control.mapTo(viewport, QPoint())
            assert viewport.rect().contains(QRect(position, control.size()))
        assert not dialog.webcam.isVisible() and not dialog.simulation_row.isVisible()
        dialog.camera.setCurrentIndex(dialog.camera.findData('webcam'))
        assert dialog.webcam.isVisible() and not dialog.canon_sdk_row.isVisible()
    finally:
        dialog.close()


def test_operator_test_capture_keeps_saved_wired_flash_sequence(qt_app, sdk, tmp_path, monkeypatch):
    root = tmp_path / 'settings'
    photos = tmp_path / 'photos'
    monkeypatch.setattr('myselfieai.config.data_dir', lambda: root)
    original_call = sdk.call
    events = []

    def track_live_view(operation, *args):
        if operation == 'EdsSetPropertyData' and args[1] in {canon.EVF_MODE, canon.EVF_OUTPUT}:
            value = C.cast(args[4], C.POINTER(canon.U32)).contents.value
            events.append((args[1], value))
        if operation == 'EdsSendCommand' and args[2] == canon.COMPLETELY:
            assert sdk.properties[canon.EVF_MODE] == 0
            assert not sdk.properties[canon.EVF_OUTPUT] & canon.EVF_PC
            events.append('capture')
        if operation == 'EdsDownloadComplete':
            events.append('JPEG')
        return original_call(operation, *args)

    sdk.call = track_live_view
    dialog = SettingsDialog(Settings(camera='canon', output_dir=str(photos)))
    try:
        assert 'aperçu' in dialog.canon_test_button.text()
        dialog.canon_capture_button.click()
        wait_until(qt_app, lambda: not dialog.jobs)
        assert 'Photo enregistrée' in dialog.canon_status.text()
        assert len(list((dialog.value.output_path() / "Originals").glob("*.jpg"))) == 1
        assert events == [
            (canon.EVF_MODE, 1), (canon.EVF_OUTPUT, 3),
            (canon.EVF_OUTPUT, 1), (canon.EVF_MODE, 0),
            'capture', 'JPEG', (canon.EVF_MODE, 1), (canon.EVF_OUTPUT, 3),
            (canon.EVF_OUTPUT, 1), (canon.EVF_MODE, 0),
        ]
        assert sdk.closed
        dialog.save()
        assert dialog.result() == dialog.DialogCode.Accepted
        saved = Settings.load(root)
        assert saved.canon_live_view and saved.canon_wired_flash
    finally:
        dialog.close()


def test_legacy_wired_flash_mode_migrates_but_new_no_preview_mode_stays_off(tmp_path):
    (tmp_path / 'settings.json').write_text(json.dumps({'camera': 'canon', 'canon_live_view': False}),
                                           encoding='utf-8')
    migrated = Settings.load(tmp_path)
    assert migrated.canon_wired_flash and migrated.canon_live_view
    Settings(camera='canon', canon_live_view=False, canon_wired_flash=False).save(tmp_path)
    reloaded = Settings.load(tmp_path)
    assert not reloaded.canon_live_view and not reloaded.canon_wired_flash


def test_fresh_and_previous_installations_default_to_wired_flash(tmp_path):
    fresh = Settings.load(tmp_path)
    assert fresh.canon_live_view and fresh.canon_wired_flash
    (tmp_path / 'settings.json').write_text(json.dumps({
        'camera': 'canon', 'canon_live_view': True, 'canon_wired_flash': False, 'copies': 3,
    }), encoding='utf-8')
    upgraded = Settings.load(tmp_path)
    assert upgraded.canon_live_view and upgraded.canon_wired_flash
    assert upgraded.copies == 3
    upgraded.canon_wired_flash = False
    upgraded.save(tmp_path)
    assert not Settings.load(tmp_path).canon_wired_flash


def test_wired_flash_retries_busy_live_view_setting_before_one_shot(sdk, monkeypatch):
    call = sdk.call
    busy_attempts = []

    def busy_once(operation, *args):
        if operation == 'EdsSetPropertyData' and args[1] == canon.EVF_MODE:
            value = C.cast(args[4], C.POINTER(canon.U32)).contents.value
            if value == 0 and not busy_attempts:
                busy_attempts.append(True)
                raise canon.CanonError(operation, canon.DEVICE_BUSY)
        return call(operation, *args)

    monkeypatch.setattr(sdk, 'call', busy_once)
    camera = canon.CanonCamera(Settings(canon_wired_flash=True))
    try:
        assert camera.read() is not None
        assert camera.capture().size == (321, 215)
        assert sdk.commands == [(canon.PRESS_SHUTTER, canon.COMPLETELY), (canon.PRESS_SHUTTER, 0)]
        assert busy_attempts and sdk.properties[canon.EVF_MODE] == 1
    finally:
        camera.close()


def test_wired_flash_does_not_trigger_if_live_view_stays_on(sdk, monkeypatch):
    camera = canon.CanonCamera(Settings(canon_wired_flash=True))
    write = camera._set_property
    times = iter([0, 3])
    monkeypatch.setattr(canon, 'monotonic', lambda: next(times, 4))

    def refuse_evff_off(prop, value):
        if (prop, value) != (canon.EVF_MODE, 0):
            write(prop, value)

    monkeypatch.setattr(camera, '_set_property', refuse_evff_off)
    try:
        with pytest.raises(RuntimeError, match='ne s’est pas arrêté'):
            camera.capture()
        assert not sdk.commands
        assert sdk.properties[canon.EVF_OUTPUT] & canon.EVF_PC
    finally:
        monkeypatch.setattr(camera, '_set_property', write)
        camera.close()


def test_exposure_is_verified_and_restored_and_capture_can_skip_live_view_and_af(sdk):
    settings = Settings(canon_exposure={'iso': 0x50}, canon_live_view=False, canon_autofocus=False)
    camera = canon.CanonCamera(settings)
    try:
        assert camera.read() is None
        assert sdk.properties[canon.EXPOSURE['iso']] == 0x50 and sdk.properties[canon.EVF_MODE] == 0
        assert camera.capture().size == (321, 215)
        assert camera.jpeg == jpeg((321, 215))
        assert sdk.commands[0] == (canon.PRESS_SHUTTER, canon.COMPLETELY_WITHOUT_AF)
    finally:
        camera.close()
    assert sdk.properties == sdk.original
    with pytest.raises(RuntimeError, match='indisponible'):
        canon.CanonCamera(Settings(canon_exposure={'iso': 0x58}))
    assert not canon._sdk_lock.locked()


def test_reconnect_after_interrupted_capture_does_not_trigger_automatically(qt_app, monkeypatch):
    from myselfieai import camera
    attempts, commands, ready, notifications = [], [], [], []

    class Source:
        device = canon.CanonDevice('Canon EOS 600D', 'usb b')

        def __init__(self, settings, stop, preferred_device=None):
            if attempts:
                assert preferred_device == self.device
            attempts.append(self)
            self.closed = False

        def read(self):
            return Image.new('RGB', (32, 24))

        def capture(self):
            commands.append(self)
            if self is attempts[0]:
                raise canon.CanonDisconnected('USB')
            return self.read()

        def close(self):
            self.closed = True

    monkeypatch.setattr(camera, 'CanonCamera', Source)
    thread = camera.CameraThread(Settings(camera='canon'))
    thread.reconnect_interval = 0.02
    thread.ready.connect(lambda: ready.append(True))
    thread.reconnecting.connect(notifications.append)
    try:
        thread.start()
        wait_until(qt_app, lambda: len(ready) == 1)
        thread.shutter.set()
        wait_until(qt_app, lambda: len(ready) == 2)
        assert len(attempts) == 2 and commands == [attempts[0]] and attempts[0].closed
        assert notifications and 'Capture interrompue' in notifications[0]
        thread.shutter.set()
        wait_until(qt_app, lambda: not thread.isRunning())
        assert commands == attempts
    finally:
        thread.stop()
        assert thread.wait(2000)


def test_original_jpeg_keeps_exif_and_result_view_displays_its_orientation(qt_app, tmp_path):
    from myselfieai.widgets import ImageView
    from myselfieai.workflow import create_session

    image = Image.new('RGB', (90, 60), 'green')
    exif = image.getexif()
    exif[274] = 6
    output = BytesIO()
    image.save(output, 'JPEG', exif=exif)
    original = output.getvalue()
    session = create_session(original, Settings(output_dir=str(tmp_path)))
    assert session.original.read_bytes() == original
    view = ImageView()
    view.set_image(session.original)
    assert (view.image.width(), view.image.height()) == (60, 90)


def test_manual_canon_rotation_is_used_in_composition_and_original_preview(qt_app, tmp_path):
    from myselfieai.widgets import ImageView
    from myselfieai.workflow import create_session, finish_session

    settings = Settings(camera='canon', canon_rotation=-90, output_dir=str(tmp_path))
    settings.save(tmp_path)
    settings = Settings.load(tmp_path)
    photo = Image.new('RGB', (120, 80), 'blue')
    photo.paste('red', (0, 0, 60, 80))
    output = BytesIO()
    photo.save(output, 'JPEG')
    original = output.getvalue()
    session = finish_session(create_session(original, settings), settings)
    assert session.original.read_bytes() == original
    with Image.open(session.final) as result:
        assert result.size == (80, 120)
        assert result.getpixel((40, 100))[0] > 240
        assert result.getpixel((40, 20))[2] > 240
    view = ImageView()
    view.set_image(session.original, settings.capture_rotation())
    assert (view.image.width(), view.image.height()) == (80, 120)
    assert view.image.pixelColor(40, 100).red() > 240
