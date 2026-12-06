"""Profil DS620 testé avec les réponses d'un pilote simulé, sans papier."""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QSizeF
from PySide6.QtGui import QPageSize
from PySide6.QtPrintSupport import QPrinter

from myselfieai.config import Settings
from myselfieai.images import demo_photo
from myselfieai import printing
from myselfieai.settings_ui import SettingsDialog
from test_app import wait_until


def paper(width, height, name):
    return QPageSize(QSizeF(width, height), QPageSize.Unit.Millimeter, name, QPageSize.SizeMatchPolicy.ExactMatch)


def driver(sizes=None, state=QPrinter.PrinterState.Idle, missing=False, name='DP-DS620', model='DP-DS620'):
    return SimpleNamespace(isNull=lambda: missing, printerName=lambda: name, makeAndModel=lambda: model,
                           state=lambda: state, supportedPageSizes=lambda: sizes if sizes is not None else [paper(101.6, 152.4, '4x6')])


@pytest.fixture(autouse=True)
def ds620_driver_info(monkeypatch):
    monkeypatch.setattr(printing, 'queue_info', lambda name: SimpleNamespace(driver='DP-DS620'))


def test_ds620_uses_supported_4x6_and_rejects_missing_media():
    page = printing.photo_page([paper(100, 150, 'metric'), paper(101.6, 152.4, '4x6'),
                               QPageSize(QPageSize.PageSizeId.A4)], dnp=True)
    assert page.size(QPageSize.Unit.Millimeter) == QSizeF(101.6, 152.4)
    with pytest.raises(RuntimeError, match='4 × 6'):
        printing.photo_page([QPageSize(QPageSize.PageSizeId.A4)], dnp=True)


def test_ds620_recognizes_driver_overscan_by_its_exact_media_name():
    landscape = paper(155.93, 104.78, '(6x4)')
    portrait = paper(104.78, 155.93, 'PR (4x6)')
    other = paper(155.93, 117.48, '(6x4.5)')
    assert printing.photo_page([portrait, other, landscape], dnp=True) == landscape
    assert printing.photo_page([other, portrait], dnp=True) == portrait
    with pytest.raises(RuntimeError, match='4 × 6'):
        printing.photo_page([other, paper(155.93, 104.78, 'Personnalisé')], dnp=True)


def test_driver_model_controls_recognition_and_listing(monkeypatch):
    real = driver(name='Borne événement', model='DP-DS620 (A)')
    other = driver(name='DS620 renommée', model='Microsoft IPP Class Driver')
    monkeypatch.setattr(printing, 'queue_info', lambda name: SimpleNamespace(
        driver='DP-DS620 (A)' if name == 'Borne événement' else 'Microsoft IPP Class Driver'))
    monkeypatch.setattr(printing, 'QPrinterInfo', SimpleNamespace(availablePrinters=lambda: [real, other]))
    assert printing.is_ds620(real) and not printing.is_ds620(other)
    assert printing.printer_names() == ['Borne événement']


def test_resolve_ds620_never_substitutes_another_queue(monkeypatch):
    queues = [driver()]
    monkeypatch.setattr(printing, 'ds620_queues', lambda: queues)
    monkeypatch.setattr(printing, 'QPrinterInfo', SimpleNamespace(
        printerInfo=lambda name: next((queue for queue in queues if queue.printerName() == name), driver(missing=True))))
    assert printing.resolve_ds620(Settings()) is queues[0]
    with pytest.raises(RuntimeError, match='coupe 2 pouces'):
        printing.resolve_ds620(Settings(paper_format='strip_cut'))
    alternate = driver(name='Bandes événement')
    queues.append(alternate)
    with pytest.raises(RuntimeError, match='Plusieurs'):
        printing.resolve_ds620(Settings())
    assert printing.resolve_ds620(Settings(printer='Bandes événement', paper_format='strip_cut')) is alternate
    with pytest.raises(RuntimeError, match='introuvable'):
        printing.resolve_ds620(Settings(printer='Autre file mémorisée'))
    queues.clear()
    with pytest.raises(RuntimeError, match='Aucune DNP DS620'):
        printing.resolve_ds620(Settings())


