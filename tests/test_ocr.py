from io import BytesIO

import pytesseract
from PIL import Image

from ultravision.ocr import prepare_image_for_ocr, read_greek_text


def test_prepare_image_for_ocr_upsizes_small_images_and_converts_to_gray() -> None:
    image = Image.new("RGB", (20, 20), color=(255, 255, 255))
    image.putpixel((2, 2), (0, 0, 0))

    prepared = prepare_image_for_ocr(image)

    assert prepared.mode == "L"
    assert prepared.size == (60, 60)


def test_read_greek_text_saves_original_and_prepared_debug_images(
    tmp_path,
    monkeypatch,
) -> None:
    image = Image.new("RGB", (20, 30), color=(240, 220, 200))
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")
    monkeypatch.setattr(
        pytesseract,
        "image_to_data",
        lambda *args, **kwargs: {"text": ["Ανοιχτή"], "conf": ["98"]},
    )

    read_greek_text(
        image_bytes.getvalue(),
        timeout_seconds=1,
        debug_directory=tmp_path,
    )

    original_files = list(tmp_path.glob("*-original.png"))
    prepared_files = list(tmp_path.glob("*-prepared.png"))
    assert len(original_files) == 1
    assert len(prepared_files) == 1
    assert original_files[0].stem.removesuffix("-original") == (
        prepared_files[0].stem.removesuffix("-prepared")
    )
    with Image.open(original_files[0]) as original:
        assert original.mode == "RGB"
        assert original.size == (20, 30)
    with Image.open(prepared_files[0]) as prepared:
        assert prepared.mode == "L"
        assert prepared.size == (60, 90)


def test_read_greek_text_writes_nothing_when_debugging_is_disabled(
    tmp_path,
    monkeypatch,
) -> None:
    image = Image.new("RGB", (100, 100), color="white")
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        pytesseract,
        "image_to_data",
        lambda *args, **kwargs: {"text": ["Ανοιχτή"], "conf": ["98"]},
    )

    read_greek_text(
        image_bytes.getvalue(),
        timeout_seconds=1,
        debug_directory=None,
    )

    assert list(tmp_path.iterdir()) == []


def test_read_greek_text_can_skip_image_preprocessing(
    tmp_path,
    monkeypatch,
) -> None:
    image = Image.new("RGB", (20, 30), color=(240, 220, 200))
    image.putpixel((2, 3), (10, 20, 30))
    image_bytes = BytesIO()
    image.save(image_bytes, format="PNG")
    received_images: list[Image.Image] = []

    def capture_tesseract_image(image, *args, **kwargs):
        received_images.append(image.copy())
        return {"text": ["Ανοιχτή"], "conf": ["98"]}

    monkeypatch.setattr(pytesseract, "image_to_data", capture_tesseract_image)

    read_greek_text(
        image_bytes.getvalue(),
        timeout_seconds=1,
        debug_directory=tmp_path,
        preprocessing_enabled=False,
    )

    assert len(received_images) == 1
    assert received_images[0].mode == "RGB"
    assert received_images[0].size == (20, 30)
    assert received_images[0].getpixel((2, 3)) == (10, 20, 30)
    prepared_file = next(tmp_path.glob("*-prepared.png"))
    with Image.open(prepared_file) as prepared:
        assert prepared.mode == "RGB"
        assert prepared.size == (20, 30)
        assert prepared.getpixel((2, 3)) == (10, 20, 30)
