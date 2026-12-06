"""Composition et impression partagées via Qt, Windows et CUPS."""
from pathlib import Path
import re
import sys

from PySide6.QtCore import QMarginsF, QRectF, QSizeF
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QTransform
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo

from .config import LEGACY_PRINTS_FOLDER, PRINTS_FOLDER
from .windows_printing import queue_info, queue_summary
from . import platforms

DNP_DRIVER_URL = 'https://dnpphoto.eu/fr/telechargements/'


def is_ds620(info):
    if info.isNull():
        return False
    if platforms.is_linux():
        from .platforms.linux.printing import is_ds620 as matches_cups_model
        return matches_cups_model(info)
    if sys.platform == 'win32':
        queue = queue_info(info.printerName())
        model = queue.driver if queue is not None else ''
    else:
        model = info.makeAndModel()
    normalized = ''.join(c for c in model.casefold() if c.isalnum())
    return re.fullmatch(r'(?:dnp)?(?:dp)?ds620a?', normalized) is not None


def ds620_queues():
    return [info for info in QPrinterInfo.availablePrinters() if is_ds620(info)]


def resolve_ds620(settings):
    if settings.printer:
        info = QPrinterInfo.printerInfo(settings.printer)
        if info.isNull():
            raise RuntimeError('File DNP DS620 sélectionnée introuvable. Actualiser les imprimantes.')
        if not is_ds620(info):
            raise RuntimeError('La file sélectionnée ne possède pas de pilote DNP DS620. Choisir une DNP DS620 dans Impression.')
        return info
    queues = ds620_queues()
    if not queues:
        driver = 'la file CUPS/Gutenprint' if platforms.is_linux() else 'le pilote Windows'
        raise RuntimeError(f'Aucune DNP DS620 détectée. Vérifier la connexion et {driver}.')
    if settings.paper_format == 'strip_cut':
        raise RuntimeError('Sélectionner la file DNP DS620 configurée pour la coupe 2 pouces.')
    if len(queues) != 1:
        raise RuntimeError('Plusieurs DNP DS620 détectées. Sélectionner la file voulue dans Impression.')
    return queues[0]


def photo_page(sizes, dnp=False, strip=False, declared=False):
    """Choisit le papier déclaré, ou le format PDF correspondant."""
    fmt = '5 × 15 cm' if strip else '10 × 15 cm'
    nominal = (50, 150) if strip else (100, 150)
    target = (nominal[0] * 1.016, 152.4) if dnp else nominal
    compatible = []
    for page in sizes:
        mm = page.size(QPageSize.Unit.Millimeter)
        short, long = sorted((mm.width(), mm.height()))
        matches_nominal = abs(short - nominal[0]) < 3 and abs(long - nominal[1]) < 4
        named_dnp_photo = standard_dnp_photo = False
        if dnp and not strip:
            # Le pilote DNP déclare le canevas avec débord (env. 105 × 156 mm).
            label = ''.join(c for c in page.name().casefold().replace('×', 'x')
                            if not c.isspace() and c not in '()')
            standard_dnp_photo = label in {'6x4', '4x6'}
            named_dnp_photo = (standard_dnp_photo or label in {'pr4x6', 'pr6x4'}) and (
                abs(short - target[0]) < 5 and abs(long - target[1]) < 5)
        if matches_nominal or named_dnp_photo:
            distance = abs(short - target[0]) + abs(long - target[1])
            compatible.append((not standard_dnp_photo, distance, page))
    if compatible:
        return min(compatible, key=lambda item: item[:2])[2]
    if dnp and not strip:
        raise RuntimeError('Format 4 × 6 / 10 × 15 introuvable pour la file DS620 sélectionnée. Vérifier le format dans ses préférences.')
    if declared:
        hint = ' ou configurer une file DS620 dédiée avec « 2inch cut »' if dnp else ''
        raise RuntimeError('Le pilote ne déclare pas de papier 5 × 15 cm. Sélectionner un pilote compatible' + hint + '.')
    return QPageSize(QSizeF(*nominal), QPageSize.Unit.Millimeter, fmt, QPageSize.SizeMatchPolicy.ExactMatch)


def driver_page(settings, info):
    sizes = info.supportedPageSizes()
    if settings.paper_format == 'strip':
        return photo_page(sizes, dnp=True, strip=True, declared=True), False
    return photo_page(sizes, dnp=True), settings.paper_format == 'strip_cut'


