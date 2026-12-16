"""Préparation automatique avec fichiers synthétiques, sans pilote ni SDK natif."""
import copy
import ctypes
import hashlib
from io import BytesIO
from pathlib import Path
import subprocess
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from PySide6.QtCore import QSizeF
from PySide6.QtGui import QPageSize

from myselfieai.config import Settings
from myselfieai.canon import sdk_folder
from myselfieai import hardware_setup as setup


@pytest.fixture(autouse=True)
def windows_adapter(monkeypatch):
    monkeypatch.setattr("myselfieai.platforms.is_linux", lambda: False)


def dll(bits=64, extra=b''):
    data = bytearray(256)
    data[:2] = b'MZ'
    data[0x3C:0x40] = (128).to_bytes(4, 'little')
    data[128:134] = b'PE\0\0' + (0x8664 if bits == 64 else 0x14C).to_bytes(2, 'little')
    return bytes(data) + extra


@pytest.fixture
def locations(tmp_path, monkeypatch):
    monkeypatch.setattr(setup, 'data_dir', lambda: tmp_path / 'data')
    monkeypatch.setattr(setup, 'project_root', lambda: tmp_path / 'project')
    monkeypatch.setattr(Path, 'home', classmethod(lambda cls: tmp_path / 'home'))
    monkeypatch.delenv('MYSELFIEAI_CANON_SDK', raising=False)
    return tmp_path


def test_sdk_zip_selects_correct_bits_and_keeps_dependencies(locations):
    archive = locations / 'Canon officiel.zip'
    bits = ctypes.sizeof(ctypes.c_void_p) * 8
    with ZipFile(archive, 'w') as z:
        z.writestr('Windows/EDSDK_64/Dll/EDSDK.dll', dll(bits))
        z.writestr('Windows/EDSDK_64/Dll/EdsImage.dll', b'dependency')
        z.writestr('Windows/EDSDK_32/Dll/EDSDK.dll', dll(32 if bits == 64 else 64))
        z.writestr('Documentation/README.txt', 'docs')
    imported = Path(setup.import_canon_sdk(archive))
    assert (imported / 'EDSDK.dll').read_bytes() == dll(bits)
    assert (imported / 'EdsImage.dll').read_bytes() == b'dependency'
    assert not (imported / 'README.txt').exists()
    assert setup.find_sdk(Settings()) == str(imported)
    second = Path(setup.import_canon_sdk(archive))
    assert second != imported and imported.exists()  # Pas d’écrasement d’une DLL utilisée.


@pytest.mark.parametrize('name', ['../escape.dll', '/tmp/escape.dll', 'x/../../escape.dll',
                                  'C:\\Windows\\escape.dll', '\\\\server\\share\\escape.dll'])
def test_zip_paths_cannot_escape_private_folder(locations, name):
    package = locations / 'unsafe.zip'
    with ZipFile(package, 'w') as z:
        z.writestr(name, dll())
    with pytest.raises(ValueError):
        setup.extract_package(package, locations / 'extract')
    assert not (locations / 'escape.dll').exists()


def test_sdk_wrong_architecture_and_ambiguous_versions_fail(locations):
    folder = locations / 'SDK'
    folder.mkdir()
    (folder / 'EDSDK.dll').write_bytes(dll(32 if ctypes.sizeof(ctypes.c_void_p) == 8 else 64))
    with pytest.raises(ValueError, match='compatible'):
        setup.import_canon_sdk(folder)
    bits = ctypes.sizeof(ctypes.c_void_p) * 8
    (folder / 'EDSDK.dll').write_bytes(dll(bits))
    nested = folder / 'other'
    nested.mkdir()
    (nested / 'EDSDK.dll').write_bytes(dll(bits, b'other version'))
    with pytest.raises(ValueError, match='Plusieurs versions'):
        setup.import_canon_sdk(folder)


@pytest.mark.parametrize('frozen', [False, True])
def test_standard_sdk_folder_wins_over_stale_setting(locations, monkeypatch, frozen):
    monkeypatch.setattr(setup.sys, 'frozen', frozen, raising=False)
    if frozen:
        monkeypatch.setattr(setup.sys, 'executable', str(locations / 'install' / 'MySelfieAI.exe'))
    folder = locations / ('install' if frozen else 'project') / 'sdk' / 'canon'
    folder.mkdir(parents=True)
    (folder / 'EDSDK.dll').write_bytes(dll(ctypes.sizeof(ctypes.c_void_p) * 8))
    settings = Settings(canon_sdk_dir=str(locations / 'wrong'))
    assert setup.find_sdk(settings) == str(folder)
    assert sdk_folder(settings) == folder


