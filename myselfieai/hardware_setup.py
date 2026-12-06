"""Préparation locale du matériel ; aucune photo, impression ou requête IA."""
from collections import deque
import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from itertools import islice
from urllib import request
from uuid import uuid4
from zipfile import ZipFile, BadZipFile

from .canon import check_dll_architecture, detect_canon
from .config import data_dir, get_api_key
from .local_ai import local_ready, project_root
from .printing import is_ds620, photo_page
from . import platforms


DNP_PACKAGE_URL = ('https://dnp-newprod-wp-content.cellar-c2.services.clever-cloud.com/'
                   'uploads/2025/08/Win_11_DP-DS620_Driver-1-3.zip')
# Empreinte du paquet reçu depuis le lien officiel DNP, vérifié le 05/12/2026.
DNP_PACKAGE_SHA256 = '414f663aede353928e14c898aaacf4157aae7cfd02bdda42639d3a2480779c06'
DNP_INSTALLER = 'DP-DS620_Driver/11/DriverPackage/dpinst64.exe'


def sha256_file(path):
    with Path(path).open('rb') as file:
        return hashlib.file_digest(file, 'sha256').hexdigest()


def verified_driver(path):
    return Path(path).stat().st_size <= 64 * 1024 * 1024 and sha256_file(path) == DNP_PACKAGE_SHA256


def bounded_files(root, depth=5, limit=1200):
    """Recherche bornée, sans parcourir le disque entier ou suivre les liens."""
    root = Path(root)
    pending = deque([(root, 0)])
    visited = 0
    while pending and visited < limit:
        folder, level = pending.popleft()
        try:
            with os.scandir(folder) as entries:
                for entry in entries:
                    visited += 1
                    if visited > limit:
                        return
                    if entry.is_symlink():
                        continue
                    if entry.is_file(follow_symlinks=False):
                        yield Path(entry.path)
                    elif level < depth and entry.is_dir(follow_symlinks=False) and entry.name not in {
                            '.git', '.venv', '.venv-local', 'modele', '__pycache__', 'node_modules'}:
                        pending.append((Path(entry.path), level + 1))
        except OSError:
            continue


def sdk_candidates(root):
    found = []
    for path in bounded_files(root):
        if path.name.casefold() == 'edsdk.dll':
            try:
                if path.stat().st_size > 128 * 1024 * 1024:
                    continue
                check_dll_architecture(path)
            except (OSError, RuntimeError):
                continue
            found.append(path)
    return found


def find_sdk(settings):
    roots = [Path(value).expanduser() for value in (
        settings.canon_sdk_dir, os.environ.get('MYSELFIEAI_CANON_SDK', '')) if value]
    # Standard distribution folder, including the folder beside a frozen EXE.
    if getattr(sys, 'frozen', False):
        roots.append(Path(sys.executable).resolve().parent / 'sdk' / 'canon')
    project = project_root()
    roots.extend([project / 'sdk' / 'canon', data_dir() / 'canon_sdk', project / 'canon_sdk'])
    for root in dict.fromkeys(roots):
        folder = sdk_in(root)
        if folder:
            return folder
    try:
        for root in islice((Path.home() / 'Downloads').iterdir(), 200):
            if (not root.is_symlink() and root.is_dir()
                    and any(token in root.name.casefold() for token in ('edsdk', 'canon'))):
                folder = sdk_in(root)
                if folder:
                    return folder
    except OSError:
        pass
    return ''


def sdk_in(root):
    try:
        candidates = sdk_candidates(root)
        # Un paquet ambigu doit être précisé par l'opérateur.
        if candidates and (len(candidates) == 1 or len({sha256_file(path) for path in candidates}) == 1):
            return str(candidates[0].parent)
    except OSError:
        pass
    return ''


def extract_package(source, destination):
    """ZIP borné et sans traversée de chemins (y compris les chemins Windows)."""
    destination = Path(destination).resolve()
    try:
        with ZipFile(source) as archive:
            entries = archive.infolist()
            if len(entries) > 4000 or sum(item.file_size for item in entries) > 350 * 1024 * 1024:
                raise ValueError('Paquet trop volumineux.')
            for item in entries:
                name = item.filename.replace('\\', '/')
                path = PurePosixPath(name)
                if (path.is_absolute() or PureWindowsPath(name).drive or '..' in path.parts
                        or ':' in name or stat.S_ISLNK(item.external_attr >> 16)
                        or item.flag_bits & 1 or item.file_size > 128 * 1024 * 1024):
                    raise ValueError('Le ZIP contient un chemin ou un fichier non pris en charge.')
                target = destination.joinpath(*path.parts)
                if not target.resolve().is_relative_to(destination):
                    raise ValueError('Chemin ZIP invalide.')
                if item.is_dir():
                    target.mkdir(parents=True, exist_ok=True)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(item) as incoming, target.open('wb') as output:
                        shutil.copyfileobj(incoming, output)
    except (BadZipFile, RuntimeError) as error:
        raise ValueError('Archive ZIP illisible ou protégée.') from error


