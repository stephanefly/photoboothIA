"""Session libgphoto2 persistante, utilisée exclusivement par le thread caméra."""

from dataclasses import dataclass
from importlib.util import find_spec
import logging
import threading
from time import monotonic

from ...images import open_photo
from .. import CanonDisconnected

_LOCK = threading.Lock()
_MAX_JPEG = 128 * 1024 * 1024


@dataclass(frozen=True)
class Device:
    model: str
    port: str


def available():
    return find_spec('gphoto2') is not None


def library():
    try:
        import gphoto2
    except ImportError as error:
        raise RuntimeError('libgphoto2 indisponible. Installer le paquet Ubuntu python3-gphoto2.') from error
    return gphoto2


def devices(gp):
    # L’API de fonction existe aussi dans la liaison Python 1.9 fournie par Ubuntu 24.04.
    detected = gp.check_result(gp.gp_camera_autodetect())
    found = [Device(model, port) for model, port in detected
             if model.casefold().startswith('canon ') and port.startswith('usb:')]

    def priority(device):
        name = device.model.casefold()
        scores = (('550d', 'rebel t2i', 'kiss x4'), ('600d', 'rebel t3i', 'kiss x5'))
        return next((i for i, aliases in enumerate(scores) if any(alias in name for alias in aliases)), 2)

    return sorted(found, key=lambda device: (priority(device), device.model, device.port))


def detect_canon():
    if not _LOCK.acquire(blocking=False):
        raise RuntimeError('Une connexion Canon est déjà active.')
    try:
        gp = library()
        try:
            return [device.model for device in devices(gp)]
        except gp.GPhoto2Error as error:
            raise RuntimeError(f'Détection libgphoto2 impossible ({error.code}) · {error}') from error
    finally:
        _LOCK.release()


