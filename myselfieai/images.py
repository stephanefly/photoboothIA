"""Conserver la photo entière et, si demandé, poser le cadre PNG par-dessus."""
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps


def open_photo(source):
    with Image.open(BytesIO(source) if isinstance(source, bytes) else source) as image:
        return ImageOps.exif_transpose(image).convert("RGB")


def validate_template(path):
    with Image.open(path) as image:
        if image.format != "PNG" or "A" not in image.getbands():
            raise ValueError("Importer un PNG avec un canal de transparence.")
        if image.getchannel("A").getextrema()[0] == 255:
            raise ValueError("Ce PNG est opaque : la photo serait entièrement cachée.")


def fit_without_crop(photo, size):
    """Même canevas demandé, proportions conservées, marges blanches si nécessaire."""
    return ImageOps.pad(photo.convert("RGB"), size, method=Image.Resampling.LANCZOS, color="white")


def compose(photo, settings, preview=False):
    settings.validate()
    if not settings.template:
        # Le fichier sans cadre garde exactement les dimensions de la photo.
        result = photo.convert("RGB").copy()
        if preview:
            result.thumbnail((1000, 1000))
        return result
    # 300 dpi, formats physiques 100 × 150 mm (dimensions arrondies en pixels).
    short = 1181 if settings.paper_format == "photo" else 591
    size = (1772, short) if settings.orientation == "paysage" else (short, 1772)
    if preview:
        size = tuple(round(n / 2) for n in size)
    page = Image.new("RGBA", size, "white")
    x, y, w, h = settings.photo_zone
    left, top = round(x * size[0] / 100), round(y * size[1] / 100)
    width, height = max(1, round(w * size[0] / 100)), max(1, round(h * size[1] / 100))
    fitted = fit_without_crop(photo, (width, height))
    page.paste(fitted, (left, top))
    if settings.template:
        validate_template(settings.template)
        with Image.open(settings.template) as frame:
            # Ne jamais déformer un cadre dont les proportions sont incorrectes.
            if abs(frame.width / frame.height / (size[0] / size[1]) - 1) > 0.03:
                raise ValueError("Le cadre PNG doit avoir le même format et la même orientation que la page.")
            page.alpha_composite(frame.convert("RGBA").resize(size, Image.Resampling.LANCZOS))
    return page.convert("RGB")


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


def jpeg_bytes(image):
    output = BytesIO()
    image.convert("RGB").save(output, "JPEG", quality=94)
    return output.getvalue()