def import_canon_sdk(source):
    """Importer le paquet reçu de Canon, en conservant les installations existantes."""
    source = Path(source)
    with tempfile.TemporaryDirectory(prefix='myselfieai_sdk_') as temporary:
        if source.is_file() and source.suffix.casefold() == '.zip':
            extract_package(source, temporary)
            root = Path(temporary)
        elif source.is_dir():
            root = source
        else:
            raise ValueError('Choisir le ZIP officiel Canon ou son dossier extrait.')
        candidates = sdk_candidates(root)
        if not candidates:
            raise ValueError('Aucune EDSDK.dll compatible trouvée. Choisir le SDK Windows x64, pas macOS ou x86.')
        if len({sha256_file(path) for path in candidates}) != 1:
            raise ValueError('Plusieurs versions du SDK : sélectionner un dossier plus précis.')
        folder = candidates[0].parent
        files = [path for path in folder.iterdir() if path.is_file() and not path.is_symlink()
                 and path.suffix.casefold() == '.dll']
        if sum(path.stat().st_size for path in files) > 256 * 1024 * 1024:
            raise ValueError('Dossier DLL trop volumineux.')
        target = data_dir() / 'canon_sdk' / ('import_' + uuid4().hex)
        target.mkdir(parents=True)
        try:
            for path in files:
                name = 'EDSDK.dll' if path.name.casefold() == 'edsdk.dll' else path.name
                shutil.copy2(path, target / name)
            check_dll_architecture(target / 'EDSDK.dll')
        except Exception:
            shutil.rmtree(target)
            raise
        return str(target)


