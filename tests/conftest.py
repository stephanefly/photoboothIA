import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication


@pytest.fixture(autouse=True)
def isolate_app_data(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "app-data"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "app-data"))


@pytest.fixture(scope="session")
def qt_app():
    app = QApplication.instance() or QApplication([])
    return app


@pytest.fixture
def print_to_test_pdf(monkeypatch):
    from myselfieai.printing import print_image

    def export(path, settings):
        return print_image(path, settings, path.with_suffix(".pdf"))

    monkeypatch.setattr("myselfieai.app.print_image", export)
    monkeypatch.setattr("myselfieai.settings_ui.print_image", export)
