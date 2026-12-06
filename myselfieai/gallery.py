"""Retrouve les prises du photobooth et le tirage associé sur disque."""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import re

from PIL import Image

from .config import LEGACY_ORIGINALS_FOLDER, LEGACY_PRINTS_FOLDER, ORIGINALS_FOLDER, PRINTS_FOLDER, data_dir
from .images import PRINT_LAYOUT_COMMENT


_CAPTURE_NAME = re.compile(r"(\d{8}_\d{6})_[0-9a-f]{12}", re.IGNORECASE)


@dataclass(frozen=True)
class GalleryPhoto:
    event: str
    taken_at: datetime
    original: Path | None
    printable: Path | None
    layout: tuple[str, str]  # format du papier, orientation


def capture_date(name):
    match = _CAPTURE_NAME.fullmatch(name)
    if match:
        try:
            return datetime.strptime(match[1], "%Y%m%d_%H%M%S")
        except ValueError:
            return None
    return None


def directory_contents(path):
    try:
        return list(path.iterdir())
    except (FileNotFoundError, NotADirectoryError):
        return []


def captures_in(directory, layout):
    sides = []
    for folder_names in ((LEGACY_ORIGINALS_FOLDER, ORIGINALS_FOLDER), (LEGACY_PRINTS_FOLDER, PRINTS_FOLDER)):
        files = {}
        for folder_name in folder_names:
            for path in directory_contents(directory / folder_name):
                if path.suffix.casefold() in {".jpg", ".jpeg"}:
                    taken_at = capture_date(path.stem)
                    if taken_at is not None and path.is_file():
                        files[path.stem.casefold()] = (taken_at, path)
        sides.append(files)
    originals, prints = sides
    for stem in originals.keys() | prints.keys():
        taken_at, original = originals.get(stem, (None, None))
        date_of_print, printable = prints.get(stem, (None, None))
        yield GalleryPhoto(str(directory), taken_at or date_of_print, original, printable, layout)


def read_gallery(settings):
    active = settings.output_path()
    fallback = (settings.paper_format, settings.orientation)
    events = {event.output_path(): (event.name, (event.paper_format, event.orientation))
              for event in settings.events.values()}
    name = settings.events[settings.active_event].name if settings.events else active.name
    events[active] = (name, fallback)
    roots = dict.fromkeys([data_dir() / "photos", *(folder.parent for folder in events)])
    labels = {str(folder): name for folder, (name, _) in events.items()}
    photos = []
    unavailable = False
    for folder, (_, layout) in events.items():
        try:
            photos.extend(captures_in(folder, layout))
        except OSError:
            unavailable = True
    for root in roots:
        try:
            folders = directory_contents(root)
        except OSError:
            unavailable = True
            continue
        for folder in folders:
            if folder in events:
                continue
            try:
                if not folder.is_dir():
                    continue
                taken_at = capture_date(folder.name)
                if taken_at:
                    original = folder / "original.jpg"
                    printable = folder / "impression.jpg"
                    original = original if original.is_file() else None
                    printable = printable if printable.is_file() else None
                    if original or printable:
                        photos.append(GalleryPhoto("legacy", taken_at, original, printable, fallback))
                        labels["legacy"] = "Anciennes sessions"
                else:
                    archived = list(captures_in(folder, fallback))
                    if archived:
                        labels[str(folder)] = folder.name
                        photos.extend(archived)
            except OSError:
                unavailable = True
    photos.sort(key=lambda photo: (photo.taken_at, str(photo.original or photo.printable)), reverse=True)
    return str(active), labels, photos, unavailable


def print_layout(path, fallback):
    """Lit le format du tirage. Les anciennes photos gardent un choix modifiable."""
    with Image.open(path) as image:
        comment = image.info.get("comment", b"")
        width, height = image.size
    match = (re.fullmatch(re.escape(PRINT_LAYOUT_COMMENT) + rb"(photo|strip|strip_cut) (paysage|portrait)", comment)
             if isinstance(comment, bytes) else None)
    if match:
        return tuple(part.decode("ascii") for part in match.groups()), True
    ratio = max(width, height) / min(width, height)
    paper = fallback[0]
    if abs(ratio - 3) < 0.06 and paper == "photo":
        paper = "strip"
    elif abs(ratio - 1.5) < 0.04 and min(width, height) >= 900:
        paper = "photo"
    orientation = "paysage" if width > height else "portrait" if width < height else fallback[1]
    return (paper, orientation), False