def canon_usb_devices():
    if sys.platform != 'win32':
        return [], 'Détection USB disponible sur Windows.'
    script = r"""$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
@(Get-PnpDevice -PresentOnly | Where-Object {
    $_.InstanceId -like 'USB\VID_04A9*' -and $_.FriendlyName -match '\bEOS\b'
} | Select-Object FriendlyName, Status) | ConvertTo-Json -Compress
"""
    try:
        process = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                                 capture_output=True, text=True, encoding='utf-8', errors='replace',
                                 timeout=12, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if not process.returncode:
            devices = json.loads(process.stdout or '[]') or []
            devices = [devices] if isinstance(devices, dict) else devices
            if not isinstance(devices, list):
                raise ValueError()
            names = [str(item.get('FriendlyName', '')) for item in devices
                     if isinstance(item, dict) and item.get('Status') == 'OK' and item.get('FriendlyName')]
            return sorted(names), ''
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    try:
        process = subprocess.run(['pnputil.exe', '/enum-devices', '/connected', '/bus', 'USB'],
                                 capture_output=True, encoding='oem', errors='replace', timeout=6,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        if not process.returncode:
            names = []
            for block in re.split(r'\n[ \t]*\n', process.stdout):
                values = [line.partition(':')[2].strip() for line in block.splitlines() if ':' in line]
                if (len(values) >= 2 and values[0].upper().startswith('USB\\VID_04A9')
                        and re.search(r'\bEOS\b', values[1], re.I)):
                    names.append(values[1])
            return sorted(names), 'Présence USB vérifiée avec PnPUtil. Tester la session et le pilote Canon.'
    except (OSError, LookupError, subprocess.TimeoutExpired):
        pass
    return [], 'Détection USB indisponible. Utiliser Tester le Canon.'


def discover_canon(settings):
    if platforms.is_linux():
        from .platforms.linux.camera import detect_canon as detect_gphoto
        try:
            models = detect_gphoto()
        except RuntimeError as error:
            return '', [], '', str(error)
        note = '' if models else 'Aucun Canon reconnu par libgphoto2. Vérifier USB, alimentation et permissions.'
        return '', models, 'gphoto2', note
    sdk = find_sdk(settings)
    if sdk:
        try:
            models = detect_canon(sdk)
        except RuntimeError as error:
            note = str(error)
        else:
            if models:
                return sdk, models, 'edsdk', ''
            note = 'Aucun boîtier reconnu par ce SDK. Vérifier sa compatibilité, l’USB et EOS Utility.'
    else:
        note = 'SDK Canon compatible introuvable. Installer les DLL officielles Windows de l’architecture de MySelfieAI.'
    cameras, usb_note = canon_usb_devices()
    return sdk, cameras, 'usb' if cameras else '', ' '.join(filter(None, (note, usb_note)))


def discover(settings):
    from PySide6.QtPrintSupport import QPrinterInfo
    sdk, cameras, camera_source, camera_note = discover_canon(settings)
    printers, printer_errors = [], []
    for info in QPrinterInfo.availablePrinters():
        if is_ds620(info):
            try:
                photo_page(info.supportedPageSizes(), True)
                printers.append(info.printerName())
            except RuntimeError:
                printer_errors.append(info.printerName())
    if settings.ai_provider == 'local':
        if platforms.is_linux():
            ai = 'IA locale indisponible sur Linux · choisir OpenAI dans Paramètres IA'
        else:
            ai = 'Local installé · vitesse à mesurer' if local_ready() else 'Local : moteur à installer'
    elif settings.ai_provider == 'openai':
        ai = 'Clé OpenAI disponible · appel réel à tester' if get_api_key('openai') else 'OpenAI : clé à renseigner dans Paramètres IA'
    else:
        ai = 'Démo IA active · choisir OpenAI ou Local dans Paramètres IA'
    return {'sdk': sdk, 'cameras': cameras, 'camera_source': camera_source, 'camera_note': camera_note,
            'printers': sorted(set(printers)), 'printer_errors': printer_errors, 'ai': ai}


def apply_discovery(settings, report):
    value = copy.deepcopy(settings)
    if report.get('sdk'):
        value.canon_sdk_dir = report['sdk']
    if report.get('camera_source') in {'edsdk', 'gphoto2'} and report.get('cameras'):
        value.camera = 'canon'
    printers = report.get('printers', [])
    if len(printers) == 1 and value.paper_format != 'strip_cut':
        value.printer, value.printer_profile = printers[0], 'dnp_ds620'
    # Préserver copies, impression auto, styles, IA et dossiers déjà configurés.
    value.setup_completed = True
    value.validate()
    return value


def download_dnp(progress=lambda text: None):
    folder = data_dir() / 'drivers'
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / 'DS620-Windows11.zip'
    if target.exists() and verified_driver(target):
        return target
    temporary = folder / ('download_' + uuid4().hex + '.tmp')
    try:
        progress('Téléchargement du pilote officiel DNP…')
        with request.urlopen(DNP_PACKAGE_URL, timeout=30) as response, temporary.open('wb') as output:
            if response.geturl() != DNP_PACKAGE_URL:
                raise ValueError('Le lien DNP a changé. Utiliser le site officiel.')
            size = 0
            while chunk := response.read(1024 * 1024):
                size += len(chunk)
                if size > 64 * 1024 * 1024:
                    raise ValueError('Paquet DNP trop volumineux.')
                output.write(chunk)
                progress(f'Téléchargement DNP : {size // (1024 * 1024)} Mo')
        if not verified_driver(temporary):
            raise ValueError('Le paquet DNP diffère de la version vérifiée. Ouvrir le site DNP ou mettre le logiciel à jour.')
        temporary.replace(target)
        return target
    finally:
        temporary.unlink(missing_ok=True)


def install_dnp(package=None, progress=lambda text: None):
    if sys.platform != 'win32':
        raise RuntimeError('Installation du pilote disponible sur Windows uniquement.')
    package = Path(package) if package else download_dnp(progress)
    if not verified_driver(package):
        raise ValueError('Choisir le paquet DS620 Windows 11 officiel vérifié par cette version.')
    folder = data_dir() / 'drivers' / ('installation_' + uuid4().hex)
    folder.mkdir(parents=True)
    extract_package(package, folder)
    installer = folder / DNP_INSTALLER
    if not installer.is_file():
        raise ValueError('Installateur DNP absent du paquet.')
    progress('Confirmer la demande Windows, puis terminer l’installateur DNP.')
    environment = os.environ.copy()
    environment['MYSELFIEAI_DNP_INSTALLER'] = str(installer)
    script = r"""$ErrorActionPreference = 'Stop'
try {
  $p = Start-Process -FilePath $env:MYSELFIEAI_DNP_INSTALLER -WorkingDirectory (Split-Path -LiteralPath $env:MYSELFIEAI_DNP_INSTALLER) -Verb RunAs -Wait -PassThru
  @{code = $p.ExitCode} | ConvertTo-Json -Compress
} catch { exit 1 }
"""
    try:
        process = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command', script],
                                 env=environment, capture_output=True, text=True, timeout=1200,
                                 creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except subprocess.TimeoutExpired:
        raise RuntimeError('Installateur toujours à vérifier dans Windows. Terminer son assistant, puis relancer la détection.') from None
    if process.returncode:
        raise RuntimeError('Installation non confirmée : autorisation Windows annulée ou installateur indisponible.')
    try:
        code = int(json.loads(process.stdout)['code']) & 0xFFFFFFFF
    except (ValueError, KeyError, TypeError):
        raise RuntimeError('Résultat de l’installateur non reçu. Vérifier Windows puis rechercher la DS620.') from None
    if code & 0x80000000:
        raise RuntimeError(f'Le pilote signale une erreur (0x{code:08X}). Vérifier l’installateur et les paramètres Windows.')
    if code & 0x40000000:
        return 'Redémarrage Windows demandé par le pilote. Rechercher ensuite la DS620.'
    return 'Installateur terminé. Brancher la DS620, puis Rechercher le matériel ; la sortie papier reste à tester.'
