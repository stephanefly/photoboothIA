"""Impression via les pilotes Qt/Windows, ou PDF pour le banc de test."""
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSizeF
from PySide6.QtGui import QImage, QPageLayout, QPageSize, QPainter
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo


PDF_PRINTER = "PDF (test)"


def printer_names():
    return [PDF_PRINTER] + [p.printerName() for p in QPrinterInfo.availablePrinters()]


def print_image(path, settings, pdf_path=None):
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
        printer.setPrinterName(settings.printer)
        if not printer.isValid():
            raise RuntimeError("Imprimante indisponible.")
    printer.setDocName("MySelfieBooth — " + Path(path).parent.name)
    printer.setResolution(300)
    page = QPageSize(QSizeF(100, 150), QPageSize.Unit.Millimeter, "10 × 15 cm", QPageSize.SizeMatchPolicy.ExactMatch)
    if not is_pdf:
        # Beaucoup de pilotes DNP exposent le 4 × 6 pouces (101,6 × 152,4 mm).
        compatible = []
        for supported in info.supportedPageSizes():
            mm = supported.size(QPageSize.Unit.Millimeter)
            short, long = sorted((mm.width(), mm.height()))
            if abs(short - 100) < 3 and abs(long - 150) < 4:
                compatible.append((abs(short - 100) + abs(long - 150), supported))
        if compatible:
            page = min(compatible, key=lambda item: item[0])[1]
    orientation = QPageLayout.Orientation.Landscape if settings.orientation == "paysage" else QPageLayout.Orientation.Portrait
    if not printer.setPageLayout(QPageLayout(page, orientation, QMarginsF(0, 0, 0, 0), QPageLayout.Unit.Millimeter)):
        raise RuntimeError("Le pilote refuse le format 10 × 15 cm. Vérifier ses préférences.")
    # Rester dans la zone imprimable ; les marges matérielles peuvent subsister.
    printer.setFullPage(False)
    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError("Impossible de démarrer l’impression.")
    try:
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        for copy in range(settings.copies):
            if copy and not printer.newPage():
                raise RuntimeError("Le pilote refuse la copie suivante. Vérifier la file d’impression avant de relancer.")
            area = printer.pageLayout().paintRectPixels(printer.resolution())
            scale = min(area.width() / image.width(), area.height() / image.height())
            width, height = image.width() * scale, image.height() * scale
            target = QRectF((area.width() - width) / 2, (area.height() - height) / 2, width, height)
            painter.drawImage(target, image)
    finally:
        ended = painter.end()
    if not ended or printer.printerState() in {QPrinter.PrinterState.Error, QPrinter.PrinterState.Aborted}:
        raise RuntimeError("Échec signalé par le pilote. Vérifier la file avant de réimprimer.")
    if is_pdf:
        if not output.exists() or output.stat().st_size == 0:
            raise RuntimeError("Le PDF de test n’a pas été créé.")
        return "PDF créé : " + str(output)
    return "Travail envoyé à l’imprimante. Vérifier la sortie papier."