def test_detection_uses_windows_presence_and_preserves_duplicate_models(monkeypatch):
    monkeypatch.setattr(setup.sys, 'platform', 'win32')
    seen = []

    def run(arguments, **kwargs):
        seen.append(arguments)
        assert arguments[-1].startswith("$ErrorActionPreference")
        assert 'Get-PnpDevice -PresentOnly' in arguments[-1] and 'RunAs' not in arguments[-1]
        assert kwargs['timeout'] == 12
        return SimpleNamespace(returncode=0, stdout='[{"FriendlyName":"EOS 550D","Status":"OK"},{"FriendlyName":"EOS 550D","Status":"OK"}]')

    monkeypatch.setattr(setup.subprocess, 'run', run)
    names, warning = setup.canon_usb_devices()
    assert names == ['EOS 550D', 'EOS 550D'] and not warning and len(seen) == 1


def test_usb_uses_pnputil_when_windows_cim_is_unavailable(monkeypatch):
    monkeypatch.setattr(setup.sys, 'platform', 'win32')
    replies = iter([
        SimpleNamespace(returncode=1, stdout=''),
        SimpleNamespace(returncode=0, stdout=(
            'Identifiant : USB\\VID_04A9&PID_1234\\1\nDescription : Canon EOS 550D\n\n'
            'Identifiant : USB\\VID_04A9&PID_9999\\2\nDescription : Canon PIXMA\n\n'
            'Identifiant : USB\\VID_0000&PID_0002\\3\nDescription : Périphérique inconnu\n'
        )),
    ])
    monkeypatch.setattr(setup.subprocess, 'run', lambda *args, **kwargs: next(replies))
    names, note = setup.canon_usb_devices()
    assert names == ['Canon EOS 550D'] and 'PnPUtil' in note


def test_discovery_checks_driver_paper_and_local_needs_no_key(qt_app, locations, monkeypatch):
    monkeypatch.setattr(setup, 'find_sdk', lambda settings: 'SDK/Dll')
    monkeypatch.setattr(setup, 'detect_canon', lambda folder: ['Canon EOS 600D', 'Canon EOS R6'])
    monkeypatch.setattr(setup, 'canon_usb_devices', lambda: pytest.fail('Pas de second scan quand EDSDK répond.'))
    monkeypatch.setattr(setup, 'local_ready', lambda: True)
    monkeypatch.setattr(setup, 'get_api_key', lambda *args: (_ for _ in ()).throw(AssertionError('Local sans clé')))
    paper = QPageSize(QSizeF(101.6, 152.4), QPageSize.Unit.Millimeter, '4x6', QPageSize.SizeMatchPolicy.ExactMatch)
    printers = [SimpleNamespace(printerName=lambda: 'DP-DS620', isNull=lambda: False, makeAndModel=lambda: 'DP-DS620',
                                supportedPageSizes=lambda: [paper]),
                SimpleNamespace(printerName=lambda: 'DS620 incorrecte', isNull=lambda: False, makeAndModel=lambda: 'DP-DS620',
                                supportedPageSizes=lambda: [])]
    monkeypatch.setattr('myselfieai.printing.queue_info', lambda name: SimpleNamespace(driver='DP-DS620'))
    monkeypatch.setattr('PySide6.QtPrintSupport.QPrinterInfo.availablePrinters', lambda: printers)
    report = setup.discover(Settings(ai_provider='local'))
    assert report['printers'] == ['DP-DS620'] and report['printer_errors'] == ['DS620 incorrecte']
    assert report['cameras'] == ['Canon EOS 600D', 'Canon EOS R6'] and report['camera_source'] == 'edsdk'
    assert 'Local installé' in report['ai']


def test_usb_presence_without_edsdk_recognition_does_not_replace_webcam(monkeypatch):
    monkeypatch.setattr(setup, 'find_sdk', lambda settings: 'SDK/Dll')
    monkeypatch.setattr(setup, 'detect_canon', lambda folder: [])
    monkeypatch.setattr(setup, 'canon_usb_devices', lambda: (['Canon EOS R6'], ''))
    settings = Settings(camera='webcam')
    sdk, models, source, note = setup.discover_canon(settings)
    assert (sdk, models, source) == ('SDK/Dll', ['Canon EOS R6'], 'usb')
    assert 'Aucun boîtier reconnu' in note
    updated = setup.apply_discovery(settings, {'sdk': sdk, 'cameras': models, 'camera_source': source})
    assert updated.camera == 'webcam'


