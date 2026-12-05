"""Une session = un dossier unique. L'original est écrit AVANT tout appel IA."""
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from .ai import make_provider
from .images import compose, fit_without_crop, open_photo, rotate_photo


@dataclass
class Session:
    directory: Path
    original: Path
    transformed: Path | None = None
    final: Path | None = None
    ai_error: str = ""
    simulated: bool = False
    ai_details: str = ""


def create_session(photo_bytes, settings):
    name = datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid4().hex[:12]
    directory = settings.output_path() / name
    directory.mkdir(parents=True, exist_ok=False)
    original = directory / "original.jpg"
    photo = open_photo(photo_bytes)
    pending = directory / "original.tmp"
    if photo_bytes.startswith(b"\xff\xd8"):
        pending.write_bytes(photo_bytes)
    else:
        photo.save(pending, "JPEG", quality=98)
    pending.replace(original)
    return Session(directory, original)


def finish_session(session, settings, manga=False, key="", keep_original=False):
    photo = rotate_photo(open_photo(session.original), settings.capture_rotation())
    original_size = photo.size
    session.ai_error = ""
    session.ai_details = ""
    if manga and not keep_original:
        try:
            photo = make_provider(settings, key).transform(photo, settings.prompt)
            photo = fit_without_crop(photo, original_size)
            session.transformed = session.directory / "manga.png"
            photo.save(session.transformed)
            session.simulated = settings.ai_provider == "simulation"
        except Exception as exc:
            session.ai_error = str(exc)
            session.ai_details = getattr(exc, "details", "")
            if session.ai_details:
                try:
                    (session.directory / "diagnostic_ia.txt").write_text(session.ai_details, encoding="utf-8")
                except OSError:
                    logging.warning("Diagnostic IA non enregistré")
            logging.warning("Transformation IA interrompue (%s)", type(exc).__name__)
            return session
    final = compose(photo, settings)
    session.final = session.directory / "impression.jpg"
    final.save(session.final, quality=98, dpi=(300, 300))
    return session


def write_print_receipt(session, status, target):
    """Trace locale ; 'submitted' n'est jamais une confirmation physique."""
    receipt = {"date": datetime.now().isoformat(), "status": status, "target": target}
    (session.directory / "impression.json").write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
