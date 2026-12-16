"""Banc de simulation : capture, disque, composition, PDF et relecture des réglages."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
from time import monotonic, sleep

from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication

from myselfieai.camera import SimulationCamera
from myselfieai.config import Settings
from myselfieai.images import jpeg_bytes
from myselfieai.printing import print_image
from myselfieai.workflow import create_session, finish_session, write_print_receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, help='Nouveau dossier de résultats')
    parser.add_argument('--cycles', type=int, default=100)
    parser.add_argument('--hours', type=float, default=0)
    parser.add_argument('--interval', type=float, default=0, help='Secondes entre deux cycles')
    args = parser.parse_args()
    if args.cycles < 1 or args.hours < 0 or args.interval < 0:
        parser.error('Prévoir au moins un cycle et des durées positives ou nulles.')
    args.directory.mkdir(parents=True, exist_ok=False)
    root = args.directory.resolve()
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    os.environ['LOCALAPPDATA'] = str(root / 'app-data')
    app = QApplication([])
    settings = Settings(output_dir=str(root / 'photos'), setup_completed=True)
    settings.save(root)
    reference = sha256(jpeg_bytes(SimulationCamera(settings).capture())).hexdigest()
    start = monotonic()
    captured = printed = 0
    with (root / 'cycles.jsonl').open('w', encoding='utf-8', buffering=1) as journal:
        while captured < args.cycles or monotonic() - start < 3600 * args.hours:
            cycle_start = monotonic()
            loaded = Settings.load(root)
            if loaded != settings:
                raise RuntimeError('Les réglages relus diffèrent des réglages enregistrés.')
            camera = SimulationCamera(loaded)
            try:
                session = create_session(jpeg_bytes(camera.capture()), loaded)
            finally:
                camera.close()
            if sha256(session.original.read_bytes()).hexdigest() != reference:
                raise RuntimeError('Le JPEG sauvegardé ne correspond pas à la capture simulée.')
            captured += 1
            finish_session(session, loaded)
            pdf = session.final.with_suffix('.pdf')
            print_image(session.final, loaded, pdf)
            document = QPdfDocument()
            if document.load(str(pdf)) != QPdfDocument.Error.None_ or document.pageCount() != 1:
                raise RuntimeError('Le PDF généré est illisible ou contient un nombre de pages incorrect.')
            document.close()
            write_print_receipt(session, 'submitted', loaded.printer)
            printed += 1
            app.processEvents()
            journal.write(json.dumps({'cycle': captured, 'session': session.directory.name,
                                      'seconds': round(monotonic() - cycle_start, 3)}) + '\n')
            if captured < args.cycles or monotonic() - start < 3600 * args.hours:
                sleep(min(args.interval, max(0, 3600 * args.hours - (monotonic() - start)))
                      if captured >= args.cycles else args.interval)
    summary = {'captures': captured, 'pdf_verified': printed, 'settings_roundtrips': captured,
               'distinct_sessions': sum(1 for _ in (settings.output_path() / 'Original').glob('*.jpg')),
               'seconds': round(monotonic() - start, 2)}
    (root / 'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    print(summary)


if __name__ == '__main__':
    main()
