"""Quelques composants Qt, sans logique métier."""
import logging
from time import perf_counter

from PySide6.QtCore import QRectF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QImage, QImageReader, QPainter, QPainterPath, QPen, QTransform
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel,
                              QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget)


class ElapsedTimeLabel(QLabel):
    """Temps réel de la tentative : démarre à zéro, puis reste figé au résultat."""
    def __init__(self):
        super().__init__()
        self.setObjectName('muted')
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.started_at = None
        self.elapsed = None
        self.timer = QTimer(self)
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.refresh)
        self.hide()

    def start(self):
        self.started_at = perf_counter()
        self.elapsed = 0.0
        self.setText('Traitement : 0,0 s')
        self.show()
        self.timer.start()

    def refresh(self):
        if self.started_at is not None:
            self.elapsed = max(0.0, perf_counter() - self.started_at)
            seconds = f'{self.elapsed:.1f}'.replace('.', ',')
            self.setText(f'Traitement : {seconds} s')

    def stop(self):
        self.refresh()
        self.started_at = None
        self.timer.stop()
        return self.text()

    def reset(self):
        self.timer.stop()
        self.started_at = None
        self.elapsed = None
        self.clear()
        self.hide()


class ImageView(QWidget):
    def __init__(self, placeholder="Ouverture de la caméra…"):
        super().__init__()
        self.image = QImage()
        self.placeholder = placeholder
        self.setMinimumSize(220, 160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_image(self, image, rotation=0):
        if isinstance(image, QImage):
            self.image = image
        else:
            reader = QImageReader(str(image))
            reader.setAutoTransform(True)
            self.image = reader.read()
        if rotation and not self.image.isNull():
            self.image = self.image.transformed(QTransform().rotate(rotation))
        self.update()

    def image_rect(self):
        area = self.rect().adjusted(12, 12, -12, -12)
        size = self.image.size().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                      size.width(), size.height())

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        bounds = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        painter.setPen(QPen(QColor("#263348"), 1))
        painter.setBrush(QColor("#0c1420"))
        painter.drawRoundedRect(bounds, 16, 16)
        if self.image.isNull():
            center = bounds.center()
            icon = QRectF(center.x() - 28, center.y() - 45, 56, 42)
            painter.setPen(QPen(QColor("#50657f"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(icon, 8, 8)
            painter.drawEllipse(icon.center(), 10, 10)
            painter.setPen(QColor("#93a5bb"))
            text = QRectF(bounds.left() + 14, center.y() + 12, bounds.width() - 28, 62)
            painter.drawText(text, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.placeholder)
            return
        target = self.image_rect()
        clip = QPainterPath()
        clip.addRoundedRect(target, 10, 10)
        painter.setClipPath(clip)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(target, self.image)


class Job(QThread):
    progress = Signal(str)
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


def panel(name="panel", compact=False):
    frame = QFrame()
    frame.setObjectName(name)
    layout = QVBoxLayout(frame)
    margin = 16 if compact else 24
    layout.setContentsMargins(margin, margin, margin, margin)
    layout.setSpacing(14)
    return frame, layout


def restyle(widget, name, value):
    widget.setProperty(name, value)
    widget.style().unpolish(widget)
    widget.style().polish(widget)


def show_diagnostic(parent, details):
    """Texte sélectionnable et copiable, sans requête API supplémentaire."""
    box = QDialog(parent)
    box.setWindowTitle("Diagnostic IA")
    box.resize(900, 650)
    layout = QVBoxLayout(box)
    text = QPlainTextEdit()
    text.setReadOnly(True)
    text.setPlainText(details)
    layout.addWidget(text)
    actions = QHBoxLayout()
    actions.addWidget(button("Copier", lambda: QApplication.clipboard().setText(details), True))
    actions.addWidget(button("Fermer", box.accept))
    layout.addLayout(actions)
    box.exec()


STYLESHEET = """
QWidget { background: transparent; color: #edf3fa; font-family: 'Segoe UI', sans-serif; font-size: 15px; }
QMainWindow, QDialog { background: #0b111b; }
QLabel { border: 0; }
QLabel#brand { font-size: 17px; font-weight: 750; letter-spacing: 1.5px; }
QLabel#brandMark { background: #74e2c2; color: #0c2020; border-radius: 11px; font-size: 18px; font-weight: 800; }
QLabel#title { font-size: 32px; font-weight: 700; }
QLabel#eyebrow { color: #87a0bb; font-size: 11px; font-weight: 650; letter-spacing: 1.6px; }
QLabel#muted { color: #9babbe; font-size: 15px; }
QLabel#small { color: #8c9eb5; font-size: 12px; }
QLabel#tileValue { color: #e7eef8; font-size: 16px; font-weight: 650; }
QLabel#status, QLabel#notice { color: #a7e8d6; background: #142a29; border: 1px solid #24463f; border-radius: 10px; padding: 10px 12px; font-size: 14px; }
QLabel#status[tone="error"], QLabel#notice[tone="error"] { color: #ffc0ba; background: #321f27; border-color: #59303b; }
QLabel#countdown { color: #ffffff; background: rgba(11, 17, 27, 210); border-radius: 24px; padding: 12px 24px; font-size: 30px; font-weight: 700; }
QLabel#countdown[counting="true"] { font-size: 96px; }
QFrame#panel { background: #111c2a; border: 1px solid #243246; border-radius: 18px; }
QPushButton { background: #74e2c2; color: #09251f; border: 1px solid #74e2c2; border-radius: 12px; padding: 12px 20px; font-size: 19px; font-weight: 650; }
QPushButton:hover { background: #98efd7; border-color: #98efd7; }
QPushButton:pressed { background: #49caaa; }
QPushButton:focus { border: 2px solid #c1fff0; }
QPushButton[secondary="true"] { background: #1b2a3d; border-color: #30425a; color: #dce8f6; }
QPushButton[secondary="true"]:hover { background: #263b51; border-color: #536e8a; }
QPushButton:disabled { background: #182332; border-color: #28364a; color: #63758b; }
QPushButton#chromeButton, QPushButton#quitButton { background: transparent; border: 1px solid #2a384b; border-radius: 9px; color: #afbdd0; padding: 7px 12px; font-size: 13px; font-weight: 500; }
QPushButton#chromeButton:hover { background: #1b293b; color: #ffffff; }
QPushButton#quitButton:hover { background: #3a202b; border-color: #854455; color: #ffc2ca; }
QPushButton#chromeButton:disabled { color: #53647b; border-color: #1d2b3c; }
QPushButton#guestButton { font-size: 32px; border-radius: 24px; padding: 16px 24px; }
QPushButton#guestButton[compact="true"] { font-size: 20px; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit { background: #0d1623; border: 1px solid #34465e; border-radius: 8px; padding: 9px 10px; color: #edf3fa; selection-background-color: #35695e; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus { border: 1px solid #74e2c2; }
QLineEdit:disabled { color: #60718a; border-color: #253247; }
QComboBox::drop-down { width: 28px; border: 0; }
QComboBox QAbstractItemView { background: #162538; color: #edf3fa; selection-background-color: #2f6357; padding: 6px; }
QTabWidget::pane { background: #111c2a; border: 1px solid #2b3b50; border-radius: 12px; top: 8px; }
QTabBar::tab { background: #152234; color: #98abc2; padding: 13px 18px; margin-right: 6px; border-radius: 9px; font-size: 14px; }
QTabBar::tab:selected { background: #20463f; color: #a9f3dd; }
QTabBar::tab:hover { color: #eef6ff; }
QDialog#operatorDialog QPushButton, QDialog#aiTestDialog QPushButton { font-size: 15px; padding: 9px 16px; }
QCheckBox { spacing: 12px; color: #cbd9ea; }
QCheckBox::indicator { width: 23px; height: 23px; }
QProgressBar { background: #223346; border: 0; border-radius: 5px; height: 8px; }
QProgressBar::chunk { background: #74e2c2; border-radius: 5px; }
QScrollArea { border: 0; background: transparent; }
QScrollBar:vertical { background: #111c2a; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #3c516a; border-radius: 5px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QToolTip { color: #edf3fa; background: #23364b; border: 1px solid #405a74; padding: 7px; }
"""
