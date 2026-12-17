"""Réglage visuel d'une zone photo, en pourcentage de la page."""
from PIL import Image
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QCheckBox, QDialog, QFileDialog, QHBoxLayout, QMessageBox, QVBoxLayout

from .images import (compose_in_frame, compose_photos_in_frame, demo_photo, frame_fingerprint, frame_photo_slots, frame_photo_zone,
                     frame_placement, load_print_frame, open_photo)
from .widgets import ImageView, button, label, pil_qimage


class FrameCanvas(ImageView):
    zone_edited = Signal()

    def __init__(self, zone):
        super().__init__()
        self.zone = QRectF(*zone)
        self.drag_origin = None
        self.draw_new = False
        self.automatic_slots = ()

    def page_point(self, position):
        page = self.image_rect()
        return QPointF(
            min(100, max(0, 100 * (position.x() - page.left()) / page.width())),
            min(100, max(0, 100 * (position.y() - page.top()) / page.height())),
        )

    def screen_zone(self):
        page = self.image_rect()
        return QRectF(page.left() + self.zone.x() * page.width() / 100,
                      page.top() + self.zone.y() * page.height() / 100,
                      self.zone.width() * page.width() / 100, self.zone.height() * page.height() / 100)

    @staticmethod
    def corners(rect):
        return rect.topLeft(), rect.topRight(), rect.bottomLeft(), rect.bottomRight()

    def arm_drawing(self):
        self.draw_new = True
        self.setCursor(Qt.CursorShape.CrossCursor)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.image.isNull():
            return
        painter = QPainter(self)
        if self.automatic_slots:
            page = self.image_rect()
            painter.setPen(QPen(QColor("#e6bc6c"), 2))
            for index, (x, y, width, height) in enumerate(self.automatic_slots, 1):
                rect = QRectF(page.left() + x * page.width() / 100, page.top() + y * page.height() / 100,
                              width * page.width() / 100, height * page.height() / 100)
                painter.drawRect(rect)
                painter.drawText(rect.adjusted(6, 4, 0, 0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                                 str(index))
            return
        rect = self.screen_zone()
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#071624"), 4))
        painter.drawRect(rect)
        painter.setPen(QPen(QColor("#e6bc6c"), 2))
        painter.drawRect(rect)
        painter.setBrush(QColor("#e6bc6c"))
        for corner in self.corners(rect):
            painter.drawRect(QRectF(corner.x() - 6, corner.y() - 6, 12, 12))

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self.image.isNull():
            return
        point = event.position()
        rect = self.screen_zone()
        handles = self.corners(rect)
        handle = next((i for i, corner in enumerate(handles)
                       if (point - corner).manhattanLength() <= 16), None)
        if not self.image_rect().contains(point) and (handle is None or self.draw_new):
            return
        origin = self.page_point(point)
        self.start_zone = QRectF(self.zone)
        self.drag_origin = origin
        self.drag_anchor = origin
        self.drag_move = False
        if not self.draw_new and handle is not None:
            self.drag_anchor = self.corners(self.zone)[3 - handle]
        elif not self.draw_new and rect.contains(point):
            self.drag_move = True
        event.accept()

    def mouseMoveEvent(self, event):
        if self.drag_origin is None:
            return
        point = self.page_point(event.position())
        if self.drag_move:
            rect = QRectF(self.start_zone)
            delta = point - self.drag_origin
            x = min(100 - rect.width(), max(0, rect.x() + delta.x()))
            y = min(100 - rect.height(), max(0, rect.y() + delta.y()))
            rect.moveTo(x, y)
        else:
            rect = QRectF(self.drag_anchor, point).normalized()
        if rect.width() >= 0.5 and rect.height() >= 0.5 and rect != self.zone:
            self.zone = rect
            self.update()
            self.zone_edited.emit()
        event.accept()

    def mouseReleaseEvent(self, event):
        if self.drag_origin is not None and event.button() == Qt.MouseButton.LeftButton:
            self.mouseMoveEvent(event)
            self.drag_origin = None
            self.draw_new = False
            self.unsetCursor()
            event.accept()


class FrameEditor(QDialog):
    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.setObjectName("operatorDialog")
        self.setWindowTitle("Placement de la photo")
        self.setMinimumSize(640, 520)
        self.resize(820, 700)
        frame, size = load_print_frame(settings, preview=True)
        self.overlay = frame.resize(size, Image.Resampling.LANCZOS)
        self.fingerprint = frame_fingerprint(settings.template)
        self.automatic_zone = frame_photo_zone(frame)
        self.automatic_slots = frame_photo_slots(frame)
        saved = frame_placement(settings, self.fingerprint)
        self.manual = saved["zone"] is not None
        self.photo = open_photo(settings.simulation_image) if settings.simulation_image else demo_photo()
        self.photo.thumbnail((1200, 1200))
        self.canvas = FrameCanvas(saved["zone"] or self.automatic_zone)
        self.refresh_timer = QTimer(self)
        self.refresh_timer.setSingleShot(True)
        self.refresh_timer.setInterval(30)
        self.refresh_timer.timeout.connect(self.render)
        self.canvas.zone_edited.connect(self.mark_manual)

        layout = QVBoxLayout(self)
        layout.addWidget(label("Placement de la photo", "title"))
        message = (f"{len(self.automatic_slots)} cases détectées. Le placement automatique utilise une prise par case."
                   if self.automatic_slots else
                   "Glisse le rectangle pour le déplacer. Tire un coin pour le redimensionner.")
        layout.addWidget(label(message, "muted"))
        tools = QHBoxLayout()
        tools.addWidget(button("Tracer une seule zone" if self.automatic_slots else "Tracer une zone",
                               self.canvas.arm_drawing, True))
        tools.addWidget(button("Photo d’essai…", self.choose_photo, True))
        tools.addStretch()
        layout.addLayout(tools)
        layout.addWidget(self.canvas, 1)
        options = QHBoxLayout()
        self.fill = QCheckBox("Remplir avec recadrage")
        self.fill.setToolTip("Décoche cette option pour conserver la photo entière avec des marges si nécessaire.")
        self.fill.setChecked(saved["fill"])
        self.fill.toggled.connect(self.render)
        options.addWidget(self.fill)
        options.addStretch()
        options.addWidget(button("Placement automatique", self.restore_automatic, True))
        layout.addLayout(options)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(button("Annuler", self.reject, True))
        actions.addWidget(button("Appliquer", self.accept))
        layout.addLayout(actions)
        self.render()

    def mark_manual(self):
        self.manual = True
        if not self.refresh_timer.isActive():
            self.refresh_timer.start()

    def placement(self):
        zone = list(self.canvas.zone.getRect()) if self.manual else None
        return {"zone": zone, "fill": self.fill.isChecked()}

    def render(self):
        slots = () if self.manual else self.automatic_slots
        self.canvas.automatic_slots = slots
        if slots:
            result = compose_photos_in_frame([self.photo] * len(slots), self.overlay, slots, self.fill.isChecked())
        else:
            result = compose_in_frame(self.photo, self.overlay, self.canvas.zone.getRect(), self.fill.isChecked())
        self.canvas.set_image(pil_qimage(result))

    def restore_automatic(self):
        self.manual = False
        self.canvas.draw_new = False
        self.canvas.unsetCursor()
        self.canvas.zone = QRectF(*self.automatic_zone)
        self.render()

    def choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "Choisir une photo d’essai", "", "Images (*.jpg *.jpeg *.png)")
        if path:
            try:
                photo = open_photo(path)
                photo.thumbnail((1200, 1200))
                self.photo = photo
                self.render()
            except OSError as exc:
                QMessageBox.warning(self, "Photo illisible", str(exc))
