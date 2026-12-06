"""Canon EOS : EDSDK officiel, JPEG et live view, sur le thread caméra.

Référence : EDSDK 13.20.11, chapitres 3.1, 6.2 et 6.3. Les DLL Canon
doivent être obtenues séparément ; aucune capture de substitution n'est produite.
"""
import ctypes as C
from contextlib import contextmanager
from dataclasses import dataclass
import logging
import os
from pathlib import Path
import shutil
import struct
import sys
import threading
from time import monotonic

from .config import data_dir
from .images import open_photo

U32, I32, U64, REF = C.c_uint32, C.c_int32, C.c_uint64, C.c_void_p
CALLBACK = getattr(C, 'WINFUNCTYPE', C.CFUNCTYPE)(U32, U32, REF, REF)
STATE_CALLBACK = getattr(C, 'WINFUNCTYPE', C.CFUNCTYPE)(U32, U32, U32, REF)
SAVE_TO, EVF_OUTPUT, EVF_MODE = 0x0B, 0x500, 0x501
EVF_PC, EVF_PC_SMALL = 0x02, 0x08
OBJECT_ALL, REQUEST_TRANSFER = 0x200, 0x208
STATE_ALL, STATE_SHUTDOWN, STATE_CAPTURE_ERROR = 0x300, 0x301, 0x305
TAKE_PICTURE = 0
PRESS_SHUTTER, COMPLETELY, SHUTTER_OFF = 4, 3, 0
COMPLETELY_WITHOUT_AF = 0x00010003
EXPOSURE = {'iso': 0x402, 'aperture': 0x405, 'speed': 0x406}
# Libellés des valeurs EDSDK, référence Canon §5.2.22, §5.2.25 et §5.2.26.
ISO = {0: 'Auto', 0x48: 100, 0x4B: 125, 0x4D: 160, 0x50: 200, 0x53: 250, 0x55: 320,
       0x58: 400, 0x5B: 500, 0x5D: 640, 0x60: 800, 0x63: 1000, 0x65: 1250,
       0x68: 1600, 0x6B: 2000, 0x6D: 2500, 0x70: 3200, 0x73: 4000, 0x75: 5000,
       0x78: 6400, 0x80: 12800}
APERTURES = {0x08: 1, 0x0B: 1.1, 0x0C: 1.2, 0x0D: 1.2, 0x10: 1.4, 0x13: 1.6,
             0x14: 1.8, 0x15: 1.8, 0x18: 2, 0x1B: 2.2, 0x1C: 2.5, 0x1D: 2.5, 0x20: 2.8,
             0x23: 3.2, 0x85: 3.4, 0x24: 3.5, 0x25: 3.5, 0x28: 4, 0x2B: 4.5, 0x2C: 4.5,
             0x2D: 5, 0x30: 5.6, 0x33: 6.3, 0x34: 6.7, 0x35: 7.1, 0x38: 8, 0x3B: 9,
             0x3C: 9.5, 0x3D: 10, 0x40: 11, 0x43: 13, 0x44: 13, 0x45: 14, 0x48: 16,
             0x4B: 18, 0x4C: 19, 0x4D: 20, 0x50: 22, 0x53: 25, 0x54: 27, 0x55: 29,
             0x58: 32, 0x5B: 36, 0x5C: 38, 0x5D: 40, 0x60: 45}
SECONDS = {0x10: 30, 0x13: 25, 0x14: 20, 0x15: 20, 0x18: 15, 0x1B: 13, 0x1C: 10, 0x1D: 10,
           0x20: 8, 0x23: 6, 0x24: 6, 0x25: 5, 0x28: 4, 0x2B: 3.2, 0x2C: 3, 0x2D: 2.5,
           0x30: 2, 0x33: 1.6, 0x34: 1.5, 0x35: 1.3, 0x38: 1, 0x3B: 0.8, 0x3C: 0.7,
           0x3D: 0.6, 0x40: 0.5, 0x43: 0.4, 0x44: 0.3, 0x45: 0.3}
