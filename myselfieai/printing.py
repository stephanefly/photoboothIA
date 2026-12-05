"""Impression via les pilotes Qt/Windows, ou PDF pour le banc de test."""
from pathlib import Path
import sys

from PySide6.QtCore import QMarginsF, QRectF, QSizeF
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter, QTransform
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo


PDF_PRINTER = "PDF (test)"
DNP_DRIVER_URL = 'https://dnpphoto.eu/fr/telechargements/'


def is_ds620(settings, info):
    if settings.printer_profile == 'dnp_ds620':
        return True
    name = ''.join(c for c in (settings.printer + info.description()).casefold() if c.isalnum())
    return settings.printer_profile == 'auto' and 'ds620' in name


def photo_page(sizes, dnp=False, strip=False, declared=False):
    """Choisit le papier déclaré, ou le format PDF correspondant."""
    fmt = '5 × 15 cm' if strip else '10 × 15 cm'
    nominal = (50, 150) if strip else (100, 150)
    target = (nominal[0] * 1.016, 152.4) if dnp else nominal
    compatible = []
    for page in sizes:
        mm = page.size(QPageSize.Unit.Millimeter)
        short, long = sorted((mm.width(), mm.height()))
        if abs(short - nominal[0]) < 3 and abs(long - nominal[1]) < 4:
            compatible.append((abs(short - target[0]) + abs(long - target[1]), page))
    if compatible:
        return min(compatible, key=lambda item: item[0])[1]
    if dnp and not strip:
        raise RuntimeError('Le pilote DS620 ne propose pas de papier 4 × 6 / 10 × 15. Installer le pilote officiel Windows 11 et vérifier le média chargé.')
    if declared:
        hint = ' ou configurer une file DS620 dédiée avec « 2inch cut »' if dnp else ''
        raise RuntimeError('Le pilote ne déclare pas de papier 5 × 15 cm. Sélectionner un pilote compatible' + hint + '.')
    return QPageSize(QSizeF(*nominal), QPageSize.Unit.Millimeter, fmt, QPageSize.SizeMatchPolicy.ExactMatch)


def driver_page(settings, info):
    dnp = is_ds620(settings, info)
    sizes = info.supportedPageSizes()
    if settings.paper_format == 'photo':
        return photo_page(sizes, dnp), False
    if settings.paper_format == 'strip_cut':
        if not dnp:
            raise RuntimeError('La coupe 2 pouces nécessite une file d’impression DS620 dédiée.')
        return photo_page(sizes, dnp=True), True
    return photo_page(sizes, dnp, strip=True, declared=True), False


def printer_diagnostic(settings):
    if settings.printer == PDF_PRINTER:
        return 'PDF (test) : aucune imprimante physique sélectionnée.'
    info = QPrinterInfo.printerInfo(settings.printer)
    if info.isNull():
        raise RuntimeError('Imprimante introuvable. Installer le pilote, puis Actualiser les imprimantes.')
    dnp = is_ds620(settings, info)
    page, cut = driver_page(settings, info)
    mm = page.size(QPageSize.Unit.Millimeter)
    extra = '\nBandes par paire sur 4 × 6. Vérifier la coupe 2 pouces dans les préférences de cette file.' if cut else ''
    if sys.platform == 'win32':
        from .windows_printing import queue_summary
        extra += '\n' + queue_summary(settings.printer)
    return (f'{settings.printer} · profil {"DNP DS620" if dnp else "standard"}'
            f'\nPapier : {page.name()} ({mm.width():.1f} × {mm.height():.1f} mm). État pilote : {info.state().name}.'
            '\nPilote détecté ; connexion USB, ruban, papier et sortie physique à vérifier sur la borne.' + extra)


def printer_names():
    return [PDF_PRINTER] + [p.printerName() for p in QPrinterInfo.availablePrinters()]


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
    is_pdf = settings.printer == PDF_PRINTER
    if is_pdf:
        output = Path(pdf_path or Path(path).with_suffix(".pdf"))
        printer.setOutputFormat(QPrinter.OutputFormat.PdfFormat)
        printer.setOutputFileName(str(output))
    else:
        info = QPrinterInfo.printerInfo(settings.printer)
        if info.isNull():
            raise RuntimeError("Imprimante introuvable. Vérifier le pilote et le nom dans les paramètres.")
        if info.state() in {QPrinter.PrinterState.Error, QPrinter.PrinterState.Aborted}:
            raise RuntimeError('Le pilote signale une erreur imprimante. Vérifier la file, le papier, le ruban et la connexion USB.')
        printer.setPrinterName(settings.printer)
        if not printer.isValid():
            raise RuntimeError("Imprimante indisponible.")
    printer.setDocName("MySelfieBooth — " + Path(path).parent.name)
    printer.setResolution(300)
    printer.setCopyCount(1)  # Les copies sont gérées une seule fois par la boucle ci-dessous.
    printer.setDuplex(QPrinter.DuplexMode.DuplexNone)
    if is_pdf:
        cut = settings.paper_format == 'strip_cut'
        page = photo_page((), strip=settings.paper_format == 'strip')
    else:
        page, cut = driver_page(settings, info)
    landscape = settings.orientation == "paysage"
    orientation = QPageLayout.Orientation.Landscape if landscape or cut else QPageLayout.Orientation.Portrait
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
