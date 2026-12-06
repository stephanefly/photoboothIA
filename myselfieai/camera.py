"""Sources indépendantes de l'interface : simulation, OpenCV et Canon EDSDK."""
from dataclasses import replace
import threading
from time import monotonic

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from .images import demo_photo, jpeg_bytes, open_photo, rotate_photo
from .canon import CanonCamera, CanonDisconnected
from .hardware_setup import find_sdk


class SimulationCamera:
    def __init__(self, settings):
        self.photo = open_photo(settings.simulation_image) if settings.simulation_image else demo_photo()

    def read(self):
        return self.photo.copy()

    def capture(self):
        return self.photo.copy()

    def close(self):
        pass


class WebcamCamera:
    def __init__(self, settings):
        import cv2
        import sys
        self.cv2 = cv2
        self.device = cv2.VideoCapture(settings.webcam_index, cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
        if not self.device.isOpened():
            self.device.release()
            raise RuntimeError("Webcam inaccessible. Vérifier l’index, les autorisations Windows et les autres logiciels ouverts.")
        self.device.set(cv2.CAP_PROP_FRAME_WIDTH, 1920)
        self.device.set(cv2.CAP_PROP_FRAME_HEIGHT, 1080)

    def read(self):
        from PIL import Image
        ok, frame = self.device.read()
        if not ok:
            raise RuntimeError("Image webcam indisponible.")
        return Image.fromarray(self.cv2.cvtColor(frame, self.cv2.COLOR_BGR2RGB))

    def capture(self):
        return self.read()

    def close(self):
        self.device.release()


class CameraThread(QThread):
    preview = Signal(QImage)
    captured = Signal(bytes)
    failed = Signal(str)
    ready = Signal()
    reconnecting = Signal(str)
    canon_status = Signal(str, str, bool)
    auto_simulation = Signal()
    reconnect_timeout = 60
    reconnect_interval = 2

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.shutter = threading.Event()
        self.stop_event = threading.Event()

    def run(self):
        try:
            if self.settings.camera == 'auto':
                sdk = find_sdk(self.settings)
                if sdk:
                    self.settings = replace(self.settings, camera='canon', canon_sdk_dir=sdk)
                elif self.settings.canon_sdk_dir:
                    self.settings = replace(self.settings, camera='canon')
                else:
                    self.settings = replace(self.settings, camera='simulation')
                    self.auto_simulation.emit()
            if self.settings.camera == 'canon':
                self.run_canon()
            else:
                source_type = {"simulation": SimulationCamera, "webcam": WebcamCamera}[self.settings.camera]
                self.run_source(source_type(self.settings))
        except Exception as exc:
            if not self.stop_event.is_set():
                self.failed.emit(str(exc))

    def run_canon(self):
        deadline = 0
        device = None

        def connected():
            nonlocal deadline
            deadline = 0

        while not self.stop_event.is_set():
            try:
                source = (CanonCamera(self.settings, self.stop_event) if device is None else
                          CanonCamera(self.settings, self.stop_event, preferred_device=device))
                device = getattr(source, 'device', None)
                self.run_source(source, connected)
                return
            except CanonDisconnected as exc:
                # Une demande qui a pu atteindre le boîtier ne doit jamais être rejouée.
                interrupted = self.shutter.is_set()
                self.shutter.clear()
                if not deadline:
                    deadline = monotonic() + self.reconnect_timeout
                    suffix = ' Capture interrompue. Appuyer à nouveau après reconnexion.' if interrupted else ''
                    self.reconnecting.emit(str(exc) + suffix)
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise
                self.stop_event.wait(min(remaining, self.reconnect_interval))
            except Exception as error:
                if device is not None:
                    raise RuntimeError(f'{device.model} · {error}') from error
                raise

    def run_source(self, source, connected=None):
        announced = False
        previous_status = None
        try:
            while not self.stop_event.is_set():
                if self.shutter.is_set():
                    photo = source.capture()
                    original = getattr(source, 'jpeg', None)
                    self.captured.emit(original if original is not None else jpeg_bytes(photo))
                    return
                image = source.read()
                live_view = getattr(source, 'live_view', True)
                if connected is not None and hasattr(source, 'model_name'):
                    status = (source.model_name, source.preview_note, live_view)
                    if status != previous_status:
                        self.canon_status.emit(*status)
                        previous_status = status
                if not announced and (image is not None or not live_view):
                    announced = True
                    if connected is not None:
                        connected()
                    self.ready.emit()
                if image is not None:
                    image.thumbnail((1280, 800))
                    image = rotate_photo(image, self.settings.capture_rotation())
                    rgb = image.convert("RGB")
                    self.preview.emit(QImage(rgb.tobytes(), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy())
                self.stop_event.wait(0.06 if live_view else 0.15)
        finally:
            try:
                source.close()
            except Exception:
                self.failed.emit('Fermeture caméra incomplète. Vérifier la connexion avant de recommencer.')

    def stop(self):
        self.stop_event.set()