def test_apply_preserves_all_existing_preferences_and_ambiguous_choices():
    settings = Settings(camera='webcam', ai_provider='local', copies=4, auto_print=True,
                        style_prompts={'Portrait personnel': 'personnalisé'}, output_dir='D:/mes photos')
    before = copy.deepcopy(settings)
    value = setup.apply_discovery(settings, {'sdk': 'C:/sdk', 'cameras': ['Canon EOS 600D', 'Canon EOS R6'],
                                             'camera_source': 'edsdk', 'printers': ['DP-DS620']})
    assert value.camera == 'canon' and value.printer == 'DP-DS620' and value.printer_profile == 'dnp_ds620'
    assert value.setup_completed and value.copies == 4 and value.auto_print
    assert value.ai_provider == 'local' and value.style_prompts == settings.style_prompts and value.output_dir == settings.output_dir
    assert settings == before
    ambiguous = setup.apply_discovery(settings, {'sdk': 'C:/sdk', 'cameras': ['Canon', 'Canon'],
                                                 'camera_source': 'edsdk', 'printers': ['A', 'B']})
    assert ambiguous.camera == 'canon' and ambiguous.printer == settings.printer


def test_driver_download_is_verified_cached_and_rejects_changed_package(locations, monkeypatch):
    data = b'verified test package'
    monkeypatch.setattr(setup, 'DNP_PACKAGE_SHA256', hashlib.sha256(data).hexdigest())
    opened = []

    class Response(BytesIO):
        def geturl(self):
            return setup.DNP_PACKAGE_URL

    def opener(url, **kwargs):
        opened.append(url)
        return Response(data)

    monkeypatch.setattr(setup.request, 'urlopen', opener)
    path = setup.download_dnp()
    assert path.read_bytes() == data
    assert setup.download_dnp() == path and len(opened) == 1
    path.write_bytes(b'changed')
    monkeypatch.setattr(setup.request, 'urlopen', lambda *a, **k: Response(b'wrong download'))
    with pytest.raises(ValueError, match='diffère'):
        setup.download_dnp()
    assert not list(path.parent.glob('*.tmp'))


@pytest.mark.parametrize('code,expected,error', [(0, 'Installateur terminé', False), (1, 'Installateur terminé', False),
                                               (0x100, 'Installateur terminé', False), (0x40000001, 'Redémarrage', False),
                                               (0x80010000, 'erreur', True)])
def test_official_installer_exit_flags_and_paths_as_data(locations, monkeypatch, code, expected, error):
    package = locations / 'DNP.zip'
    with ZipFile(package, 'w') as z:
        z.writestr(setup.DNP_INSTALLER, b'fake executable, never run')
    monkeypatch.setattr(setup, 'DNP_PACKAGE_SHA256', setup.sha256_file(package))
    monkeypatch.setattr(setup.sys, 'platform', 'win32')
    calls = []

    def run(arguments, **kwargs):
        calls.append(arguments)
        assert arguments[-1].startswith('$ErrorActionPreference') and '-Verb RunAs' in arguments[-1]
        assert str(locations) not in arguments[-1]
        assert Path(kwargs['env']['MYSELFIEAI_DNP_INSTALLER']).name == 'dpinst64.exe'
        return SimpleNamespace(returncode=0, stdout='{"code":' + str(code) + '}')

    monkeypatch.setattr(setup.subprocess, 'run', run)
    if error:
        with pytest.raises(RuntimeError, match=expected):
            setup.install_dnp(package)
    else:
        assert expected in setup.install_dnp(package)
    assert len(calls) == 1


def test_dnp_refuses_unverified_executable_before_elevation(locations, monkeypatch):
    package = locations / 'wrong.zip'
    package.write_bytes(b'not official')
    monkeypatch.setattr(setup.sys, 'platform', 'win32')
    monkeypatch.setattr(setup.subprocess, 'run', lambda *a, **k: (_ for _ in ()).throw(AssertionError('No execution')))
    with pytest.raises(ValueError, match='vérifié'):
        setup.install_dnp(package)


@pytest.mark.parametrize('failure', ['denied', 'timeout'])
def test_installer_cancellation_never_becomes_a_success_or_retry(locations, monkeypatch, failure):
    package = locations / 'DNP.zip'
    with ZipFile(package, 'w') as z:
        z.writestr(setup.DNP_INSTALLER, b'fake executable, never run')
    monkeypatch.setattr(setup, 'DNP_PACKAGE_SHA256', setup.sha256_file(package))
    monkeypatch.setattr(setup.sys, 'platform', 'win32')
    calls = []

    def run(arguments, **kwargs):
        calls.append(True)
        if failure == 'timeout':
            raise subprocess.TimeoutExpired(arguments, kwargs['timeout'])
        return SimpleNamespace(returncode=1, stdout='')

    monkeypatch.setattr(setup.subprocess, 'run', run)
    with pytest.raises(RuntimeError):
        setup.install_dnp(package)
    assert len(calls) == 1