def printer_diagnostic(settings):
    info = resolve_ds620(settings)
    name = info.printerName()
    page, cut = driver_page(settings, info)
    mm = page.size(QPageSize.Unit.Millimeter)
    extra = '\nBandes par paire sur 4 × 6. Vérifier la coupe 2 pouces dans les préférences de cette file.' if cut else ''
    if sys.platform == 'win32':
        extra += '\n' + queue_summary(name)
    return (f'{name} · DNP DS620'
            f'\nPapier : {page.name()} ({mm.width():.1f} × {mm.height():.1f} mm). État pilote : {info.state().name}.'
            '\nPilote détecté ; connexion USB, ruban, papier et sortie physique à vérifier sur la borne.' + extra)


def printer_names():
    return [info.printerName() for info in ds620_queues()]


def draw_fitted(painter, image, area):
    scale = min(area.width() / image.width(), area.height() / image.height())
    width, height = image.width() * scale, image.height() * scale
    target = QRectF(area.x() + (area.width() - width) / 2, area.y() + (area.height() - height) / 2,
                    width, height)
    painter.drawImage(target, image)


def print_image(path, settings, pdf_path=None):
    settings.validate()
    image = QImage(str(path))
    if image.isNull():
        raise RuntimeError("L’image à imprimer est introuvable ou invalide.")
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    is_pdf = pdf_path is not None
    if is_pdf:
        output = Path(pdf_path)
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(output))
    else:
        info = resolve_ds620(settings)
        if info.state() in {QPrinter.PrinterState.Error, QPrinter.PrinterState.Aborted}:
            raise RuntimeError('Le pilote signale une erreur imprimante. Vérifier la file, le papier, le ruban et la connexion USB.')
        name = info.printerName()
        printer.setPrinterName(name)
        if not printer.isValid() or printer.printerName() != name:
            raise RuntimeError("Impossible de sélectionner la file DNP DS620.")
    source = Path(path)
    document_name = source.stem if source.parent.name in {PRINTS_FOLDER, LEGACY_PRINTS_FOLDER} else source.parent.name
    printer.setDocName("MySelfieBooth — " + document_name)
    printer.setResolution(300)
    printer.setCopyCount(1)  # Les copies sont gérées une seule fois par la boucle ci-dessous.
    printer.setDuplex(QPrinter.DuplexMode.DuplexNone)
    if is_pdf:
        cut = settings.paper_format == 'strip_cut'
        page = photo_page((), strip=settings.paper_format == 'strip')
    else:
        page, cut = driver_page(settings, info)
    landscape = settings.orientation == "paysage"
    width, height = page.size(QPageSize.Unit.Point).toTuple()
    # Qt inverse les axes en mode Paysage, même si le papier du pilote est déjà horizontal.
    swap_axes = (width > height) != (landscape or cut)
    orientation = QPageLayout.Orientation.Landscape if swap_axes else QPageLayout.Orientation.Portrait
    if not printer.setPageLayout(QPageLayout(page, orientation, QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)):
        raise RuntimeError("Le pilote refuse le format sélectionné. Vérifier ses préférences.")
    # Rester dans la zone imprimable ; les marges matérielles peuvent subsister.
    printer.setFullPage(False)
    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError("Impossible de démarrer l’impression.")
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        bands_per_page = 2 if cut else 1
        if cut and not landscape:
            image = image.transformed(QTransform().rotate(90))
        for copy in range(0, settings.copies, bands_per_page):
            if copy and not printer.newPage():
                raise RuntimeError("Le pilote refuse la copie suivante. Vérifier la file d’impression avant de relancer.")
            page_rect = printer.pageLayout().paintRectPixels(printer.resolution())
            band_height = page_rect.height() / bands_per_page
            for band in range(min(bands_per_page, settings.copies - copy)):
                draw_fitted(painter, image, QRectF(0, band * band_height, page_rect.width(), band_height))
    finally:
        ended = painter.end()
    if not ended or printer.printerState() in {QPrinter.PrinterState.Error, QPrinter.PrinterState.Aborted}:
        raise RuntimeError("Échec signalé par le pilote. Vérifier la file avant de réimprimer.")
    if is_pdf:
        if not output.exists() or output.stat().st_size == 0:
            raise RuntimeError("Le PDF de test n’a pas été créé.")
        return "PDF créé : " + str(output)
    return "Travail envoyé à l’imprimante. Vérifier la sortie papier."