FRACTIONS = {0x48: 4, 0x4B: 5, 0x4C: 6, 0x4D: 6, 0x50: 8, 0x53: 10, 0x54: 10, 0x55: 13,
             0x58: 15, 0x5B: 20, 0x5C: 20, 0x5D: 25, 0x60: 30, 0x63: 40, 0x64: 45,
             0x65: 50, 0x68: 60, 0x6B: 80, 0x6C: 90, 0x6D: 100, 0x70: 125, 0x73: 160,
             0x74: 180, 0x75: 200, 0x78: 250, 0x7B: 320, 0x7C: 350, 0x7D: 400,
             0x80: 500, 0x83: 640, 0x84: 750, 0x85: 800, 0x88: 1000, 0x8B: 1250,
             0x8C: 1500, 0x8D: 1600, 0x90: 2000, 0x93: 2500, 0x94: 3000, 0x95: 3200, 0x98: 4000}
NOT_READY = 0xA102
DEVICE_BUSY = 0x81
UNSUPPORTED = {0x01, 0x07, 0x2005}  # Unimplemented, Not supported, PTP OperationNotSupported.
PROPERTY_UNAVAILABLE = UNSUPPORTED | {0x50, 0x200A}
EVF_EXPORTS = ('EdsCreateEvfImageRef', 'EdsDownloadEvfImage')
_sdk_lock = threading.Lock()


class CanonDisconnected(RuntimeError):
    """Une nouvelle session peut être ouverte après le retour du boîtier."""


class CanonError(RuntimeError):
    def __init__(self, operation, code):
        self.code = code
        self.operation = operation
        hints = {DEVICE_BUSY: 'Boîtier occupé. Fermer EOS Utility et dslrBooth.',
                 0xC2: 'Ce boîtier ne communique pas avec cette version du SDK. Vérifier sa compatibilité chez Canon.',
                 0x8D01: 'Autofocus impossible. Vérifier lumière, objectif et mise au point.',
                 0x8D03: 'Relevage du miroir actif. Désactiver ce réglage sur le boîtier.',
                 0x8D05: 'Prise de vue silencieuse active. Désactiver le mode silencieux.',
                 0x8D06: 'Le boîtier demande une carte mémoire.'}
        if code in PROPERTY_UNAVAILABLE:
            hints[code] = 'Fonction indisponible sur ce boîtier, dans ce mode ou avec cette version du SDK.'
        super().__init__(f'Canon {operation} : 0x{code:08X}. ' +
                         hints.get(code, 'Vérifier boîtier, mode photo et réglage JPEG.'))


def check_result(operation, code):
    if code in {0x80, 0xC1, 0xC4}:  # Boîtier absent, port déconnecté ou erreur du bus USB.
        raise CanonDisconnected(f'Canon déconnecté pendant {operation} (0x{code:08X}). Vérifier USB et alimentation.')
    if code:
        raise CanonError(operation, code)


def exposure_label(name, code):
    if name == 'iso' and code in ISO:
        return str(ISO[code])
    if name == 'aperture' and code in APERTURES:
        return f'f/{APERTURES[code]}'
    if name == 'speed' and code in SECONDS:
        return f'{SECONDS[code]} s'
    if name == 'speed' and code in FRACTIONS:
        return f'1/{FRACTIONS[code]} s'
    return f'Canon 0x{code:X}'


class DeviceInfo(C.Structure):
    _fields_ = [('port', C.c_char * 256), ('description', C.c_char * 256),
                ('subtype', U32), ('reserved', U32)]


@dataclass(frozen=True)
class CanonDevice:
    model: str
    port: str

    @property
    def priority(self):
        name = self.model.casefold()
        if any(alias in name for alias in ('550d', 'rebel t2i', 'kiss x4')):
            return 0
        if any(alias in name for alias in ('600d', 'rebel t3i', 'kiss x5')):
            return 1
        return 2


@contextmanager
def camera_list(sdk):
    cameras, entries = REF(), []
    try:
        sdk.call('EdsGetCameraList', C.byref(cameras))
        count = U32()
        sdk.call('EdsGetChildCount', cameras, C.byref(count))
        for index in range(count.value):
            camera, info = REF(), DeviceInfo()
            sdk.call('EdsGetChildAtIndex', cameras, index, C.byref(camera))
            try:
                sdk.call('EdsGetDeviceInfo', camera, C.byref(info))
                model = info.description.decode('utf-8', errors='replace').strip()
                port = info.port.decode('utf-8', errors='replace').strip().casefold()
                entries.append((CanonDevice(model or 'Canon (modèle non communiqué)', port), camera))
            except Exception:
                sdk.release(camera)
                raise
        entries.sort(key=lambda entry: (entry[0].priority, entry[0].model.casefold(), entry[0].port))
        yield entries
    finally:
        for _, camera in entries:
            sdk.release(camera)
        sdk.release(cameras)


