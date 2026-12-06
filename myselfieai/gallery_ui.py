"""Galerie opérateur, avec miniatures chargées en arrière-plan."""

from PySide6.QtCore import QSignalBlocker, QSize, Qt, Signal
from PySide6.QtGui import QIcon, QImage, QImageReader, QPixmap
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QListView, QListWidget,
                               QListWidgetItem, QScroller, QVBoxLayout, QWidget)

from .gallery import print_layout, read_gallery
from .widgets import ImageView, button, label, restyle


PAGE_SIZE = 24


def gallery_image(path, limit):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    size = reader.size()
    if max(size.width(), size.height()) > limit:
        reader.setScaledSize(size.scaled(limit, limit, Qt.AspectRatioMode.KeepAspectRatio))
    return reader.read()


def thumbnail(photo):
    image = gallery_image(photo.printable or photo.original, 150)
    if image.isNull() and photo.printable and photo.original:
        image = gallery_image(photo.original, 150)
    return image


class GalleryPage(QWidget):
    reprint_requested = Signal()

    def __init__(self, run_job):
        super().__init__()
        self.run_job = run_job
        self.photos = []
        self.page_photos = []
        self.event_names = {}
        self.page_number = 0
        self.page_count = 0
        self.scan_generation = 0
        self.page_generation = 0
        self.preview_generation = 0
        self.selected_layout = None
        self.showing_original = False
        self.printing = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 10, 0, 8)
        layout.setSpacing(12)
        heading = QHBoxLayout()
        heading.addWidget(label("Galerie", "title"), 1)
        heading.addWidget(label("Événement", "muted"))
        self.events = QComboBox()
        self.events.setAccessibleName("Filtrer par événement")
        self.events.setMinimumSize(280, 48)
        self.events.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.events.currentIndexChanged.connect(self.filter_event)
        heading.addWidget(self.events)
        layout.addLayout(heading)

        columns = QHBoxLayout()
        columns.setSpacing(14)
        sidebar = QVBoxLayout()
        self.thumbnails = QListWidget()
        self.thumbnails.setObjectName("galleryThumbnails")
        self.thumbnails.setAccessibleName("Photos de la galerie")
        self.thumbnails.setViewMode(QListView.ViewMode.IconMode)
        self.thumbnails.setMovement(QListView.Movement.Static)
        self.thumbnails.setResizeMode(QListView.ResizeMode.Adjust)
        self.thumbnails.setUniformItemSizes(True)
        self.thumbnails.setIconSize(QSize(130, 94))
        self.thumbnails.setGridSize(QSize(145, 128))
        self.thumbnails.setMinimumWidth(310)
        self.thumbnails.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        QScroller.grabGesture(self.thumbnails.viewport(), QScroller.ScrollerGestureType.TouchGesture)
        self.thumbnails.currentRowChanged.connect(self.select_photo)
        sidebar.addWidget(self.thumbnails, 1)

        pagination = QHBoxLayout()
        self.previous = button("Précédentes", lambda: self.change_page(-1), True)
        self.next = button("Suivantes", lambda: self.change_page(1), True)
        self.page_label = label("", "muted", True)
        for control in (self.previous, self.next):
            control.setObjectName("galleryPageButton")
        pagination.addWidget(self.previous, 1)
        pagination.addWidget(self.page_label)
        pagination.addWidget(self.next, 1)
        sidebar.addLayout(pagination)
        columns.addLayout(sidebar, 2)

        viewer = QVBoxLayout()
        self.preview = ImageView("Sélectionne une photo.")
        viewer.addWidget(self.preview, 1)
        self.description = label("", "muted")
        self.description.hide()
        viewer.addWidget(self.description)
        self.status = label("", "status")
        self.status.hide()
        viewer.addWidget(self.status)
        actions = QHBoxLayout()
        self.original = button("Original", lambda: self.show_photo(True), True)
        self.tirage = button("Tirage", lambda: self.show_photo(False), True)
        self.original.setObjectName("galleryView")
        self.tirage.setObjectName("galleryView")
        self.reprint = button("Réimprimer", lambda: self.reprint_requested.emit())
        actions.addWidget(self.original)
        actions.addWidget(self.tirage)
        actions.addStretch()
        actions.addWidget(self.reprint)
        viewer.addLayout(actions)
        columns.addLayout(viewer, 3)
        layout.addLayout(columns, 1)
        self.update_actions()

    def load(self, settings):
        self.scan_generation += 1
        generation = self.scan_generation
        self.photos = []
        with QSignalBlocker(self.events):
            self.events.clear()
        self.events.setEnabled(False)
        self.filter_event()
        self.set_placeholder("Chargement de la galerie…")
        self.run_job(lambda: read_gallery(settings),
                     lambda result: self.on_loaded(generation, result),
                     lambda message: self.on_load_failed(generation))

    def on_loaded(self, generation, result):
        if generation != self.scan_generation:
            return
        active, self.event_names, self.photos, unavailable = result
        with QSignalBlocker(self.events):
            self.events.addItem("Tous les événements", None)
            for key, name in self.event_names.items():
                self.events.addItem(name, key)
            if any(photo.event == active for photo in self.photos):
                self.events.setCurrentIndex(self.events.findData(active))
        self.events.setEnabled(True)
        self.filter_event()
        if unavailable:
            self.set_status("Certains dossiers photo sont inaccessibles.", error=True)

    def on_load_failed(self, generation):
        if generation == self.scan_generation:
            self.set_placeholder("Impossible d’ouvrir la galerie.")

    def filter_event(self):
        self.page_number = 0
        self.render_page()

    def change_page(self, offset):
        self.page_number += offset
        self.render_page()

    def render_page(self):
        self.page_generation += 1
        generation = self.page_generation
        event = self.events.currentData()
        photos = [photo for photo in self.photos if event is None or photo.event == event]
        self.page_count = (len(photos) + PAGE_SIZE - 1) // PAGE_SIZE
        start = self.page_number * PAGE_SIZE
        self.page_photos = photos[start:start + PAGE_SIZE]
        with QSignalBlocker(self.thumbnails):
            self.thumbnails.clear()
            for photo in self.page_photos:
                date = photo.taken_at.strftime("%d/%m/%Y · %H:%M")
                item = QListWidgetItem(date)
                item.setSizeHint(QSize(139, 116))
                item.setToolTip(self.event_names[photo.event] + "\n" + date)
                self.thumbnails.addItem(item)
        self.previous.setVisible(self.page_count > 1)
        self.next.setVisible(self.page_count > 1)
        if self.page_count > 1:
            self.page_label.setText(f"{self.page_number + 1} / {self.page_count}")
        else:
            self.page_label.setText(f"{len(photos)} photos" if len(photos) != 1 else "1 photo")
        self.select_photo(-1)
        if not self.page_photos:
            return
        self.thumbnails.setCurrentRow(0)
        page = self.page_photos
        self.run_job(lambda: [thumbnail(photo) for photo in page],
                     lambda images: self.show_thumbnails(generation, images), lambda message: None)

    def show_thumbnails(self, generation, images):
        if generation != self.page_generation:
            return
        for row, image in enumerate(images):
            if not image.isNull():
                pixmap = QPixmap.fromImage(image)
                icon = QIcon(pixmap)
                icon.addPixmap(pixmap, QIcon.Mode.Selected)
                self.thumbnails.item(row).setIcon(icon)

    def current_photo(self):
        row = self.thumbnails.currentRow()
        return self.page_photos[row] if 0 <= row < len(self.page_photos) else None

    def select_photo(self, row):
        self.selected_layout = None
        self.set_status("")
        if row < 0:
            self.preview_generation += 1
            self.description.hide()
            self.set_placeholder("Aucune photo pour cet événement.")
            self.update_actions()
        else:
            photo = self.page_photos[row]
            description = f"{self.event_names[photo.event]} · {photo.taken_at:%d/%m/%Y à %H:%M}"
            if photo.printable is None:
                description += " · Aucun tirage enregistré"
            self.description.setText(description)
            self.description.show()
            self.show_photo(photo.printable is None)

    def show_photo(self, original):
        photo = self.current_photo()
        if photo is None:
            return
        path = photo.original if original else photo.printable
        if path is None:
            return
        self.showing_original = original
        self.preview_generation += 1
        generation = self.preview_generation
        self.set_placeholder("Chargement de la photo…")
        self.update_actions()

        def load():
            image = gallery_image(path, 1600)
            layout = None if original or image.isNull() else print_layout(path, photo.layout)
            return image, layout

        self.run_job(load, lambda result: self.show_preview(generation, result),
                     lambda message: self.show_preview(generation, (QImage(), None)))

    def show_preview(self, generation, result):
        if generation != self.preview_generation:
            return
        image, layout = result
        if not self.showing_original:
            self.selected_layout = layout
        if image.isNull():
            self.set_placeholder("La photo a été déplacée ou est illisible.")
        else:
            self.preview.set_image(image)
        self.update_actions()

    def set_placeholder(self, message):
        self.preview.placeholder = message
        self.preview.set_image(QImage())

    def set_status(self, message, error=False):
        self.status.setText(message)
        self.status.setVisible(bool(message))
        restyle(self.status, "tone", "error" if error else "normal")

    def set_printing(self, printing):
        self.printing = printing
        self.thumbnails.setEnabled(not printing)
        self.events.setEnabled(not printing)
        self.update_actions()

    def update_actions(self):
        photo = self.current_photo()
        available = not self.printing
        self.previous.setEnabled(available and self.page_number > 0)
        self.next.setEnabled(available and self.page_number + 1 < self.page_count)
        self.original.setEnabled(available and photo is not None and photo.original is not None
                                 and not self.showing_original)
        self.tirage.setEnabled(available and photo is not None and photo.printable is not None
                               and self.showing_original)
        restyle(self.original, "activeView", photo is not None and self.showing_original)
        restyle(self.tirage, "activeView", photo is not None and not self.showing_original)
        self.reprint.setEnabled(available and photo is not None and self.selected_layout is not None)
        self.reprint.setToolTip("Aucun tirage enregistré pour cette prise."
                               if photo and photo.printable is None else "")
