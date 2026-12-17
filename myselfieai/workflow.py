"""Classe les JPEG d’un événement et conserve l’original avant tout appel IA."""
import json
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from uuid import uuid4

from PIL import Image

from . import config
from .ai import make_provider
from .images import PRINT_LAYOUT_COMMENT, compose, compose_series, fit_without_crop, open_photo, print_size, rotate_photo


@dataclass
class Session:
    directory: Path
    original: Path
    transformed: Path | None = None
    final: Path | None = None
    ai_error: str = ""
    simulated: bool = False
    ai_details: str = ""
    extra_originals: tuple[Path, ...] = ()
    capture_rotations: tuple[int, ...] = ()
    original_print: Path | None = None

    @property
    def event_directory(self):
        return self.original.parents[1]


def _session_name():
    return datetime.now().strftime("%Y%m%d_%H%M%S_") + uuid4().hex[:12]


def _write_original(original, photo_bytes):
    photo = open_photo(photo_bytes)
    original.parent.mkdir(parents=True, exist_ok=True)
    pending = original.with_suffix(".tmp")
    try:
        if photo_bytes.startswith(b"\xff\xd8"):
            pending.write_bytes(photo_bytes)
        else:
            photo.save(pending, "JPEG", quality=98)
        pending.replace(original)
    finally:
        pending.unlink(missing_ok=True)


def create_session(photo_bytes, settings):
    name = _session_name()
    event = settings.output_path()
    original = event / config.ORIGINALS_FOLDER / f"{name}.jpg"
    _write_original(original, photo_bytes)
    directory = config.data_dir() / "sessions" / name
    directory.mkdir(parents=True, exist_ok=False)
    try:
        (event / config.PRINTS_FOLDER).mkdir(exist_ok=True)
    except OSError:
        logging.warning("Le dossier Prints est indisponible. Original enregistré.")
    return Session(directory, original)


def create_series(captures, settings):
    session = create_session(captures[0][0], settings)
    series_folder = session.original.with_suffix("")
    originals = []
    for index, (photo_bytes, _) in enumerate(captures[1:], 2):
        original = series_folder / f"original-{index}.jpg"
        _write_original(original, photo_bytes)
        originals.append(original)
    session.extra_originals = tuple(originals)
    session.capture_rotations = tuple(rotation for _, rotation in captures)
    return session


def run_style_test(path, settings, key):
    source = Path(path)
    photo_bytes = source.read_bytes()
    photo = open_photo(photo_bytes)
    directory = settings.output_path() / "Essais IA" / _session_name()
    directory.mkdir(parents=True, exist_ok=False)
    original = directory / ("original" + source.suffix.lower())
    original.write_bytes(photo_bytes)
    session = Session(directory, original)
    _transform_photo(session, settings, photo, key, directory / "transformee.jpg")
    return session


def _transform_photo(session, settings, photo, key, target):
    original_size = photo.size
    try:
        photo = make_provider(settings, key).transform(photo, settings.prompt)
        photo = fit_without_crop(photo, original_size)
        pending = target.with_suffix(".tmp")
        try:
            photo.save(pending, "JPEG", quality=92, optimize=True)
            pending.replace(target)
        finally:
            pending.unlink(missing_ok=True)
        session.transformed = target
        session.simulated = settings.ai_provider == "simulation"
    except Exception as exc:
        session.ai_error = str(exc) or "La transformation IA a échoué."
        session.ai_details = getattr(exc, "details", "")
        if session.ai_details:
            try:
                (session.directory / "diagnostic_ia.txt").write_text(session.ai_details, encoding="utf-8")
            except OSError:
                logging.warning("Diagnostic IA non enregistré")
        logging.warning("Transformation IA interrompue (%s)", type(exc).__name__)
        return None
    return photo


def finish_session(session, settings, manga=False, key="", keep_original=False):
    session.ai_error = ""
    session.ai_details = ""
    originals = (session.original, *session.extra_originals)
    rotations = session.capture_rotations or (settings.capture_rotation(),)
    photos = []
    original_photos = []
    transform = manga and not keep_original
    print_original = transform and settings.print_original_with_ai
    session.original_print = None
    maximum = max(print_size(settings))
    for index, (original, rotation) in enumerate(zip(originals, rotations, strict=True), 1):
        photo = rotate_photo(open_photo(original), rotation)
        if print_original:
            original_photo = photo.copy()
            if session.extra_originals:
                original_photo.thumbnail((maximum, maximum), Image.Resampling.LANCZOS)
            original_photos.append(original_photo)
        if transform:
            target = session.directory / (f"manga-{index}.jpg" if session.extra_originals else "manga.jpg")
            if session.extra_originals and target.is_file():
                photo = open_photo(target)
            else:
                photo = _transform_photo(session, settings, photo, key, target)
                if photo is None:
                    return session
        if session.extra_originals:
            photo.thumbnail((maximum, maximum), Image.Resampling.LANCZOS)
        photos.append(photo)
    if original_photos:
        original_print = session.directory / config.PRINTS_FOLDER / f"{session.original.stem}-original.jpg"
        save_print(original_photos, settings, original_print)
        session.original_print = original_print
    target = session.event_directory / config.PRINTS_FOLDER / session.original.name
    save_print(photos, settings, target)
    session.final = target
    return session


def save_print(photos, settings, target):
    final = compose_series(photos, settings) if len(photos) > 1 else compose(photos[0], settings)
    final.thumbnail(print_size(settings), Image.Resampling.LANCZOS)
    target.parent.mkdir(parents=True, exist_ok=True)
    pending = target.with_suffix(".tmp")
    try:
        layout = f"{settings.paper_format} {settings.orientation}".encode("ascii")
        final.save(pending, "JPEG", quality=95, optimize=True, dpi=(300, 300),
                   comment=PRINT_LAYOUT_COMMENT + layout)
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)


def write_print_receipt(session, status, target):
    """Trace locale ; 'submitted' n'est jamais une confirmation physique."""
    receipt = {"date": datetime.now().isoformat(), "status": status, "target": target}
    (session.directory / "impression.json").write_text(json.dumps(receipt, ensure_ascii=False), encoding="utf-8")
