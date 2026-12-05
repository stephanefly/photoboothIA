"""Sources indépendantes de l'interface : simulation, OpenCV et Canon EDSDK."""
import threading
from time import monotonic

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from .images import demo_photo, jpeg_bytes, open_photo, rotate_photo
from .canon import CanonCamera, CanonDisconnected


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
    reconnect_timeout = 60
    reconnect_interval = 2

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.shutter = threading.Event()
        self.stop_event = threading.Event()

    def run(self):
        try:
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

        def connected():
            nonlocal deadline
            deadline = 0

        while not self.stop_event.is_set():
            try:
                source = CanonCamera(self.settings, self.stop_event)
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

    def run_source(self, source, connected=None):
        announced = False
        try:
            while not self.stop_event.is_set():
                if self.shutter.is_set():
                    photo = source.capture()
                    original = getattr(source, 'jpeg', None)
                    self.captured.emit(original if original is not None else jpeg_bytes(photo))
                    return
                image = source.read()
                if not announced and (image is not None or not self.settings.canon_live_view):
                    announced = True
                    if connected is not None:
                        connected()
                    self.ready.emit()
                if image is not None:
                    image.thumbnail((1280, 800))
                    image = rotate_photo(image, self.settings.capture_rotation())
                    rgb = image.convert("RGB")
                    self.preview.emit(QImage(rgb.tobytes(), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy())
                self.stop_event.wait(0.06)
        finally:
            try:
                source.close()
            except Exception:
                self.failed.emit('Fermeture caméra incomplète. Vérifier la connexion avant de recommencer.')

    def stop(self):
        self.stop_event.set()
