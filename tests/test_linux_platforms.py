"""Contrats Ubuntu sans boîtier, imprimante ni service de clés réels."""

import io
import json
from hashlib import sha256
import os
from pathlib import Path
import runpy
import subprocess
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

from myselfieai import desktop_updates, platforms, printing
from myselfieai.camera import open_canon
from myselfieai.config import Settings, data_dir, get_api_key, save_api_key
from myselfieai.hardware_setup import discover_canon, apply_discovery
from myselfieai.platforms.linux import camera, secrets
from myselfieai.settings_ui import SettingsDialog


@pytest.fixture(autouse=True)
def ubuntu(monkeypatch):
    monkeypatch.setattr(platforms, 'is_linux', lambda: True)


def jpeg():
    output = io.BytesIO()
    Image.new('RGB', (40, 30)).save(output, 'JPEG')
    return output.getvalue()


class GPhotoError(Exception):
    def __init__(self, code):
        super().__init__('libgphoto2 simulé')
        self.code = code


@pytest.fixture
def gphoto(monkeypatch):
    payload = jpeg()
    jpeg_file = SimpleNamespace(get_data_and_size=lambda: memoryview(payload))
    found = [('Canon EOS 600D', 'usb:001,005'), ('Webcam', 'usb:001,012')]
    actions = []

    class Camera:
        def set_port_info(self, port):
            actions.append(('port', port))

        def init(self):
            actions.append('init')

        def capture_preview(self):
            actions.append('preview')
            return jpeg_file

        def capture(self, mode):
            actions.append('trigger')
            return SimpleNamespace(folder='/DCIM', name='TEST.JPG')

        def file_get(self, folder, name, mode):
            actions.append(('file', folder, name))
            return jpeg_file

        def exit(self):
            actions.append('exit')

    class Ports(list):
        def load(self):
            self.extend(port for _, port in found)

        def lookup_path(self, port):
            return self.index(port)

    gp = SimpleNamespace(Camera=Camera, PortInfoList=Ports, GPhoto2Error=GPhotoError,
                         gp_camera_autodetect=lambda: (0, found), check_result=lambda result: result[1],
                         GP_CAPTURE_IMAGE=1, GP_FILE_TYPE_NORMAL=1, GP_ERROR_NOT_SUPPORTED=-6,
                         GP_ERROR_CAMERA_BUSY=-110, GP_ERROR_IO_USB_FIND=-52, GP_ERROR_BAD_PARAMETERS=-2,
                         found=found, actions=actions, payload=payload)
    monkeypatch.setattr(camera, 'library', lambda: gp)
    return gp


def test_gphoto_usb_discovery_and_jpeg_use_the_same_session(gphoto):
    sdk, models, source, note = discover_canon(Settings())
    assert (sdk, models, source, note) == ('', ['Canon EOS 600D'], 'gphoto2', '')
    settings = apply_discovery(Settings(canon_wired_flash=False), {'cameras': models, 'camera_source': source})
    assert settings.camera == 'canon'
    with_app = open_canon(settings)
    try:
        assert with_app.model_name == 'Canon EOS 600D'
        assert with_app.read().size == (40, 30)
        assert with_app.capture().size == (40, 30) and with_app.jpeg == gphoto.payload
    finally:
        with_app.close()
    assert gphoto.actions == [('port', 'usb:001,005'), 'init', 'preview', 'trigger', ('file', '/DCIM', 'TEST.JPG'), 'exit']


def test_gphoto_downgrades_unavailable_preview_and_reconnects_a_unique_model(gphoto, monkeypatch):
    def unsupported(_):
        raise GPhotoError(gphoto.GP_ERROR_NOT_SUPPORTED)

    monkeypatch.setattr(gphoto.Camera, 'capture_preview', unsupported)

    def unplugged(_):
        raise GPhotoError(gphoto.GP_ERROR_IO_USB_FIND)

    monkeypatch.setattr(gphoto.Camera, 'exit', unplugged)
    settings = Settings(camera='canon')
    source = open_canon(settings)
    try:
        assert source.read() is None and not source.live_view
        assert source.capture().size == (40, 30)
        device = source.device
    finally:
        source.close()
    gphoto.found[:] = [('Canon EOS 600D', 'usb:001,010')]
    renewed = open_canon(settings, preferred_device=device)
    try:
        assert renewed.device.port == 'usb:001,010'
    finally:
        renewed.close()
    gphoto.found.append(('Canon EOS 600D', 'usb:001,011'))
    with pytest.raises(platforms.CanonDisconnected):
        open_canon(settings, preferred_device=device)


