"""Génère les aperçus de la vraie interface Qt et un cadre PNG d'exemple."""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtWidgets import QApplication

from myselfieai.app import BoothWindow
from myselfieai.ai_test_ui import AITestDialog
from myselfieai.config import Settings
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.printing import print_image
from myselfieai.settings_ui import SettingsDialog
from myselfieai.setup_ui import QuickSetupDialog
from myselfieai.widgets import STYLESHEET
from myselfieai.workflow import create_session, finish_session


def main():
    root = Path(__file__).resolve().parents[1]
    examples = root / "exemples"
    examples.mkdir(exist_ok=True)
    os.environ["LOCALAPPDATA"] = str(examples / "sessions" / "app-data")
    frame = Image.new("RGBA", (1800, 1200), (0, 0, 0, 0))
    draw = ImageDraw.Draw(frame)
    draw.rectangle((0, 0, 1799, 1199), outline="#73e5ce", width=22)
    draw.rectangle((0, 1050, 1800, 1200), fill="#101725")
    draw.text((60, 1095), "MYSELFIEBOOTH  /  VOTRE INSTANT", font=ImageFont.load_default(size=40), fill="white")
    frame.save(examples / "cadre_paysage.png")
    portrait = Image.new("RGBA", (1200, 1800), (0, 0, 0, 0))
    portrait_draw = ImageDraw.Draw(portrait)
    portrait_draw.rectangle((0, 0, 1199, 1799), outline="#73e5ce", width=22)
    portrait_draw.rectangle((0, 1650, 1200, 1800), fill="#101725")
    portrait_draw.text((50, 1705), "MYSELFIEBOOTH  /  VOTRE INSTANT", font=ImageFont.load_default(size=34), fill="white")
    portrait.save(examples / "cadre_portrait.png")
    demo_photo().save(examples / "photo_demo.jpg", quality=94)
    app = QApplication.instance() or QApplication([])
    app.setStyleSheet(STYLESHEET)
    settings = Settings(template=str(examples / "cadre_paysage.png"), output_dir=str(examples / "sessions"))
    window = BoothWindow(settings)
    window.resize(1280, 850)
    window.show()
    app.processEvents()
    window.grab().save(str(examples / "apercu_accueil.png"))
    window.begin()
    app.processEvents()
    window.grab().save(str(examples / "apercu_choix.png"))
    window.manga = True
    window.start_processing()
    session = create_session(jpeg_bytes(demo_photo()), settings)
    finish_session(session, settings, manga=True)
    window.on_processed(session)
    app.processEvents()
    window.grab().save(str(examples / "apercu_resultat.png"))
    if not (examples / "impression_test.pdf").exists():
        print_image(session.final, settings, examples / "impression_test.pdf")
    window.close()
    operator = SettingsDialog(settings)
    operator.show()
    operator.tabs.setCurrentIndex(0)
    operator.camera.setCurrentIndex(operator.camera.findData('canon'))
    app.processEvents()
    operator.grab().save(str(examples / 'apercu_camera.png'))
    operator.camera.setCurrentIndex(operator.camera.findData('simulation'))
    operator.tabs.setCurrentIndex(1)
    app.processEvents()
    operator.grab().save(str(examples / 'apercu_impression.png'))
    operator.tabs.setCurrentIndex(2)
    app.processEvents()
    operator.grab().save(str(examples / "apercu_parametres.png"))
    operator.tabs.setCurrentIndex(3)
    app.processEvents()
    operator.grab().save(str(examples / "apercu_style_manga.png"))
    operator.tabs.setCurrentIndex(2)
    operator.provider.setCurrentIndex(operator.provider.findData("local"))
    app.processEvents()
    operator.grab().save(str(examples / "apercu_ia_locale.png"))
    operator.close()
    ai_settings = Settings(ai_provider="openai")
    ai_dialog = AITestDialog(ai_settings, "")
    ai_dialog.show()
    app.processEvents()
    ai_dialog.grab().save(str(examples / "apercu_test_ia.png"))
    ai_dialog.close()
    setup = QuickSetupDialog(Settings())
    setup.resize(900, 650)
    setup.show()
    deadline = time.monotonic() + 30
    while setup.report is None or setup.job is not None:
        app.processEvents()
        if time.monotonic() > deadline:
            raise RuntimeError("La recherche matérielle n'a pas terminé pour l'aperçu.")
        time.sleep(0.01)
    app.processEvents()
    setup.grab().save(str(examples / "apercu_installation.png"))
    setup.close()
    print("Aperçus Qt et PDF générés dans", examples)


if __name__ == "__main__":
    main()