def detect_canon(folder):
    """Énumérer les modèles reconnus par ce SDK avant d'ouvrir une session."""
    if not _sdk_lock.acquire(blocking=False):
        raise RuntimeError('Une connexion Canon est déjà active. Fermer le test caméra.')
    try:
        sdk = EdsSdk(folder)
        try:
            with camera_list(sdk) as entries:
                return [device.model for device, _ in entries]
        finally:
            sdk.close()
    finally:
        _sdk_lock.release()


class DirectoryInfo(C.Structure):
    _fields_ = [('size', U64), ('is_folder', I32), ('group', U32), ('option', U32),
                ('filename', C.c_char * 256), ('format', U32), ('date_time', U32)]


class Capacity(C.Structure):
    _fields_ = [('clusters', I32), ('sector_size', I32), ('reset', I32)]


class PropertyDesc(C.Structure):
    _fields_ = [('form', I32), ('access', I32), ('count', I32), ('codes', I32 * 128)]


def sdk_folder(settings):
    value = settings.canon_sdk_dir or os.environ.get('MYSELFIEAI_CANON_SDK', '')
    from .hardware_setup import find_sdk
    found = find_sdk(settings)
    if found:
        return Path(found)
    if value:
        return Path(value).expanduser()
    return data_dir() / 'canon_sdk'


def check_dll_architecture(path):
    """Évite de tenter de charger une DLL x86 dans le Python x64 de la borne."""
    try:
        with Path(path).open('rb') as file:
            if file.read(2) != b'MZ':
                raise ValueError()
            file.seek(0x3C)
            offset = struct.unpack('<I', file.read(4))[0]
            file.seek(offset)
            if file.read(4) != b'PE\0\0':
                raise ValueError()
            machine = struct.unpack('<H', file.read(2))[0]
    except (OSError, ValueError, struct.error):
        raise RuntimeError('EDSDK.dll absente ou invalide. Choisir le dossier des DLL du SDK Canon officiel.') from None
    expected = 0x8664 if C.sizeof(REF) == 8 else 0x14C
    if machine != expected:
        raise RuntimeError(f'EDSDK : architecture incompatible. Utiliser les DLL Windows {C.sizeof(REF) * 8} bits avec ce Python.')