def test_cups_checks_driver_model_and_linux_ui_uses_shared_tabs(qt_app):
    def queue(model):
        return SimpleNamespace(isNull=lambda: False, makeAndModel=lambda: model, printerName=lambda: 'DS620')

    assert printing.is_ds620(queue('DNP DS620 - CUPS+Gutenprint v5.3.4'))
    assert printing.is_ds620(queue('Dai Nippon Printing DS620 - CUPS+Gutenprint v5.3.4'))
    assert not printing.is_ds620(queue('Generic IPP Printer'))
    dialog = SettingsDialog(Settings(camera='canon', ai_provider='openai'))
    try:
        assert 'libgphoto2' in dialog.camera.currentText()
        assert dialog.canon_sdk_row.isHidden()
        assert not dialog.provider.model().item(dialog.provider.findData('local')).isEnabled()
        assert 'À propos' in [dialog.tabs.tabText(i) for i in range(dialog.tabs.count())]
    finally:
        dialog.close()


def test_secret_service_preserves_existing_config_and_uses_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv('XDG_DATA_HOME', str(tmp_path / 'xdg'))
    assert data_dir() == tmp_path / 'xdg' / 'MySelfieAI'
    stored = {}
    monkeypatch.setattr(secrets, 'backend', lambda: SimpleNamespace(
        set_password=lambda service, provider, value: stored.update({(service, provider): value}),
        get_password=lambda service, provider: stored[(service, provider)]))
    save_api_key('test-synthetic-key')
    assert get_api_key() == 'test-synthetic-key' and not (data_dir() / 'config.yaml').exists()


def test_linux_uses_only_deb_assets_with_valid_digest(monkeypatch):
    version = '0.6.1'
    tag = 'booth-v' + version

    def asset(name):
        return {
            'name': name, 'state': 'uploaded', 'size': 3, 'digest': f'sha256:{sha256(b"deb").hexdigest()}',
            'browser_download_url': f'{desktop_updates._REPOSITORY}/releases/download/{tag}/{name}',
        }

    release = {'tag_name': tag, 'assets': [asset(f'MySelfieAI-Mise-a-jour-{version}-Windows-x64.exe')]}
    assert desktop_updates.release_update(release) is None
    deb = asset('MySelfieAI-Linux-amd64.deb')
    release['assets'].append(deb)
    monkeypatch.setattr(desktop_updates, 'open_url', lambda *_: io.BytesIO(json.dumps([release]).encode()))
    assert desktop_updates.available_update('0.6.0rc31').filename == deb['name']
    deb['digest'] = None
    assert desktop_updates.available_update('0.6.0rc31') is None


@pytest.mark.skipif(sys.platform != 'linux', reason='L’ouverture sécurisée du fichier utilise les drapeaux POSIX Linux')
@pytest.mark.parametrize('failed_at', ['apt', 'startup'])
def test_ubuntu_update_backs_up_before_apt_and_rolls_back_on_failure(monkeypatch, tmp_path, failed_at):
    helper = Path(__file__).resolve().parents[1] / 'linux' / 'apply-update'
    run = runpy.run_path(str(helper))['run']
    namespace = run.__globals__
    package = tmp_path / 'MySelfieAI-Linux-amd64.deb'
    package.write_bytes(b'verified test package')
    actions = []

    def command(*args, cwd=None):
        if args[0].endswith('dpkg-repack'):
            (cwd / 'myselfieai_previous.deb').write_bytes(b'backup')
            actions.append('backup')

    def field(archive, name):
        if archive.name == 'myselfieai_previous.deb':
            return '0.6.0~rc31'
        return {'Package': 'myselfieai', 'Architecture': 'amd64', 'Version': '0.6.0~rc32'}[name]

    def install(archive, restoring=False):
        actions.append('restore' if restoring else 'install')
        if not restoring and failed_at == 'apt':
            raise subprocess.CalledProcessError(1, 'apt-get')

    def verify_install(debian, display, caller):
        assert (debian, display, caller) == ('0.6.0~rc32', '0.6.0rc32', os.getuid())
        actions.append('verify')
        raise subprocess.CalledProcessError(1, 'myselfieai')

    monkeypatch.setitem(namespace, 'installed_version', lambda: '0.6.0~rc31')
    monkeypatch.setitem(namespace, 'command', command)
    monkeypatch.setitem(namespace, 'field', field)
    monkeypatch.setitem(namespace, 'install', install)
    monkeypatch.setitem(namespace, 'verify_install', verify_install)
    with pytest.raises(subprocess.CalledProcessError):
        run(str(package), sha256(package.read_bytes()).hexdigest(), '0.6.0rc31', '0.6.0rc32', os.getuid())
    assert actions == (['backup', 'install', 'verify', 'restore'] if failed_at == 'startup' else ['backup', 'install', 'restore'])
