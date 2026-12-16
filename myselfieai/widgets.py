"""Quelques composants Qt, sans logique métier."""
import logging
from math import cos, radians, sin
from pathlib import Path
from time import perf_counter

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import (QColor, QFontDatabase, QIcon, QImage, QImageReader, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform)
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QFormLayout, QFrame, QHBoxLayout, QLabel,
                              QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .config import MAX_PRINT_COPIES, MIN_PRINT_COPIES, PAPER_FORMATS, PRINT_ORIENTATIONS

BRAND_ASSETS = Path(__file__).with_name("brand")


def load_brand_fonts():
    for filename in ("DM-Sans-Regular.ttf", "DM-Sans-Semibold.ttf", "Playfair-Display-Semibold.ttf"):
        QFontDatabase.addApplicationFont(str(BRAND_ASSETS / filename))


def read_home_image(path):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if max(size.width(), size.height()) > 4096:
        reader.setScaledSize(size.scaled(4096, 4096, Qt.AspectRatioMode.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise ValueError("Impossible d’ouvrir l’image d’accueil. Choisis un PNG, un JPEG ou un WebP lisible.")
    return image


class HomeSurface(QWidget):
    def __init__(self, start_button):
        super().__init__()
        self.start_button = start_button
        self.logo = QImage(str(BRAND_ASSETS / "myselfiebooth.jpg"))
        self.logo_visible = True
        self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents)
        self.touch_origin = None

    def set_logo_visible(self, visible):
        if self.logo_visible != visible:
            self.logo_visible = visible
            self.update()

    def logo_rect(self):
        if not self.logo_visible:
            return QRectF()
        start = QRectF(self.start_button.geometry())
        margin = max(24, self.width() * 0.03)
        gap = max(18, self.width() * 0.018)
        size = min(460, self.width() * 0.25, self.height() * 0.60)
        space_left = start.left() - gap - margin
        space_above = start.top() - gap - margin
        if space_left < size and space_above > space_left:
            size = max(0, min(size, space_above))
            return QRectF(margin, start.top() - gap - size, size, size)
        size = max(0, min(size, space_left))
        left = margin + (space_left - size) / 2
        return QRectF(left, start.center().y() - size / 2, size, size)

    def paintEvent(self, event):
        area = self.logo_rect()
        if self.logo.isNull() or area.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        mask = QPainterPath()
        mask.addEllipse(area)
        painter.setClipPath(mask)
        painter.drawImage(area, self.logo)

    def is_tap(self, origin, point):
        return (origin is not None and self.rect().contains(point)
                and (point - origin).manhattanLength() <= QApplication.startDragDistance())

    def event(self, event):
        kind = event.type()
        if kind not in {QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd, QEvent.Type.TouchCancel}:
            return super().event(event)
        event.accept()
        points = event.points()
        if kind == QEvent.Type.TouchCancel or len(points) != 1:
            self.touch_origin = None
        else:
            point = points[0].position().toPoint()
            if kind == QEvent.Type.TouchBegin:
                self.touch_origin = point
            elif kind == QEvent.Type.TouchEnd:
                origin, self.touch_origin = self.touch_origin, None
                if self.is_tap(origin, point):
                    pressed = self.childAt(origin)
                    if isinstance(pressed, QPushButton) and pressed is self.childAt(point):
                        pressed.click()
            elif not self.is_tap(self.touch_origin, point):
                self.touch_origin = None
        return True


class StudioSurface(QWidget):
    """Habillage de la borne, peint derrière les commandes existantes."""
    def __init__(self):
        super().__init__()
        self.home = False
        self.reception = QImage(str(BRAND_ASSETS / "reception.webp"))
        self.home_image = QImage()
        self.home_image_path = ""

    def set_home_image(self, path):
        if path == self.home_image_path:
            return
        self.home_image_path = path
        try:
            self.home_image = read_home_image(path) if path else QImage()
        except ValueError:
            self.home_image = QImage()
            logging.warning("Image d’accueil indisponible : visuel par défaut utilisé.")
        self.update()

    def set_home(self, home):
        if self.home != home:
            self.home = home
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor("#0b0b0b"))
        toolbar = self.layout().itemAt(0).geometry()
        band = QRectF(0, 0, self.width(), toolbar.bottom() + 9)
        painter.fillRect(band, QColor("#11100f"))
        painter.fillRect(QRectF(0, band.bottom() - 1, self.width(), 1), QColor("#b89445"))
        if self.home:
            stage = QRectF(self.layout().itemAt(1).geometry()).adjusted(0, 9, 0, -6)
            self.paint_welcome(painter, stage)

    def paint_welcome(self, painter, stage):
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        mask = QPainterPath()
        mask.addRoundedRect(stage, 24, 24)
        painter.save()
        painter.setClipPath(mask)
        painter.fillRect(stage, QColor("#121110"))
        if not self.home_image.isNull():
            scale = min(stage.width() / self.home_image.width(), stage.height() / self.home_image.height())
            width, height = self.home_image.width() * scale, self.home_image.height() * scale
            image_rect = QRectF(stage.center().x() - width / 2, stage.center().y() - height / 2, width, height)
            painter.drawImage(image_rect, self.home_image)
        elif not self.reception.isNull():
            scale = max(stage.width() / self.reception.width(), stage.height() / self.reception.height())
            width, height = self.reception.width() * scale, self.reception.height() * scale
            image_rect = QRectF(stage.right() - width, stage.center().y() - height / 2, width, height)
            painter.drawImage(image_rect, self.reception)
        if self.home_image.isNull():
            shade = QLinearGradient(stage.topLeft(), stage.bottomLeft())
            shade.setColorAt(0, QColor(11, 9, 7, 85))
            shade.setColorAt(0.52, QColor(11, 9, 7, 132))
            shade.setColorAt(1, QColor(11, 9, 7, 206))
            painter.fillRect(stage, shade)
        painter.restore()
        painter.setPen(QPen(QColor("#c4a873"), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(stage, 24, 24)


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
    def __init__(self, placeholder="Ouverture de la caméra…", *, framed=True):
        super().__init__()
        self.image = QImage()
        self.placeholder = placeholder
        self.framed = framed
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
        if self.framed:
            painter.setPen(QPen(QColor("#b79c62"), 1))
            painter.setBrush(QColor("#141312"))
            painter.drawRoundedRect(bounds, 16, 16)
        if self.image.isNull():
            center = bounds.center()
            icon = QRectF(center.x() - 28, center.y() - 45, 56, 42)
            painter.setPen(QPen(QColor("#b89445"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(icon, 8, 8)
            painter.drawEllipse(icon.center(), 10, 10)
            painter.setPen(QColor("#e4d8c3"))
            text = QRectF(bounds.left() + 14, center.y() + 12, bounds.width() - 28, 62)
            painter.drawText(text, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.placeholder)
            return
        target = self.image_rect()
        if self.framed:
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


def header_icon(symbol):
    pixmap = QPixmap(128, 128)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.scale(4, 4)
    painter.setPen(QPen(QColor("#ffffff"), 2.3, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))

    def line(*points):
        painter.drawPolyline(QPolygonF([QPointF(x, y) for x, y in points]))

    match symbol:
        case "home":
            line((3, 14), (16, 3), (29, 14))
            line((6, 12), (6, 28), (13, 28), (13, 19), (19, 19), (19, 28), (26, 28), (26, 12))
        case "settings":
            teeth = QPolygonF()
            for tooth in range(8):
                for offset, radius in ((-22.5, 10.5), (-13, 10.5), (-8, 13.5), (8, 13.5), (13, 10.5)):
                    angle = radians(45 * tooth + offset)
                    teeth.append(QPointF(16 + radius * cos(angle), 16 + radius * sin(angle)))
            painter.drawPolygon(teeth)
            painter.drawEllipse(QRectF(11.5, 11.5, 9, 9))
        case "fullscreen":
            painter.drawRoundedRect(QRectF(3, 5, 26, 22), 2, 2)
            line((3, 11), (29, 11))
        case "window":
            line((10, 4), (28, 4), (28, 21))
            painter.drawRoundedRect(QRectF(4, 9, 19, 19), 2, 2)
            line((4, 14), (23, 14))
        case "minimize":
            line((5, 16), (27, 16))
        case "close":
            line((6, 6), (26, 26))
            line((26, 6), (6, 26))
    painter.end()
    return QIcon(pixmap)


def header_button(symbol, name, callback):
    control = button("", callback)
    control.setObjectName("headerButton")
    control.setAccessibleName(name)
    control.setToolTip(name)
    control.setIcon(header_icon(symbol))
    control.setIconSize(QSize(42, 42))
    control.setFixedSize(96, 64)
    return control


def label(text, name="", center=False):
    value = QLabel(text)
    value.setWordWrap(True)
    if name:
        value.setObjectName(name)
    if center:
        value.setAlignment(Qt.AlignmentFlag.AlignCenter)
    return value


class PrintCopiesDialog(QDialog):
    def __init__(self, copies, parent=None, *, reprint_layout=None):
        super().__init__(parent)
        self.setWindowTitle("Copies")
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(18)
        layout.addWidget(label("Nombre de copies", "title", True))
        self.archived_layout = reprint_layout
        self.layout_pickers = []
        if reprint_layout is not None:
            (paper, orientation), recorded = reprint_layout
            if recorded:
                paper_label = next(name for name, value in PAPER_FORMATS if value == paper)
                orientation_label = next(name for name, value in PRINT_ORIENTATIONS if value == orientation)
                layout.addWidget(label(f"{paper_label} · {orientation_label}", "muted", True))
            else:
                layout.addWidget(label("Ancien tirage. Vérifie le format avant de réimprimer.", "muted"))
                form = QFormLayout()
                for field, selected, options in (("Papier", paper, PAPER_FORMATS),
                                                ("Orientation", orientation, PRINT_ORIENTATIONS)):
                    picker = QComboBox()
                    picker.setAccessibleName(field)
                    picker.setMinimumHeight(44)
                    for name, value in options:
                        picker.addItem(name, value)
                    picker.setCurrentIndex(picker.findData(selected))
                    form.addRow(field, picker)
                    self.layout_pickers.append(picker)
                layout.addLayout(form)

        quantity = QHBoxLayout()
        quantity.setSpacing(12)
        self.copy_less = button("−", lambda: self.set_copies(self.copies - 1), True)
        self.copy_more = button("+", lambda: self.set_copies(self.copies + 1), True)
        self.copy_less.setAccessibleName("Retirer une copie")
        self.copy_more.setAccessibleName("Ajouter une copie")
        self.copy_count = label("", "tileValue", True)
        self.copy_count.setMinimumWidth(112)
        for control in (self.copy_less, self.copy_more):
            control.setFixedWidth(64)
            control.setAutoDefault(False)
        quantity.addStretch()
        quantity.addWidget(self.copy_less)
        quantity.addWidget(self.copy_count)
        quantity.addWidget(self.copy_more)
        quantity.addStretch()
        layout.addLayout(quantity)

        actions = QHBoxLayout()
        self.cancel_button = button("Annuler", self.reject, True)
        self.confirm_button = button("Imprimer" if reprint_layout is None else "Réimprimer", self.accept)
        self.cancel_button.setAutoDefault(False)
        self.confirm_button.setDefault(True)
        actions.addWidget(self.cancel_button, 1)
        actions.addWidget(self.confirm_button, 1)
        layout.addLayout(actions)
        self.set_copies(copies)

    def reprint_settings(self):
        if self.layout_pickers:
            return tuple(picker.currentData() for picker in self.layout_pickers)
        return self.archived_layout[0]

    def set_copies(self, count):
        self.copies = max(MIN_PRINT_COPIES, min(MAX_PRINT_COPIES, count))
        unit = "copie" if self.copies == 1 else "copies"
        self.copy_count.setText(f"{self.copies} {unit}")
        self.copy_less.setEnabled(self.copies > MIN_PRINT_COPIES)
        self.copy_more.setEnabled(self.copies < MAX_PRINT_COPIES)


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
QWidget { background: transparent; color: #f1e9d8; font-family: 'Segoe UI', sans-serif; font-size: 15px; }
QMainWindow, QDialog { background: #0b0b0b; }
QLabel { border: 0; font-family: 'DM Sans', 'Segoe UI', sans-serif; }
QLabel#brand { color: #f2dfaf; font-family: 'Playfair Display', Georgia, serif; font-size: 21px; font-weight: 600; letter-spacing: 1px; }
QLabel#brandMark { background: #dfbd74; color: #17120a; border-radius: 11px; font-family: 'Playfair Display', Georgia, serif; font-size: 19px; font-weight: 600; }
QLabel#title { color: #f4e3ba; font-family: 'Playfair Display', Georgia, serif; font-size: 32px; font-weight: 600; }
QLabel#eyebrow { color: #cca763; font-size: 11px; font-weight: 600; letter-spacing: 1.6px; }
QLabel#muted { color: #b7ad9c; font-size: 15px; }
QLabel#homeNotice { color: #fff9ee; font-size: 15px; font-weight: 600; }
QLabel#small { color: #a69b88; font-size: 12px; }
QLabel#tileValue { color: #eed3a1; font-size: 16px; font-weight: 600; }
QLabel#status, QLabel#notice { color: #f3dbad; background: #211a10; border: 1px solid #5b4627; border-radius: 10px; padding: 10px 12px; font-size: 14px; }
QLabel#status[tone="error"], QLabel#notice[tone="error"] { color: #ffc2b5; background: #301a18; border-color: #71413a; }
QLabel#countdown { color: #fdf7e8; background: rgba(23, 23, 23, 220); border: 1px solid #b89445; border-radius: 24px; padding: 12px 24px; font-size: 30px; font-weight: 700; }
QLabel#countdown[counting="true"] { font-size: 96px; }
QFrame#panel { background: #161513; border: 1px solid #493923; border-radius: 18px; }
QPushButton { background: #e2bd73; color: #17120a; border: 1px solid #efcd87; border-radius: 12px; padding: 12px 20px; font-size: 19px; font-weight: 650; }
QPushButton:hover { background: #f0d195; border-color: #f3dcab; }
QPushButton:focus { border: 2px solid #fff0c8; }
QPushButton[secondary="true"] { background: #bc9a5d; border-color: #d0ad6c; color: #17120a; }
QPushButton[secondary="true"]:hover { background: #d8b475; border-color: #e9c88d; }
QPushButton:pressed, QPushButton[secondary="true"]:pressed { background: #ae8849; border-color: #bd9859; }
QPushButton:disabled, QPushButton[secondary="true"]:disabled { background: #211c15; border-color: #524126; color: #a69270; }
QPushButton#chromeButton { background: #292116; border: 1px solid #806538; border-radius: 9px; color: #e6c785; padding: 7px 12px; font-size: 13px; font-weight: 500; }
QPushButton#chromeButton:hover { background: #d9b677; color: #17120a; }
QPushButton#chromeButton:pressed { background: #ae8849; color: #17120a; }
QPushButton#chromeButton:focus { border-color: #fff0c8; }
QPushButton#chromeButton:disabled { background: #211c15; color: #a69270; border-color: #524126; }
QPushButton#headerButton { background: #101010; border: 1px solid #686868; border-radius: 12px; color: #fff; padding: 4px; font-size: 15px; font-weight: 600; }
QPushButton#headerButton:hover { background: #262626; border-color: #aaa; }
QPushButton#headerButton:pressed { background: #3a3a3a; border-color: #ddd; }
QPushButton#headerButton:focus { border: 2px solid #fff; }
QPushButton#headerButton:disabled { background: #171717; border-color: #3a3a3a; color: #b6b6b6; }
QPushButton#guestButton { font-size: 32px; border-radius: 24px; padding: 16px 24px; }
QPushButton#guestButton[compact="true"] { font-size: 20px; }
QPushButton#galleryPageButton { font-size: 15px; padding: 8px 12px; }
QPushButton#galleryView[activeView="true"]:disabled { background: #302719; border-color: #dfbd74; color: #f0d195; }
QListWidget#galleryThumbnails { background: #141312; border: 1px solid #5b4627; border-radius: 12px; padding: 6px; }
QListWidget#galleryThumbnails::item { border: 1px solid transparent; border-radius: 8px; }
QListWidget#galleryThumbnails::item:hover { background: #2e2618; }
QListWidget#galleryThumbnails::item:selected { background: #352a1a; border-color: #dfbd74; color: #f4e3ba; }
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTextEdit, QPlainTextEdit { background: #10100f; border: 1px solid #51432d; border-radius: 8px; padding: 9px 10px; color: #f1e9d8; selection-color: #17120a; selection-background-color: #dfbd74; font-family: 'DM Sans', 'Segoe UI', sans-serif; }
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QTextEdit:focus, QPlainTextEdit:focus { border: 1px solid #c4a265; }
QLineEdit:disabled { color: #a69b88; border-color: #3c3327; }
QComboBox::drop-down { width: 28px; border: 0; }
QComboBox QAbstractItemView { background: #1b1915; color: #f1e9d8; selection-color: #17120a; selection-background-color: #dfbd74; padding: 6px; }
QTabWidget::pane { background: #151413; border: 1px solid #433824; border-radius: 12px; top: 8px; }
QTabBar::tab { background: #201b14; color: #dec38d; padding: 13px 18px; margin-right: 6px; border-radius: 9px; font-size: 14px; }
QTabBar::tab:selected { background: #dfbd74; color: #17120a; }
QTabBar::tab:!selected:hover { color: #f4e3ba; background: #302719; }
QDialog#operatorDialog QPushButton, QDialog#aiTestDialog QPushButton { font-size: 15px; padding: 9px 16px; }
QDialog#operatorDialog QPushButton#styleAvailability { background: #292116; color: #dec38d; border: 1px solid #806538; }
QDialog#operatorDialog QPushButton#styleAvailability:checked { background: #dfbd74; color: #17120a; border-color: #efcd87; }
QDialog#operatorDialog QPushButton#styleAvailability:hover, QDialog#operatorDialog QPushButton#styleAvailability:focus { border-color: #fff0c8; }
QCheckBox { spacing: 12px; color: #e4d5b9; }
QCheckBox::indicator { width: 23px; height: 23px; }
QCheckBox#autoTransform::indicator:unchecked { background: #10100f; border: 1px solid #806538; border-radius: 4px; }
QCheckBox#autoTransform::indicator:checked {
    background: #292116; border: 1px solid #dfbd74; border-radius: 4px;
    image: url(:/qt-project.org/styles/commonstyle/images/standardbutton-apply-16.png);
}
QCheckBox#autoTransform::indicator:hover { border-color: #fff0c8; }
QProgressBar { background: #342818; border: 0; border-radius: 5px; height: 8px; }
QProgressBar::chunk { background: #dfbd74; border-radius: 5px; }
QScrollArea { border: 0; background: transparent; }
QAbstractScrollArea::corner { background: #17140f; }
QScrollBar:vertical { background: #17140f; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: #806638; border-radius: 5px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: #17140f; }
QScrollBar::handle:horizontal { background: #806638; border-radius: 5px; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QToolTip { color: #fff9ed; background: #24211a; border: 1px solid #b89445; padding: 7px; }
"""
