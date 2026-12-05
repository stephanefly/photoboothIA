"""Sources indépendantes de l'interface : simulation, OpenCV, extension Canon."""
import threading

from PySide6.QtCore import QThread, Signal
from PySide6.QtGui import QImage

from .images import demo_photo, jpeg_bytes, open_photo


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


class CanonCamera:
    def __init__(self, settings):
        # Point d'extension explicite, sans DLL non redistribuable ni fausse capture.
        raise RuntimeError(
            "Canon EDSDK non intégré dans ce prototype. Utiliser Webcam ou Simulation. "
            "L’intégration nécessite le SDK Canon officiel et le modèle exact du boîtier."
        )


class CameraThread(QThread):
    preview = Signal(QImage)
    captured = Signal(bytes)
    failed = Signal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.shutter = threading.Event()
        self.stop_event = threading.Event()

    def run(self):
        source = None
        try:
            source_type = {"simulation": SimulationCamera, "webcam": WebcamCamera, "canon": CanonCamera}[self.settings.camera]
            source = source_type(self.settings)
            while not self.stop_event.is_set():
                if self.shutter.is_set():
                    photo = source.capture()
                    self.captured.emit(jpeg_bytes(photo))
                    break
                image = source.read()
                image.thumbnail((1280, 800))
                rgb = image.convert("RGB")
                self.preview.emit(QImage(rgb.tobytes(), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy())
                self.stop_event.wait(0.06)
        except Exception as exc:
            self.failed.emit(str(exc))
        finally:
            if source:
                source.close()

    def stop(self):
        self.stop_event.set()
