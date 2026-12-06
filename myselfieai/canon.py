"""Canon EOS 550D : EDSDK officiel, JPEG et live view, sur le thread caméra.

Référence : EDSDK 13.20.11, chapitres 3.1, 6.2 et 6.3. Les DLL Canon
doivent être obtenues séparément ; aucune capture de substitution n'est produite.
"""
import ctypes as C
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
SAVE_TO, EVF_OUTPUT, EVF_MODE = 0x0B, 0x500, 0x501
OBJECT_ALL, REQUEST_TRANSFER = 0x200, 0x208
PRESS_SHUTTER, COMPLETELY, SHUTTER_OFF = 4, 3, 0
NOT_READY = 0xA102
_sdk_lock = threading.Lock()


class DeviceInfo(C.Structure):
    _fields_ = [('port', C.c_char * 256), ('description', C.c_char * 256),
                ('subtype', U32), ('reserved', U32)]


class DirectoryInfo(C.Structure):
    _fields_ = [('size', U64), ('is_folder', I32), ('group', U32), ('option', U32),
                ('filename', C.c_char * 256), ('format', U32), ('date_time', U32)]


class Capacity(C.Structure):
    _fields_ = [('clusters', I32), ('sector_size', I32), ('reset', I32)]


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
                'EdsSetCapacity': [REF, Capacity],
                'EdsSetObjectEventHandler': [REF, U32, REF, REF],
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
                function = getattr(self.dll, name)
                function.argtypes, function.restype = args, U32
            self.call('EdsInitializeSDK')
            self.initialized = True
        except Exception as error:
            self.close()
            if isinstance(error, (OSError, AttributeError)):
                raise RuntimeError('Chargement EDSDK impossible : vérifier les DLL dépendantes du même SDK, ses prérequis Microsoft et sa version Windows.') from None
            raise

    def call(self, name, *args):
        code = getattr(self.dll, name)(*args)
        if code:
            hints = {0x81: 'Boîtier occupé : fermer EOS Utility et dslrBooth.',
                     0x80: 'Canon déconnecté : vérifier USB et alimentation.',
                     0x8D01: 'Autofocus impossible : vérifier lumière, objectif et mise au point.'}
            raise RuntimeError(f'Canon {name} : 0x{code:08X}. ' + hints.get(code, 'Vérifier boîtier, mode photo et réglage JPEG.'))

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
    def __init__(self, settings, stop_event=None):
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self.sdk, self.camera = None, REF()
        self.session_open = False
        self.original_properties = {}
        self.photo, self.transfer_error = None, None
        self.capturing = False
        self.locked = _sdk_lock.acquire(blocking=False)
        if not self.locked:
            raise RuntimeError('Une connexion Canon est déjà active. Fermer le test caméra.')
        try:
            self.sdk = EdsSdk(sdk_folder(settings))
            self._select_550d()
            self.sdk.call('EdsOpenSession', self.camera)
            self.session_open = True
            self.handler = CALLBACK(self._on_object)
            self.sdk.call('EdsSetObjectEventHandler', self.camera, OBJECT_ALL, C.cast(self.handler, REF), None)
            for prop in (SAVE_TO, EVF_MODE, EVF_OUTPUT):
                self.original_properties[prop] = self._get_property(prop)
            self._set_property(SAVE_TO, 2)  # Enregistrer sur l'hôte.
            folder = settings.output_path()
            while not folder.exists():
                parent = folder.parent
                if parent == folder:
                    raise RuntimeError('Dossier photos inaccessible. Vérifier le disque ou le partage NAS avant de déclencher.')
                folder = parent
            free = shutil.disk_usage(folder).free
            self.sdk.call('EdsSetCapacity', self.camera, Capacity(min(free // 4096, 0x7FFFFFFF), 4096, 1))
            self._set_property(EVF_MODE, 1)
            self._set_property(EVF_OUTPUT, self.original_properties[EVF_OUTPUT] | 2)
            self.last_frame = monotonic()
        except Exception:
            self.close()
            raise

    def _select_550d(self):
        cameras = REF()
        try:
            self.sdk.call('EdsGetCameraList', C.byref(cameras))
            count = U32()
            self.sdk.call('EdsGetChildCount', cameras, C.byref(count))
            for index in range(count.value):
                camera, info = REF(), DeviceInfo()
                self.sdk.call('EdsGetChildAtIndex', cameras, index, C.byref(camera))
                try:
                    self.sdk.call('EdsGetDeviceInfo', camera, C.byref(info))
                    name = info.description.decode('utf-8', errors='replace')
                    if any(model in name.casefold() for model in ('550d', 'rebel t2i', 'kiss x4')):
                        if self.camera:
                            raise RuntimeError('Plusieurs Canon 550D détectés. Ne brancher qu’un boîtier pour ce prototype.')
                        self.camera, self.model_name = camera, name
                        camera = REF()
                finally:
                    self.sdk.release(camera)
            if not self.camera:
                raise RuntimeError('Canon EOS 550D non détecté. Vérifier USB, alimentation et fermer EOS Utility/dslrBooth.')
        finally:
            self.sdk.release(cameras)

    def _get_property(self, prop):
        value = U32()
        self.sdk.call('EdsGetPropertyData', self.camera, prop, 0, C.sizeof(value), C.byref(value))
        return value.value

    def _set_property(self, prop, value):
        value = U32(value)
        self.sdk.call('EdsSetPropertyData', self.camera, prop, 0, C.sizeof(value), C.byref(value))

    def _image(self, stream):
        size, pointer = U64(), REF()
        self.sdk.call('EdsGetLength', stream, C.byref(size))
        if not 0 < size.value <= 128 * 1024 * 1024:
            raise RuntimeError('Taille de l’image Canon invalide.')
        self.sdk.call('EdsGetPointer', stream, C.byref(pointer))
        if not pointer:
            raise RuntimeError('Image Canon vide.')
        return open_photo(C.string_at(pointer, size.value))

    def read(self):
        self.sdk.call('EdsGetEvent')
        stream, evf = REF(), REF()
        try:
            self.sdk.call('EdsCreateMemoryStream', 0, C.byref(stream))
            self.sdk.call('EdsCreateEvfImageRef', stream, C.byref(evf))
            code = self.sdk.dll.EdsDownloadEvfImage(self.camera, evf)
            if code == NOT_READY:
                if monotonic() - self.last_frame > 15:
                    raise RuntimeError('Live view Canon indisponible après 15 s. Vérifier le mode photo et fermer les autres logiciels caméra.')
                return None
            if code:
                raise RuntimeError(f'Aperçu Canon refusé : 0x{code:08X}. Vérifier USB et mode photo.')
            image = self._image(stream)
            self.last_frame = monotonic()
            return image
        finally:
            self.sdk.release(evf)
            self.sdk.release(stream)

    def _on_object(self, event, ref, context):
        stream = REF()
        try:
            if event == REQUEST_TRANSFER:
                info = DirectoryInfo()
                self.sdk.call('EdsGetDirectoryItemInfo', ref, C.byref(info))
                jpeg = bytes(info.filename).lower().endswith((b'.jpg', b'.jpeg'))
                if not self.capturing or self.photo is not None or not jpeg:
                    self.sdk.call('EdsDownloadCancel', ref)
                else:
                    if not 0 < info.size <= 128 * 1024 * 1024:
                        raise RuntimeError('Photo Canon trop volumineuse ou vide. Choisir JPEG sur le boîtier.')
                    self.sdk.call('EdsCreateMemoryStream', 0, C.byref(stream))
                    self.sdk.call('EdsDownload', ref, info.size, stream)
                    image = self._image(stream)
                    self.sdk.call('EdsDownloadComplete', ref)
                    self.photo = image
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

    def capture(self):
        if self.stop_event.is_set():
            raise RuntimeError('Capture Canon annulée avant déclenchement.')
        self.photo, self.transfer_error = None, None
        self.capturing = True
        deadline = monotonic() + 30
        try:
            try:
                self.sdk.call('EdsSendCommand', self.camera, PRESS_SHUTTER, COMPLETELY)
            finally:
                self.sdk.call('EdsSendCommand', self.camera, PRESS_SHUTTER, SHUTTER_OFF)
            while not self.stop_event.is_set():
                self.sdk.call('EdsGetEvent')
                if self.transfer_error:
                    raise self.transfer_error
                if self.photo is not None:
                    return self.photo
                if monotonic() >= deadline:
                    raise RuntimeError('Aucune photo JPEG Canon reçue après 30 s. Choisir JPEG, vérifier autofocus et câble USB. Aucun redéclenchement automatique.')
                self.stop_event.wait(0.02)
            raise RuntimeError('Capture Canon annulée.')
        finally:
            self.capturing = False

    def close(self):
        if self.sdk:
            try:
                if self.session_open:
                    for prop in (EVF_OUTPUT, EVF_MODE, SAVE_TO):
                        if prop in self.original_properties:
                            try:
                                self._set_property(prop, self.original_properties[prop])
                            except Exception:
                                logging.warning('Réglage Canon non restauré (boîtier déconnecté).')
                    try:
                        self.sdk.call('EdsSetObjectEventHandler', self.camera, OBJECT_ALL, None, None)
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
