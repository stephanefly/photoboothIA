from PIL import Image

from myselfieai.config import EventSettings, Settings, data_dir
from myselfieai.gallery import print_layout, read_gallery
from myselfieai.images import demo_photo, jpeg_bytes
from myselfieai.workflow import create_session, finish_session


def test_gallery_pairs_files_and_lists_previous_sessions(tmp_path):
    settings = Settings(output_dir=str(tmp_path), events={
        "first": EventSettings("Soirée", output_dir=str(tmp_path)),
        "other": EventSettings("Gala", output_dir=str(tmp_path)),
    }, active_event="first")
    image = demo_photo()
    photo_bytes = jpeg_bytes(image)
    finished = finish_session(create_session(photo_bytes, settings), settings)
    unfinished = create_session(photo_bytes, settings)
    mixed_original = finished.original.parent.with_name("Original") / finished.original.name
    mixed_original.parent.mkdir()
    finished.original.rename(mixed_original)
    # Un événement retiré reste accessible si son dossier se trouve sous la même racine.
    archive = tmp_path / "Ancien événement" / "Print" / "20260806_120000_000000000001.jpg"
    archive.parent.mkdir(parents=True)
    image.save(archive)
    legacy = data_dir() / "photos" / "20260805_120000_000000000002"
    legacy.mkdir(parents=True)
    image.save(legacy / "original.jpg")
    image.save(legacy / "impression.jpg")
    image.save(legacy / "manga.png")

    active, labels, photos, unavailable = read_gallery(settings)
    assert labels[active] == "Soirée" and not unavailable
    assert len(photos) == 4
    paired = next(photo for photo in photos if photo.original == mixed_original)
    assert paired.printable == finished.final
    assert any(photo.original == unfinished.original and photo.printable is None for photo in photos)
    assert any(labels[photo.event] == "Ancien événement" and photo.printable == archive for photo in photos)
    assert photos[-1].printable == legacy / "impression.jpg"


def test_gallery_reads_original_print_layout_with_legacy_fallback(tmp_path):
    settings = Settings(output_dir=str(tmp_path), paper_format="strip_cut", orientation="portrait")
    finished = finish_session(create_session(jpeg_bytes(demo_photo()), settings), settings)
    assert print_layout(finished.final, ("photo", "paysage")) == (("strip_cut", "portrait"), True)

    path = tmp_path / "impression.jpg"
    Image.new("RGB", (1181, 1772)).save(path)
    assert print_layout(path, ("strip_cut", "paysage")) == (("photo", "portrait"), False)
