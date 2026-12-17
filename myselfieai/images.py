"""Composer le tirage et appliquer le cadre PNG choisi."""
from hashlib import file_digest
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont, ImageOps


PRINT_LAYOUT_COMMENT = b"MySelfieAI print layout: "


def open_photo(source):
    with Image.open(BytesIO(source) if isinstance(source, bytes) else source) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def rotate_photo(photo, clockwise):
    return photo.rotate(-clockwise, expand=True) if clockwise else photo


def validate_template(path):
    with Image.open(path) as image:
        if image.format != "PNG" or "A" not in image.getbands():
            raise ValueError("Importer un PNG avec un canal de transparence.")
        if image.getchannel("A").getextrema()[0] == 255:
            raise ValueError("Ce PNG est opaque : la photo serait entièrement cachée.")
        return image.convert("RGBA")


def fit_without_crop(photo, size):
    """Même canevas demandé, proportions conservées, marges blanches si nécessaire."""
    return ImageOps.pad(photo.convert("RGB"), size, method=Image.Resampling.LANCZOS, color="white")


def frame_photo_zone(frame):
    """Repère l’ouverture quand la transparence forme un seul rectangle."""
    transparent = frame.getchannel("A").point(lambda value: 255 if value <= 16 else 0)
    box = transparent.getbbox()
    if box is None:
        return (0, 0, 100, 100)
    left, top, right, bottom = box
    width, height = right - left, bottom - top
    if transparent.crop(box).histogram()[255] < 0.98 * width * height:
        return (0, 0, 100, 100)
    return (100 * left / frame.width, 100 * top / frame.height,
            100 * width / frame.width, 100 * height / frame.height)


def frame_photo_slots(frame):
    from cv2 import connectedComponentsWithStats
    from numpy import asarray

    mask = frame.getchannel("A").point(lambda value: int(value <= 16))
    _, _, stats, _ = connectedComponentsWithStats(asarray(mask), connectivity=4)
    boxes = []
    for x, y, width, height, area in stats[1:].tolist():
        if area < frame.width * frame.height * 0.01:
            continue
        if area < 0.98 * width * height:
            return ()
        boxes.append((x, y, width, height))
    if len(boxes) < 2:
        return ()
    ordered = []
    boxes.sort(key=lambda box: box[1])
    while boxes:
        top = boxes[0][1]
        row = [box for box in boxes if box[1] - top <= frame.height * 0.02]
        ordered.extend(sorted(row, key=lambda box: box[0]))
        del boxes[:len(row)]
    return tuple((100 * x / frame.width, 100 * y / frame.height,
                  100 * width / frame.width, 100 * height / frame.height)
                 for x, y, width, height in ordered)


def frame_fingerprint(path):
    with open(path, "rb") as png:
        return file_digest(png, "sha256").hexdigest()


def print_size(settings):
    # 300 dpi, formats physiques 100 × 150 mm (dimensions arrondies en pixels).
    short = 1181 if settings.paper_format == "photo" else 591
    return (1772, short) if settings.orientation == "paysage" else (short, 1772)


def load_print_frame(settings, preview=False):
    size = print_size(settings)
    if preview:
        size = tuple(round(n / 2) for n in size)
    frame = validate_template(settings.template)
    if abs(frame.width / frame.height / (size[0] / size[1]) - 1) > 0.03:
        raise ValueError("Le cadre PNG doit avoir le même format et la même orientation que la page.")
    return frame, size


def frame_placement(settings, fingerprint):
    profile = settings.frame_layouts.get(fingerprint)
    if profile is not None:
        return profile
    zone = None if tuple(settings.photo_zone) == (0, 0, 100, 100) else settings.photo_zone
    return {"zone": zone, "fill": True}


def template_photo_slots(settings):
    if not settings.template:
        return ()
    frame, _ = load_print_frame(settings)
    return automatic_photo_slots(frame, settings)


