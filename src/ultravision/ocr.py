from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from statistics import fmean
from uuid import uuid4

import pytesseract
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError
from pytesseract import Output


class OcrError(RuntimeError):
    """The notice image could not be read safely."""


@dataclass(frozen=True)
class OcrResult:
    text: str
    confidence: float


def prepare_image_for_ocr(image: Image.Image) -> Image.Image:
    grayscale = image.convert("L")
    prepared = ImageOps.autocontrast(grayscale)

    if min(prepared.width, prepared.height) < 80:
        prepared = prepared.resize(
            (prepared.width * 3, prepared.height * 3),
            Image.Resampling.LANCZOS,
        )

    return prepared.filter(ImageFilter.SHARPEN)


def read_greek_text(
    image_bytes: bytes,
    timeout_seconds: float,
    *,
    debug_directory: Path | None = None,
    preprocessing_enabled: bool = True,
) -> OcrResult:
    try:
        with Image.open(BytesIO(image_bytes)) as source:
            source.verify()
        with Image.open(BytesIO(image_bytes)) as source:
            prepared = (
                prepare_image_for_ocr(source)
                if preprocessing_enabled
                else source.copy()
            )
            page_segmentation_mode = 7 if prepared.height <= 60 else 6
            if debug_directory is not None:
                debug_directory.mkdir(parents=True, exist_ok=True)
                image_id = uuid4().hex
                source.convert("RGB").save(
                    debug_directory / f"{image_id}-original.png"
                )
                prepared.save(debug_directory / f"{image_id}-prepared.png")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise OcrError("Invalid notice image") from error

    try:
        data = pytesseract.image_to_data(
            prepared,
            lang="ell",
            config=f"--psm {page_segmentation_mode} -c preserve_interword_spaces=1",
            output_type=Output.DICT,
            timeout=timeout_seconds,
        )
    except (pytesseract.TesseractError, pytesseract.TesseractNotFoundError, RuntimeError) as error:
        raise OcrError("Greek OCR failed") from error

    words: list[str] = []
    confidences: list[float] = []
    for text, confidence_value in zip(data["text"], data["conf"], strict=True):
        word = text.strip()
        if not word:
            continue
        try:
            confidence = float(confidence_value)
        except (TypeError, ValueError):
            continue
        if confidence < 0:
            continue
        words.append(word)
        confidences.append(confidence)

    if not words or not confidences:
        raise OcrError("Greek OCR returned no text")

    return OcrResult(
        text=" ".join(words),
        confidence=round(fmean(confidences), 2),
    )