class CanonCamera:
    def __init__(self, settings, stop_event=None, preferred_device=None):
        self.gp = library()
        self.stop_event = stop_event if stop_event is not None else threading.Event()
        self.camera = None
        self.live_view = settings.canon_live_view
        self.autofocus = settings.canon_autofocus
        self.wired_flash = settings.canon_wired_flash
        self.preview_note = 'Aperçu en direct' if self.live_view else 'Aperçu désactivé'
        self.preview_started = False
        self.last_frame = monotonic()
        self.next_health_check = 0
        self.jpeg = None
        self.locked = _LOCK.acquire(blocking=False)
        if not self.locked:
            raise RuntimeError('Une connexion Canon est déjà active.')
        try:
            found = self._call('détection USB', lambda: devices(self.gp))
            if preferred_device:
                # L’adresse USB de libgphoto2 peut changer après un débranchement.
                matches = [item for item in found if item.model == preferred_device.model]
                found = [preferred_device] if preferred_device in matches else matches if len(matches) == 1 else []
            if not found:
                name = preferred_device.model if preferred_device else 'Canon EOS'
                raise CanonDisconnected(f'{name} indisponible dans libgphoto2. Vérifier USB, alimentation et fermer les importateurs de photos.')
            self.device = found[0]
            self.model_name = self.device.model
            camera = self.gp.Camera()
            ports = self.gp.PortInfoList()
            self._call('lecture des ports USB', ports.load)
            index = self._call('sélection du port USB', ports.lookup_path, self.device.port)
            self._call('sélection de la caméra', camera.set_port_info, ports[index])
            self._call('ouverture de la caméra', camera.init)
            self.camera = camera
        except Exception:
            self.close()
            raise

    def _error_is(self, error, *names):
        return any(error.code == getattr(self.gp, name, None) for name in names)

    def _call(self, operation, function, *args):
        try:
            return function(*args)
        except self.gp.GPhoto2Error as error:
            raise self._camera_error(operation, error) from error

    def _camera_error(self, operation, error):
        message = f'Canon · libgphoto2 ({operation}, {error.code}) · {error}'
        if self._error_is(error, 'GP_ERROR_IO_USB_FIND', 'GP_ERROR_IO_READ', 'GP_ERROR_IO_WRITE'):
            return CanonDisconnected(message)
        return RuntimeError(message)

    def _widget(self, *names):
        for name in names:
            try:
                return name, self.camera.get_single_config(name)
            except self.gp.GPhoto2Error as error:
                if not self._error_is(error, 'GP_ERROR_BAD_PARAMETERS', 'GP_ERROR_NOT_SUPPORTED'):
                    raise
        return None, None

    def _end_preview(self):
        name, control = self._call('arrêt du Live View', self._widget, 'viewfinder', 'eosviewfinder')
        if control is None or control.get_type() != self.gp.GP_WIDGET_TOGGLE:
            raise RuntimeError('Arrêt du Live View indisponible sur ce boîtier. Désactiver l’aperçu pour utiliser le flash filaire.')
        control.set_value(0)
        self._call('arrêt du Live View', self.camera.set_single_config, name, control)
        if self._call('vérification du Live View', self.camera.get_single_config, name).get_value():
            raise RuntimeError('Le boîtier garde le Live View actif. Désactiver l’aperçu avant une prise au flash.')
        self.preview_started = False

    def read(self):
        if not self.live_view:
            if monotonic() >= self.next_health_check:
                found = self._call('contrôle USB', lambda: devices(self.gp))
                if self.device not in found:
                    raise CanonDisconnected(f'{self.model_name} déconnecté.')
                self.next_health_check = monotonic() + 2
            return None
        try:
            preview = self.camera.capture_preview()
        except self.gp.GPhoto2Error as error:
            if self._error_is(error, 'GP_ERROR_NOT_SUPPORTED', 'GP_ERROR_CAMERA_BUSY'):
                if (self._error_is(error, 'GP_ERROR_CAMERA_BUSY') and monotonic() - self.last_frame < 15):
                    return None
                if self.preview_started:
                    self._end_preview()
                self.live_view = False
                self.preview_note = 'Aperçu indisponible. La capture JPEG reste accessible.'
                return None
            raise self._camera_error('aperçu', error) from error
        self.preview_started = True
        self.last_frame = monotonic()
        data = memoryview(preview.get_data_and_size())
        if not 0 < len(data) <= 12 * 1024**2:
            raise RuntimeError('Aperçu Canon vide ou trop volumineux.')
        return open_photo(bytes(data))

    def exposure_codes(self, name):
        return ()  # Les valeurs EDSDK Windows ne sont pas des valeurs libgphoto2.

    def _manual_focus(self):
        name, control = self._call('mode de mise au point', self._widget, 'focusmode')
        if control is not None and not control.get_readonly():
            previous = control.get_value()
            for index in range(control.count_choices()):
                value = control.get_choice(index)
                if value.casefold() in {'mf', 'manual', 'manual focus'}:
                    control.set_value(value)
                    self._call('mise au point manuelle', self.camera.set_single_config, name, control)
                    return name, control, previous
        # Sur les objectifs EF à sélecteur physique, le déclenchement respecte le mode de l’objectif.
        return None

    def capture(self):
        if self.stop_event.is_set():
            raise RuntimeError('Capture Canon annulée.')
        if self.wired_flash and self.preview_started:
            self._end_preview()
            if self.stop_event.wait(0.2):
                raise RuntimeError('Capture Canon annulée.')
        manual = None if self.autofocus else self._manual_focus()
        self.jpeg = None
        try:
            if self.stop_event.is_set():
                raise RuntimeError('Capture Canon annulée.')
            photo = self._call('déclenchement', self.camera.capture, self.gp.GP_CAPTURE_IMAGE)
            if not photo.name.casefold().endswith(('.jpg', '.jpeg')):
                raise RuntimeError(f'Le Canon a envoyé {photo.name}. Choisir JPEG sur le boîtier, puis refaire une photo.')
            image = self._call('transfert JPEG', self.camera.file_get, photo.folder, photo.name, self.gp.GP_FILE_TYPE_NORMAL)
            data = memoryview(image.get_data_and_size())
            if not 2 <= len(data) <= _MAX_JPEG or bytes(data[:2]) != b'\xff\xd8':
                raise RuntimeError('Le Canon a envoyé un JPEG vide, invalide ou trop volumineux.')
            jpeg = bytes(data)
            decoded = open_photo(jpeg)
            self.jpeg = jpeg
            return decoded
        finally:
            if manual is not None:
                name, control, previous = manual
                try:
                    control.set_value(previous)
                    self.camera.set_single_config(name, control)
                except self.gp.GPhoto2Error:
                    pass

    def close(self):
        try:
            if self.camera is not None:
                self.camera.exit()
        except self.gp.GPhoto2Error as error:
            logging.warning('Fermeture de la session libgphoto2 incomplète (%s).', error.code)
        finally:
            self.camera = None
            if self.locked:
                _LOCK.release()
                self.locked = False
