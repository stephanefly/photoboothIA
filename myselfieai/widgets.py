"""Quelques composants Qt, sans logique métier."""
import logging

from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QLabel, QPushButton, QWidget


class ImageView(QWidget):
    def __init__(self, placeholder="Ouverture de la caméra…"):
        super().__init__()
        self.image = QImage()
        self.placeholder = placeholder
        self.setMinimumSize(260, 200)

    def set_image(self, image):
        self.image = image if isinstance(image, QImage) else QImage(str(image))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        if self.image.isNull():
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.placeholder)
            return
        size = self.image.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(target, self.image)


class Job(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, function, parent=None):
        super().__init__(parent)
        self.function = function

    def run(self):
        try:
            self.succeeded.emit(self.function())
        except Exception as exc:
            # Ne jamais journaliser requêtes / en-têtes / clés / photos.
            logging.error("Opération échouée (%s)", type(exc).__name__)
            self.failed.emit(str(exc))


def button(text, callback, secondary=False):
    value = QPushButton(text)
    value.setMinimumHeight(64)
    value.setCursor(Qt.CursorShape.PointingHandCursor)
    value.setProperty("secondary", secondary)
    value.clicked.connect(callback)
    return value


def label(text, name="", center=False):
    value = QLabel(text)
    value.setWordWrap(True)
    if name:
        value.setObjectName(name)
    if center:
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return value


def pil_qimage(image):
    rgb = image.convert("RGB")
    return QImage(rgb.tobytes(), rgb.width, rgb.height, rgb.width * 3, QImage.Format.Format_RGB888).copy()


STYLESHEET = """
QWidget { background: #101725; color: #f8f6f0; font-family: 'Segoe UI', sans-serif; font-size: 16px; }
QLabel#brand { font-size: 22px; font-weight: 800; letter-spacing: 2px; }
QLabel#title { font-size: 42px; font-weight: 750; }
QLabel#hero { font-size: 58px; font-weight: 800; }
QLabel#muted { color: #b2becd; font-size: 17px; }
QLabel#status { color: #7de8d0; font-size: 17px; }
QLabel#countdown { color: #7de8d0; font-size: 64px; font-weight: bold; }
QPushButton { background: #73e5ce; color: #102122; border: 0; border-radius: 14px; padding: 12px 24px; font-size: 22px; font-weight: 650; }
QPushButton:hover { background: #a4f3e2; }
QPushButton:pressed { background: #48c9af; }
QPushButton[secondary="true"] { background: #253247; color: #f8f6f0; }
QPushButton[secondary="true"]:hover { background: #34445e; }
QPushButton:disabled { background: #25303e; color: #85909e; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit { background: #202c3e; border: 1px solid #405068; border-radius: 6px; padding: 7px; color: white; }
QComboBox QAbstractItemView { background: #202c3e; selection-background-color: #37645f; }
QTabWidget::pane { border: 1px solid #34445e; }
QTabBar::tab { background: #253247; padding: 13px 18px; }
QTabBar::tab:selected { background: #37645f; }
QCheckBox { spacing: 10px; }
QCheckBox::indicator { width: 23px; height: 23px; }
QProgressBar { background: #253247; border: 0; border-radius: 6px; height: 10px; }
QProgressBar::chunk { background: #73e5ce; }
QScrollArea { border: 0; }
"""
