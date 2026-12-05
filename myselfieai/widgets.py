"""Quelques composants Qt, sans logique métier."""
import logging

from PySide6.QtCore import QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget


class ImageView(QWidget):
    def __init__(self, placeholder="Ouverture de la caméra…"):
        super().__init__()
        self.image = QImage()
        self.placeholder = placeholder
        self.setMinimumSize(220, 160)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_image(self, image):
        self.image = image if isinstance(image, QImage) else QImage(str(image))
        self.update()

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
        area = self.rect().adjusted(12, 12, -12, -12)
        size = self.image.size().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2, size.width(), size.height())
        clip = QPainterPath()
        clip.addRoundedRect(target, 10, 10)
        painter.setClipPath(clip)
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


class InfoTile(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setObjectName("infoTile")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(4)
        layout.addWidget(label(title.upper(), "eyebrow"))
        self.value = label("", "tileValue")
        self.note = label("", "small")
        layout.addWidget(self.value)
        layout.addWidget(self.note)

    def set_value(self, value, note):
        self.value.setText(value)
        self.note.setText(note)


class StepBar(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName("stepBar")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(16)
        self.items = []
        for i, title in enumerate(("Votre univers", "Prise de vue", "Votre portrait")):
            item = label(f"0{i + 1}   {title}", "step")
            item.setWordWrap(False)
            self.items.append(item)
            row.addWidget(item, 1)

    def set_step(self, index):
        for i, item in enumerate(self.items):
            restyle(item, "active", i == index)


class ChoiceCard(QPushButton):
    def __init__(self, title, description, number, callback, featured=False):
        super().__init__()
        self.setObjectName("choiceCard")
        self.setProperty("featured", featured)
        self.setAccessibleName("Photo " + title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(190)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)
        for text, name in [(number, "eyebrow"), (title, "cardTitle"), (description, "muted")]:
            text_widget = label(text, name)
            text_widget.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            layout.addWidget(text_widget)
        layout.addStretch()
        action = label("Choisir cet univers  →", "cardAction")
        action.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        layout.addWidget(action)
        self.clicked.connect(callback)


STYLESHEET = """
QWidget { background: transparent; color: #edf3fa; font-family: 'Segoe UI', sans-serif; font-size: 15px; }
QMainWindow, QDialog { background: #0b111b; }
QLabel { border: 0; }
QLabel#brand { font-size: 17px; font-weight: 750; letter-spacing: 1.5px; }
QLabel#brandMark { background: #74e2c2; color: #0c2020; border-radius: 11px; font-size: 18px; font-weight: 800; }
QLabel#title { font-size: 32px; font-weight: 700; }
QLabel#hero { font-size: 42px; font-weight: 750; }
QLabel#eyebrow { color: #87a0bb; font-size: 11px; font-weight: 650; letter-spacing: 1.6px; }
QLabel#muted { color: #9babbe; font-size: 15px; }
QLabel#small { color: #8c9eb5; font-size: 12px; }
QLabel#tileValue { color: #e7eef8; font-size: 16px; font-weight: 650; }
QLabel#cardTitle { color: #f2f7fc; font-size: 28px; font-weight: 700; }
QLabel#cardAction { color: #79e7ca; font-size: 15px; font-weight: 650; }
QLabel#badge { color: #9cebd6; background: #16352f; border-radius: 7px; padding: 6px 10px; font-size: 12px; }
QLabel#status, QLabel#notice { color: #a7e8d6; background: #142a29; border: 1px solid #24463f; border-radius: 10px; padding: 10px 12px; font-size: 14px; }
QLabel#status[tone="error"], QLabel#notice[tone="error"] { color: #ffc0ba; background: #321f27; border-color: #59303b; }
QLabel#countdown { color: #83e7cc; font-size: 30px; font-weight: 650; }
QFrame#panel, QFrame#previewPanel { background: #111c2a; border: 1px solid #243246; border-radius: 18px; }
QFrame#infoTile { background: #101b29; border: 1px solid #202f43; border-radius: 12px; }
QFrame#stepBar { background: #101a28; border: 1px solid #202e41; border-radius: 10px; }
QLabel#step { color: #72849d; font-size: 13px; }
QLabel#step[active="true"] { color: #81e6ca; font-weight: 700; }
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
QPushButton#choiceCard { background: #132031; border: 1px solid #30445e; border-radius: 18px; text-align: left; }
QPushButton#choiceCard[featured="true"] { background: #142b30; border-color: #366e66; }
QPushButton#choiceCard:hover { background: #1b3044; border: 2px solid #74e2c2; }
QPushButton#choiceCard:disabled { background: #111a27; border-color: #223044; }
QPushButton#choiceCard QLabel:disabled { color: #66788e; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit { background: #0d1623; border: 1px solid #34465e; border-radius: 8px; padding: 9px 10px; color: #edf3fa; selection-background-color: #35695e; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus { border: 1px solid #74e2c2; }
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