class EdsSdk:
    """Petite liaison ctypes : entiers de taille fixe et pointeurs natifs."""
    def __init__(self, folder):
        if sys.platform != 'win32':
            raise RuntimeError('Canon EDSDK nécessite Windows et ses DLL officielles. Aucun Canon simulé.')
        folder = Path(folder).resolve()
        check_dll_architecture(folder / 'EDSDK.dll')
        self.directory = os.add_dll_directory(str(folder))
        self.com_started = False
        self.initialized = False
        try:
            self.com = C.OleDLL('ole32')
            self.com.CoInitializeEx.argtypes = [REF, U32]
            self.com.CoInitializeEx.restype = C.c_int32
            self.com.CoUninitialize.argtypes = []
            self.com.CoUninitialize.restype = None
            hr = self.com.CoInitializeEx(None, 2)  # COM STA, sur le thread caméra.
            if hr < 0:
                raise RuntimeError(f'Initialisation COM Canon refusée : 0x{hr & 0xFFFFFFFF:08X}.')
            self.com_started = True
            self.dll = C.WinDLL(str(folder / 'EDSDK.dll'))
            signatures = {
                'EdsInitializeSDK': [], 'EdsTerminateSDK': [], 'EdsGetEvent': [],
                'EdsGetCameraList': [C.POINTER(REF)],
                'EdsGetChildCount': [REF, C.POINTER(U32)],
                'EdsGetChildAtIndex': [REF, I32, C.POINTER(REF)],
                'EdsGetDeviceInfo': [REF, C.POINTER(DeviceInfo)],
                'EdsOpenSession': [REF], 'EdsCloseSession': [REF], 'EdsRelease': [REF],
                'EdsGetPropertyData': [REF, U32, I32, U32, REF],
                'EdsSetPropertyData': [REF, U32, I32, U32, REF],
                'EdsGetPropertyDesc': [REF, U32, C.POINTER(PropertyDesc)],
                'EdsSetCapacity': [REF, Capacity],
                'EdsSetObjectEventHandler': [REF, U32, REF, REF],
                'EdsSetCameraStateEventHandler': [REF, U32, REF, REF],
                'EdsCreateMemoryStream': [U64, C.POINTER(REF)],
                'EdsCreateEvfImageRef': [REF, C.POINTER(REF)],
                'EdsDownloadEvfImage': [REF, REF],
                'EdsGetPointer': [REF, C.POINTER(REF)],
                'EdsGetLength': [REF, C.POINTER(U64)],
                'EdsSendCommand': [REF, U32, I32],
                'EdsGetDirectoryItemInfo': [REF, C.POINTER(DirectoryInfo)],
                'EdsDownload': [REF, U64, REF],
                'EdsDownloadComplete': [REF], 'EdsDownloadCancel': [REF],
            }
            for name, args in signatures.items():
                function = getattr(self.dll, name, None)
                if function is None:
                    if name in (*EVF_EXPORTS, 'EdsSetCameraStateEventHandler', 'EdsGetPropertyDesc'):
                        continue
                    raise RuntimeError(f'SDK Canon incompatible ({folder}). Fonction EDSDK absente : {name}.')
                function.argtypes, function.restype = args, U32
            self.call('EdsInitializeSDK')
            self.initialized = True
        except Exception as error:
            self.close()
            if isinstance(error, OSError):
                raise RuntimeError(f'Chargement EDSDK impossible ({folder}) : {error}. '
                                   'Vérifier les DLL du même SDK et ses prérequis Microsoft.') from error
            raise

    def call(self, name, *args):
        check_result(name, getattr(self.dll, name)(*args))

    def release(self, ref):
        if ref:
            self.dll.EdsRelease(ref)  # Renvoie un compte de références, pas EdsError.

    def close(self):
        try:
            if self.initialized:
                self.dll.EdsTerminateSDK()
                self.initialized = False
        finally:
            try:
                if self.com_started:
                    self.com.CoUninitialize()
                    self.com_started = False
            finally:
                self.directory.close()