def test_legacy_pdf_profile_does_not_activate_physical_auto_print(tmp_path):
    settings = Settings(printer='PDF (test)', auto_print=True)
    settings.save(tmp_path)
    value = Settings.load(tmp_path)
    assert value.printer == '' and not value.auto_print


def test_driver_diagnostic_does_not_claim_physical_print(monkeypatch):
    monkeypatch.setattr(printing, 'QPrinterInfo', SimpleNamespace(printerInfo=lambda name: driver()))
    text = printing.printer_diagnostic(Settings(printer='DP-DS620'))
    assert 'DNP DS620' in text and '4x6' in text
    assert 'sortie physique à vérifier' in text
    monkeypatch.setattr(printing, 'QPrinterInfo', SimpleNamespace(printerInfo=lambda name: driver(missing=True)))
    with pytest.raises(RuntimeError, match='introuvable'):
        printing.printer_diagnostic(Settings(printer='absente'))


@pytest.mark.parametrize('orientation,kind,native_length_first,qt_orientation', [
    ('portrait', 'photo', False, 'Portrait'),
    ('paysage', 'photo', True, 'Portrait'),
    ('portrait', 'photo', True, 'Landscape'),
    ('portrait', 'strip_cut', True, 'Portrait'),
])
def test_ds620_print_uses_driver_page_one_driver_copy_and_app_copies(
        qt_app, tmp_path, monkeypatch, orientation, kind, native_length_first, qt_orientation):
    printers, pages = [], []

    class Printer:
        PrinterMode, DuplexMode, PrinterState = QPrinter.PrinterMode, QPrinter.DuplexMode, QPrinter.PrinterState

        def __init__(self, mode):
            printers.append(self)

        def setPrinterName(self, name):
            self.name = name

        def printerName(self):
            return self.name

        def isValid(self):
            return True

        def setDocName(self, name):
            pass

        def setResolution(self, value):
            self.dpi = value

        def resolution(self):
            return self.dpi

        def setCopyCount(self, count):
            self.copies = count

        def setDuplex(self, duplex):
            self.duplex = duplex

        def setPageLayout(self, layout):
            self.layout = layout
            return True

        def pageLayout(self):
            return self.layout

        def setFullPage(self, value):
            pass

        def newPage(self):
            pages.append('new')
            return True

        def printerState(self):
            return QPrinter.PrinterState.Idle

    class Painter:
        RenderHint = printing.QPainter.RenderHint

        def begin(self, printer):
            return True

        def setRenderHint(self, hint):
            pass

        def drawImage(self, target, image):
            assert target.width() > 0 and target.height() > 0
            pages.append('image')

        def end(self):
            return True

    monkeypatch.setattr(printing, 'QPrinter', Printer)
    monkeypatch.setattr(printing, 'QPainter', Painter)
    native_page = paper(155.93, 104.78, '(6x4)') if native_length_first else paper(101.6, 152.4, '4x6')
    monkeypatch.setattr(printing, 'QPrinterInfo', SimpleNamespace(printerInfo=lambda name: driver([native_page])))
    photo = tmp_path / 'final.jpg'
    demo_photo().save(photo)
    settings = Settings(printer='DP-DS620', printer_profile='dnp_ds620', copies=2,
                        orientation=orientation, paper_format=kind)
    message = printing.print_image(photo, settings)
    assert 'Travail envoyé' in message and len(printers) == 1
    printer = printers[0]
    assert printer.copies == 1 and printer.dpi == 300 and printer.duplex == QPrinter.DuplexMode.DuplexNone
    assert printer.layout.pageSize() == native_page
    assert printer.layout.orientation().name == qt_orientation
    pixels = printer.layout.fullRectPixels(300)
    assert (pixels.width() > pixels.height()) == (orientation == 'paysage' or kind == 'strip_cut')
    assert pages == (['image', 'image'] if kind == 'strip_cut' else ['image', 'new', 'image'])


def test_driver_error_prevents_printing(qt_app, tmp_path, monkeypatch):
    photo = tmp_path / 'photo.jpg'
    demo_photo().save(photo)
    monkeypatch.setattr(printing, 'QPrinterInfo', SimpleNamespace(printerInfo=lambda name: driver(state=QPrinter.PrinterState.Error)))
    with pytest.raises(RuntimeError, match='pilote signale'):
        printing.print_image(photo, Settings(printer='DP-DS620'))