def automatic_photo_slots(frame, settings):
    fingerprint = frame_fingerprint(settings.template) if settings.frame_layouts else None
    return () if frame_placement(settings, fingerprint)["zone"] is not None else frame_photo_slots(frame)


def compose_in_frame(photo, overlay, zone, fill):
    return compose_photos_in_frame([photo], overlay, [zone], fill)


def compose_photos_in_frame(photos, overlay, zones, fill):
    size = overlay.size
    page = Image.new("RGBA", size, "white")
    for photo, (x, y, w, h) in zip(photos, zones, strict=True):
        left, top = round(x * size[0] / 100), round(y * size[1] / 100)
        right, bottom = round((x + w) * size[0] / 100), round((y + h) * size[1] / 100)
        width, height = max(1, right - left), max(1, bottom - top)
        if fill:
            fitted = ImageOps.fit(photo.convert("RGB"), (width, height), method=Image.Resampling.LANCZOS)
        else:
            fitted = fit_without_crop(photo, (width, height))
        page.paste(fitted, (left, top))
    page.alpha_composite(overlay)
    return page.convert("RGB")


def compose(photo, settings, preview=False):
    settings.validate()
    if not settings.template:
        result = photo.convert("RGB").copy()
        if preview:
            result.thumbnail((1000, 1000))
        return result
    frame, size = load_print_frame(settings, preview=preview)
    fingerprint = frame_fingerprint(settings.template) if settings.frame_layouts else None
    placement = frame_placement(settings, fingerprint)
    if preview and placement["zone"] is None and (slots := frame_photo_slots(frame)):
        return compose_photos_in_frame([photo] * len(slots), frame.resize(size, Image.Resampling.LANCZOS),
                                       slots, placement["fill"])
    zone = placement["zone"] or frame_photo_zone(frame)
    return compose_in_frame(photo, frame.resize(size, Image.Resampling.LANCZOS), zone, placement["fill"])


def compose_series(photos, settings):
    settings.validate()
    frame, size = load_print_frame(settings)
    slots = automatic_photo_slots(frame, settings)
    if len(slots) != len(photos):
        raise ValueError("Le nombre de cases du cadre ne correspond plus aux photos de la série.")
    fingerprint = frame_fingerprint(settings.template) if settings.frame_layouts else None
    fill = frame_placement(settings, fingerprint)["fill"]
    return compose_photos_in_frame(photos, frame.resize(size, Image.Resampling.LANCZOS), slots, fill)


def demo_photo():
    """Illustration locale de test, aucune photo personnelle ni téléchargement."""
    image = Image.new("RGB", (1500, 1000), "#131b30")
    draw = ImageDraw.Draw(image)
    for y in range(1000):
        draw.line((0, y, 1500, y), fill=(18 + y // 60, 25 + y // 50, 45 + y // 30))
    draw.ellipse((100, 100, 600, 600), fill="#234757")
    draw.ellipse((1000, 400, 1550, 950), fill="#453849")
    draw.rounded_rectangle((500, 600, 1000, 1100), 180, fill="#15bea9")
    draw.ellipse((600, 210, 900, 590), fill="#edba94")
    draw.pieslice((580, 180, 920, 460), 180, 360, fill="#302126")
    draw.ellipse((666, 376, 680, 392), fill="#302126")
    draw.ellipse((819, 376, 833, 392), fill="#302126")
    draw.arc((690, 415, 810, 490), 0, 180, fill="#6e3b36", width=7)
    draw.text((40, 35), "MYSELFIEBOOTH  /  PHOTO DE TEST", fill="white", font=ImageFont.load_default(size=30))
    return image


def simulation_effect(photo):
    # Filtre local démonstratif : ce n'est PAS une génération manga par IA.
    return ImageOps.posterize(ImageOps.autocontrast(photo.convert("RGB")), 3)


def jpeg_bytes(image, *, quality=94, optimize=False):
    output = BytesIO()
    image.convert("RGB").save(output, "JPEG", quality=quality, optimize=optimize)
    return output.getvalue()