class CanonCamera:
    flash_settle_seconds = 0.2

    def __init__(self, settings, stop_event=None, preferred_device=None):
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self.sdk, self.camera = None, REF()
        self.session_open = False
        self.original_properties = {}
        self.photo, self.transfer_error = None, None
        self.jpeg = None
        self.capturing = False
        self.disconnected = False
        self.state_handler = None
        self.live_view = False
        self.preview_note = 'Aperçu désactivé'
        self.wired_flash = settings.canon_wired_flash
        self.next_health_check = 0
        self.shutter_command = COMPLETELY if settings.canon_autofocus else COMPLETELY_WITHOUT_AF
        self.locked = _sdk_lock.acquire(blocking=False)
        if not self.locked:
            raise RuntimeError('Une connexion Canon est déjà active. Fermer le test caméra.')
        try:
            self.sdk = EdsSdk(sdk_folder(settings))
            self._select_camera(preferred_device)
            self.sdk.call('EdsOpenSession', self.camera)
            self.session_open = True
            self.handler = CALLBACK(self._on_object)
            self.sdk.call('EdsSetObjectEventHandler', self.camera, OBJECT_ALL, C.cast(self.handler, REF), None)
            if hasattr(self.sdk.dll, 'EdsSetCameraStateEventHandler'):
                handler = STATE_CALLBACK(self._on_state)
                try:
                    self.sdk.call('EdsSetCameraStateEventHandler', self.camera, STATE_ALL, C.cast(handler, REF), None)
                except CanonError as error:
                    if error.code not in UNSUPPORTED:
                        raise
                else:
                    self.state_handler = handler
            try:
                self.original_properties[SAVE_TO] = self._get_property(SAVE_TO)
                self._set_property(SAVE_TO, 2)  # Enregistrer le JPEG sur l'hôte.
            except CanonError as error:
                if error.code in PROPERTY_UNAVAILABLE:
                    raise RuntimeError(f'{self.model_name} détecté. Transfert vers le PC indisponible. {error}') from error
                raise
            folder = settings.output_path()
            while not folder.exists():
                parent = folder.parent
                if parent == folder:
                    raise RuntimeError('Dossier photos inaccessible. Vérifier le disque ou le partage NAS avant de déclencher.')
                folder = parent
            free = shutil.disk_usage(folder).free
            self.sdk.call('EdsSetCapacity', self.camera, Capacity(min(free // 4096, 0x7FFFFFFF), 4096, 1))
            for name, code in settings.canon_exposure.items():
                if code not in self.exposure_codes(name):
                    raise RuntimeError(f'Réglage Canon {name} indisponible dans le mode photo actuel.')
                prop = EXPOSURE[name]
                self.original_properties[prop] = self._get_property(prop)
                self._set_property(prop, code)
            if settings.canon_live_view:
                self._start_live_view()
            self.last_frame = monotonic()
        except Exception:
            self.close()
            raise

    def _select_camera(self, preferred):
        with camera_list(self.sdk) as entries:
            if preferred is not None:
                matches = [entry for entry in entries if entry[0] == preferred]
                if len(matches) != 1:
                    raise CanonDisconnected(f'{preferred.model} indisponible. Rebrancher le boîtier sur le même port.')
                selected = matches[0]
            elif entries:
                selected = entries[0]
            else:
                raise CanonDisconnected('Aucun Canon reconnu par EDSDK. Vérifier USB, alimentation, version du SDK et fermer EOS Utility/dslrBooth.')
            self.device, self.camera = selected
            self.model_name = self.device.model
            entries.remove(selected)  # La session devient propriétaire de cette référence.

    def _start_live_view(self):
        if not all(hasattr(self.sdk.dll, name) for name in EVF_EXPORTS):
            self.preview_note = 'Aperçu indisponible avec ce SDK Canon'
            return
        try:
            mode = self._get_property(EVF_MODE)
            output = self._get_property(EVF_OUTPUT)
            if not mode:
                self._set_property(EVF_MODE, 1)
                self.original_properties[EVF_MODE] = mode
            self._set_property(EVF_OUTPUT, output | EVF_PC)
            self.original_properties[EVF_OUTPUT] = output
        except CanonError as error:
            if error.code not in PROPERTY_UNAVAILABLE:
                raise
            if EVF_MODE in self.original_properties:
                self._set_property(EVF_MODE, self.original_properties[EVF_MODE])
            self.preview_note = f'Aperçu indisponible. {error}'
        else:
            self.original_properties.setdefault(EVF_MODE, mode)
            self.live_view = True
            self.preview_note = 'Aperçu en direct'

    def _get_property(self, prop):
        value = U32()
        self.sdk.call('EdsGetPropertyData', self.camera, prop, 0, C.sizeof(value), C.byref(value))
        return value.value

    def _set_property(self, prop, value):
        value = U32(value)
        self.sdk.call('EdsSetPropertyData', self.camera, prop, 0, C.sizeof(value), C.byref(value))

    def exposure_codes(self, name):
        if not hasattr(self.sdk.dll, 'EdsGetPropertyDesc'):
            return ()
        desc = PropertyDesc()
        try:
            self.sdk.call('EdsGetPropertyDesc', self.camera, EXPOSURE[name], C.byref(desc))
        except CanonError:
            return ()
        if not 0 <= desc.count <= len(desc.codes):
            raise RuntimeError('Liste de réglages Canon invalide.')
        return tuple(dict.fromkeys(code & 0xFFFFFFFF for code in desc.codes[:desc.count] if code != -1))

    def _stream_bytes(self, stream):
        size, pointer = U64(), REF()
        self.sdk.call('EdsGetLength', stream, C.byref(size))
        if not 0 < size.value <= 128 * 1024 * 1024:
            raise RuntimeError('Taille de l’image Canon invalide.')
        self.sdk.call('EdsGetPointer', stream, C.byref(pointer))
        if not pointer:
            raise RuntimeError('Image Canon vide.')
        return C.string_at(pointer, size.value)

    def _poll_events(self):
        self.sdk.call('EdsGetEvent')
        if self.disconnected:
            raise CanonDisconnected(f'{self.model_name} déconnecté. Vérifier USB et alimentation.')

    def read(self):
        self._poll_events()
        if not self.live_view:
            # Vérifie aussi la liaison quand aucun flux EVF ne circule.
            if monotonic() >= self.next_health_check:
                try:
                    self._get_property(SAVE_TO)
                except CanonError as error:
                    if error.code != DEVICE_BUSY:
                        raise
                self.next_health_check = monotonic() + 1
            return None
        stream, evf = REF(), REF()
        try:
            self.sdk.call('EdsCreateMemoryStream', 0, C.byref(stream))
            self.sdk.call('EdsCreateEvfImageRef', stream, C.byref(evf))
            code = self.sdk.dll.EdsDownloadEvfImage(self.camera, evf)
            if code in {NOT_READY, DEVICE_BUSY}:
                if monotonic() - self.last_frame > 15:
                    self._disable_live_view('Aperçu indisponible après 15 s. Vérifier le mode photo et les autres logiciels caméra.')
                return None
            if code in PROPERTY_UNAVAILABLE:
                self._disable_live_view(f'Aperçu indisponible. {CanonError("EdsDownloadEvfImage", code)}')
                return None
            check_result('EdsDownloadEvfImage', code)
            image = open_photo(self._stream_bytes(stream))
            self.last_frame = monotonic()
            return image
        finally:
            self.sdk.release(evf)
            self.sdk.release(stream)

    def _disable_live_view(self, note):
        # Laisser le boîtier hors Live View avant d'autoriser la prise de vue.
        self.pause_live_view()
        self.live_view = False
        self.preview_note = note

    def _on_state(self, event, parameter, context):
        if event == STATE_SHUTDOWN:
            self.disconnected = True
        elif event == STATE_CAPTURE_ERROR and self.capturing:
            try:
                check_result('événement de capture', parameter)
            except (CanonError, CanonDisconnected) as error:
                self.transfer_error = error
            else:
                self.transfer_error = RuntimeError(f'{self.model_name} a signalé un échec du déclenchement.')
        return 0

    def _on_object(self, event, ref, context):
        stream = REF()
        try:
            if event == REQUEST_TRANSFER:
                info = DirectoryInfo()
                self.sdk.call('EdsGetDirectoryItemInfo', ref, C.byref(info))
                jpeg = bytes(info.filename).lower().endswith((b'.jpg', b'.jpeg'))
                if not self.capturing or self.photo is not None or not jpeg:
                    if self.capturing and self.photo is None and not jpeg:
                        self.non_jpeg = bytes(info.filename).decode('utf-8', errors='replace')
                    self.sdk.call('EdsDownloadCancel', ref)
                else:
                    if not 0 < info.size <= 128 * 1024 * 1024:
                        raise RuntimeError('Photo Canon trop volumineuse ou vide. Choisir JPEG sur le boîtier.')
                    self.sdk.call('EdsCreateMemoryStream', 0, C.byref(stream))
                    self.sdk.call('EdsDownload', ref, info.size, stream)
                    jpeg_data = self._stream_bytes(stream)
                    if not jpeg_data.startswith(b'\xff\xd8'):
                        raise RuntimeError('Le boîtier a envoyé un fichier illisible en JPEG. Vérifier la qualité d’image sur le Canon.')
                    image = open_photo(jpeg_data)
                    self.sdk.call('EdsDownloadComplete', ref)
                    self.jpeg, self.photo = jpeg_data, image
        except Exception as error:
            self.transfer_error = error  # Une exception ne doit pas traverser un callback C.
            if event == REQUEST_TRANSFER:
                try:
                    self.sdk.call('EdsDownloadCancel', ref)
                except Exception:
                    pass
        finally:
            self.sdk.release(stream)
            self.sdk.release(ref)
        return 0

    def pause_live_view(self):
        deadline = monotonic() + 2
        while not self.stop_event.is_set():
            try:
                self._poll_events()
                output = self._get_property(EVF_OUTPUT)
                pc_active = bool(output & (EVF_PC | EVF_PC_SMALL))
                if pc_active:
                    self._set_property(EVF_OUTPUT, output & ~(EVF_PC | EVF_PC_SMALL))
                if self._get_property(EVF_MODE) != 0:
                    self._set_property(EVF_MODE, 0)
                elif not pc_active:
                    # Laisser le boîtier terminer la bascule mécanique avant le déclenchement.
                    if not self.stop_event.wait(self.flash_settle_seconds):
                        return
                    break
            except CanonError as error:
                if error.code != DEVICE_BUSY:
                    raise
            if monotonic() >= deadline:
                raise RuntimeError('Le Live View Canon ne s’est pas arrêté à temps. Vérifier le mode photo avant de déclencher.')
            self.stop_event.wait(0.02)
        raise RuntimeError('Capture Canon annulée avant déclenchement.')

    def _trigger(self):
        try:
            self.sdk.call('EdsSendCommand', self.camera, PRESS_SHUTTER, self.shutter_command)
        except CanonError as error:
            if error.code in UNSUPPORTED:
                if self.shutter_command == COMPLETELY_WITHOUT_AF:
                    raise RuntimeError(f'{self.model_name} ne prend pas en charge le déclenchement sans autofocus '
                                       f'avec ce SDK. Autoriser l’autofocus dans Caméra. {error}') from error
                # La commande a été explicitement refusée avant le déclenchement.
                self.sdk.call('EdsSendCommand', self.camera, TAKE_PICTURE, 0)
                return
            self._release_shutter_after_error()
            raise
        except Exception:
            self._release_shutter_after_error()
            raise
        self.sdk.call('EdsSendCommand', self.camera, PRESS_SHUTTER, SHUTTER_OFF)

    def _release_shutter_after_error(self):
        try:
            self.sdk.call('EdsSendCommand', self.camera, PRESS_SHUTTER, SHUTTER_OFF)
        except Exception:
            logging.warning('Impossible de relâcher le déclencheur Canon.')

    def capture(self):
        if self.stop_event.is_set():
            raise RuntimeError('Capture Canon annulée avant déclenchement.')
        self.photo, self.jpeg, self.transfer_error = None, None, None
        self.non_jpeg = ''
        preview_output = None
        try:
            if self.live_view and self.wired_flash:
                preview_output = self.original_properties[EVF_OUTPUT] | EVF_PC
                self.pause_live_view()
            if self.stop_event.is_set():
                raise RuntimeError('Capture Canon annulée avant déclenchement.')
            self.capturing = True
            deadline = monotonic() + 30
            self._trigger()
            while True:
                try:
                    self._poll_events()
                except CanonDisconnected:
                    if self.photo is None:
                        raise
                if self.photo is not None:
                    return self.photo
                if self.transfer_error:
                    raise self.transfer_error
                if self.stop_event.is_set():
                    raise RuntimeError('Capture Canon annulée.')
                if monotonic() >= deadline:
                    received = f'Fichier reçu : {self.non_jpeg}. ' if self.non_jpeg else ''
                    raise RuntimeError(f'{self.model_name} : aucune photo JPEG reçue après 30 s. '
                                       f'{received}Choisir JPEG sur le boîtier et vérifier le câble USB.')
                self.stop_event.wait(0.02)
        finally:
            self.capturing = False
            if preview_output is not None and not (self.stop_event.is_set() or self.disconnected):
                try:
                    self._set_property(EVF_MODE, 1)
                    self._set_property(EVF_OUTPUT, preview_output)
                    self.last_frame = monotonic()
                except Exception:
                    # Le JPEG déjà reçu reste disponible même si la reprise de l’aperçu échoue.
                    logging.warning('Impossible de reprendre le Live View après la capture au flash.')

    def close(self):
        if self.sdk:
            try:
                if self.session_open:
                    for prop, value in reversed(tuple(self.original_properties.items())):
                        try:
                            self._set_property(prop, value)
                        except Exception:
                            logging.warning('Réglage Canon non restauré (boîtier déconnecté).')
                    try:
                        self.sdk.call('EdsSetObjectEventHandler', self.camera, OBJECT_ALL, None, None)
                    except Exception:
                        logging.warning('Désinscription du rappel Canon incomplète.')
                    if self.state_handler is not None:
                        try:
                            self.sdk.call('EdsSetCameraStateEventHandler', self.camera, STATE_ALL, None, None)
                        except Exception:
                            logging.warning('Désinscription des événements Canon incomplète.')
                    try:
                        self.sdk.call('EdsCloseSession', self.camera)
                    except Exception:
                        logging.warning('Fermeture de session Canon incomplète.')
                self.sdk.release(self.camera)
            finally:
                try:
                    self.sdk.close()
                finally:
                    self.sdk = None
                    self.camera = REF()
                    self.session_open = False
                    if self.locked:
                        _sdk_lock.release()
                        self.locked = False
        if self.locked:
            _sdk_lock.release()
            self.locked = False
