from PIL import Image

from ultravision.ocr import prepare_image_for_ocr


def test_prepare_image_for_ocr_upsizes_small_images_and_converts_to_gray() -> None:
    image = Image.new("RGB", (20, 20), color=(255, 255, 255))
    image.putpixel((2, 2), (0, 0, 0))

    prepared = prepare_image_for_ocr(image)

    assert prepared.mode == "L"
    assert prepared.size == (60, 60)