def test_foreign_driver_cannot_print_with_a_ds620_queue_name_or_saved_profile(qt_app, tmp_path, monkeypatch):
    image = tmp_path / 'final.jpg'
    demo_photo().save(image)
    monkeypatch.setattr(printing, 'queue_info', lambda name: SimpleNamespace(driver='Microsoft IPP Class Driver'))
    monkeypatch.setattr(printing, 'QPrinterInfo', SimpleNamespace(
        printerInfo=lambda name: driver(name=name, model='Microsoft IPP Class Driver')))
    monkeypatch.setattr(printing, 'QPainter', lambda: pytest.fail('Aucun envoi à une autre imprimante'))
    for queue in ('DP-DS620', 'PDF (test)'):
        with pytest.raises(RuntimeError, match='pilote DNP DS620'):
            printing.print_image(image, Settings(printer=queue, printer_profile='dnp_ds620'))


def test_strip_driver_selection_requires_native_paper_or_explicit_ds620_cut_mode():
    settings = Settings(printer='DP-DS620', paper_format='strip')
    with pytest.raises(RuntimeError, match='2inch cut'):
        printing.driver_page(settings, driver())
    page, cut = printing.driver_page(settings, driver([paper(50.8, 152.4, '2x6')]))
    assert not cut and page.size(QPageSize.Unit.Millimeter) == QSizeF(50.8, 152.4)
    settings.paper_format = 'strip_cut'
    page, cut = printing.driver_page(settings, driver())
    assert cut and page.size(QPageSize.Unit.Millimeter) == QSizeF(101.6, 152.4)


@pytest.mark.parametrize('kind,copies,pages,width,height', [
    ('strip', 3, 3, 50, 150), ('strip_cut', 3, 2, 150, 100),
])
def test_strip_pdf_matches_sheet_layout(qt_app, tmp_path, kind, copies, pages, width, height):
    from PySide6.QtPdf import QPdfDocument
    image = tmp_path / 'image.jpg'
    demo_photo().save(image)
    printing.print_image(image, Settings(paper_format=kind, copies=copies, orientation='portrait'),
                         image.with_suffix('.pdf'))
    document = QPdfDocument()
    assert document.load(str(image.with_suffix('.pdf'))) == QPdfDocument.Error.None_
    assert document.pageCount() == pages
    page = document.pagePointSize(0)
    assert page.width() * 25.4 / 72 == pytest.approx(width, abs=0.5)
    assert page.height() * 25.4 / 72 == pytest.approx(height, abs=0.5)
    document.close()


def test_operator_refresh_diagnostic_and_hardware_settings_roundtrip(qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr('myselfieai.settings_ui.data_dir', lambda: tmp_path)
    monkeypatch.setattr('myselfieai.config.data_dir', lambda: tmp_path)
    monkeypatch.setattr('myselfieai.settings_ui.printer_names', lambda: ['DP-DS620'])
    seen = []
    monkeypatch.setattr('myselfieai.settings_ui.printer_diagnostic', lambda settings: seen.append(settings) or 'Pilote trouvé')
    dialog = SettingsDialog(Settings())
    try:
        dialog.refresh_printers()
        assert [dialog.printer.itemData(i) for i in range(dialog.printer.count())] == ['', 'DP-DS620']
        dialog.printer.setCurrentIndex(dialog.printer.findData('DP-DS620'))
        dialog.canon_sdk.setText('C:/SDK Canon/EDSDK_64/Dll')
        dialog.printer_check_button.click()
        wait_until(qt_app, lambda: not dialog.jobs)
        assert seen[0].printer == 'DP-DS620' and seen[0].printer_profile == 'dnp_ds620'
        assert dialog.printer_status.text() == 'Pilote trouvé'
        dialog.save()
        assert dialog.result() == dialog.DialogCode.Accepted
        loaded = Settings.load(tmp_path)
        assert loaded.canon_sdk_dir == 'C:/SDK Canon/EDSDK_64/Dll' and loaded.printer_profile == 'dnp_ds620'
    finally:
        dialog.close()
