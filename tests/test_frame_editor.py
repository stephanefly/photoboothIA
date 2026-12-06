import shutil

import pytest
from PIL import Image
from PySide6.QtCore import QPointF, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from myselfieai.config import Settings
from myselfieai.frame_editor import FrameEditor
from myselfieai.images import compose, frame_fingerprint
from myselfieai.settings_ui import SettingsDialog


def make_frame(path, decoration="gold"):
    overlay = Image.new("RGBA", (300, 450), decoration)
    overlay.paste((0, 0, 0, 0), (30, 45, 270, 405))
    overlay.save(path)


def drag(canvas, start, end):
    rect = canvas.image_rect()

    def screen(point):
        x, y = point
        return QPointF(rect.left() + x * rect.width() / 100, rect.top() + y * rect.height() / 100).toPoint()

    QTest.mousePress(canvas, Qt.MouseButton.LeftButton, pos=screen(start))
    QTest.mouseMove(canvas, screen(end))
    QTest.mouseRelease(canvas, Qt.MouseButton.LeftButton, pos=screen(end))


def test_draw_move_resize_and_restore_automatic(qt_app, tmp_path):
    png = tmp_path / "frame.png"
    make_frame(png)
    editor = FrameEditor(Settings(template=str(png), orientation="portrait"))
    editor.show()
    qt_app.processEvents()
    try:
        assert editor.placement() == {"zone": None, "fill": True}
        editor.canvas.arm_drawing()
        drag(editor.canvas, (20, 20), (65, 65))
        assert editor.placement()["zone"] == pytest.approx([20, 20, 45, 45], abs=0.5)
        drag(editor.canvas, (65, 65), (75, 70))
        assert editor.placement()["zone"] == pytest.approx([20, 20, 55, 50], abs=0.5)
        drag(editor.canvas, (40, 40), (50, 45))
        assert editor.placement()["zone"] == pytest.approx([30, 25, 55, 50], abs=0.6)
        editor.fill.setChecked(False)
        assert editor.placement()["fill"] is False
        editor.restore_automatic()
        assert editor.placement()["zone"] is None
        assert editor.canvas.zone.getRect() == pytest.approx((10, 10, 80, 80))
    finally:
        editor.close()


def test_manual_zone_applies_after_import_and_matches_only_that_png(qt_app, tmp_path, monkeypatch):
    import myselfieai.config as config
    import myselfieai.settings_ui as settings_ui

    root = tmp_path / "local"
    monkeypatch.setattr(config, "data_dir", lambda: root)
    monkeypatch.setattr(settings_ui, "data_dir", lambda: root)
    png = tmp_path / "frame.png"
    make_frame(png)
    dialog = SettingsDialog(Settings(orientation="portrait", output_dir=str(tmp_path / "photos")))
    dialog.template.setText(str(png))
    edit = next(control for control in dialog.findChildren(QPushButton)
                if control.text() == "Régler la zone photo…")
    printing_page, frames_page = dialog.tabs.widget(2), dialog.tabs.widget(3)
    assert dialog.tabs.tabText(3) == "Templates"
    assert frames_page.isAncestorOf(dialog.template) and frames_page.isAncestorOf(edit)
    assert frames_page.isAncestorOf(dialog.preview) and printing_page.isAncestorOf(dialog.paper_format)
    assert "Portrait" in dialog.template_format.text()
    dialog.orientation.setCurrentIndex(dialog.orientation.findData("paysage"))
    assert "Paysage" in dialog.template_format.text()
    dialog.orientation.setCurrentIndex(dialog.orientation.findData("portrait"))

    def configure():
        editor = QApplication.activeModalWidget()
        try:
            editor.canvas.arm_drawing()
            drag(editor.canvas, (25, 20), (75, 80))
            editor.fill.setChecked(True)
        finally:
            editor.accept()

    try:
        QTimer.singleShot(0, configure)
        edit.click()
        dialog.save()
        assert dialog.result() == dialog.DialogCode.Accepted
        assert dialog.value.template != str(png)
        loaded = Settings.load(root)
        key = frame_fingerprint(png)
        assert loaded.frame_layouts[key]["zone"] == pytest.approx([25, 20, 50, 60], abs=0.6)
        photo = Image.new("RGB", (200, 80), "blue")
        result = compose(photo, loaded)
        assert result.getpixel((result.width // 2, result.height // 4)) == (0, 0, 255)
        assert result.getpixel((result.width // 5, result.height // 2)) == (255, 255, 255)

        renamed = tmp_path / "renamed.png"
        shutil.copyfile(png, renamed)
        loaded.template = str(renamed)
        assert compose(photo, loaded).tobytes() == result.tobytes()
        other = tmp_path / "other.png"
        make_frame(other, "green")
        loaded.template = str(other)
        fallback = compose(photo, loaded)
        assert fallback.getpixel((fallback.width // 5, fallback.height // 2)) == (0, 0, 255)
        assert fallback.getpixel((fallback.width // 2, fallback.height // 4)) == (0, 0, 255)
    finally:
        dialog.close()
