from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .models import ClosureWindow, CrossingState
from .ocr import OcrResult


ATHENS = ZoneInfo("Europe/Athens")


def normalise_greek(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.lower())
    without_marks = "".join(
        character
        for character in decomposed
        if unicodedata.category(character) != "Mn"
    )
    return " ".join(without_marks.split())


_OPEN_PATTERNS = (
    re.compile(r"\bγεφυρα\s+ειναι\s+ανοι[κχ]τη\b"),
    re.compile(r"\bγεφυρα\s+παραμενει\s+ανοι[κχ]τη\b"),
)
_CLOSED_PATTERNS = (
    re.compile(r"\bγεφυρα\s+ειναι\s+κλειστη\b"),
    re.compile(r"\bγεφυρα\s+θα\s+παραμεινει\s+κλειστη\b"),
    re.compile(r"\bγεφυρα\s+παραμενει\s+κλειστη\b"),
)
_NO_SCHEDULE_PATTERN = re.compile(
    r"δεν\s+υπαρχουν\s+πληροφοριες.*(?:προγραμματισμενο|επομενο).*κλεισιμο"
)
_WINDOW_PATTERN = re.compile(
    r"(?P<start_date>\d{1,2}/\d{1,2}/\d{4})\s+"
    r"(?P<start_time>\d{1,2}[:.]\d{2})\s+"
    r"(?:εως|μεχρι|-)\s+"
    r"(?P<end_date>\d{1,2}/\d{1,2}/\d{4})\s+"
    r"(?P<end_time>\d{1,2}[:.]\d{2})"
)
_DATE_LIKE_PATTERN = re.compile(r"\d{1,2}/\d{1,2}/\d{4}")


@dataclass(frozen=True)
class InterpretedNotice:
    state: CrossingState | None
    closure_window: ClosureWindow | None
    no_schedule_information: bool
    warnings: tuple[str, ...]


def _parse_local_datetime(date_value: str, time_value: str) -> datetime:
    combined = f"{date_value} {time_value.replace('.', ':')}"
    parsed = datetime.strptime(combined, "%d/%m/%Y %H:%M")
    return parsed.replace(tzinfo=ATHENS)


def interpret_notice(
    ocr: OcrResult, minimum_confidence: float
) -> InterpretedNotice:
    text = normalise_greek(ocr.text)
    warnings: list[str] = []
    low_confidence = ocr.confidence < minimum_confidence

    matches_open = any(pattern.search(text) for pattern in _OPEN_PATTERNS)
    matches_closed = any(pattern.search(text) for pattern in _CLOSED_PATTERNS)

    if matches_open and matches_closed:
        state = CrossingState.UNKNOWN
        warnings.append("conflicting_text")
    elif (matches_open or matches_closed) and low_confidence:
        state = CrossingState.UNKNOWN
        warnings.append("low_ocr_confidence")
    elif matches_open:
        state = CrossingState.OPEN
    elif matches_closed:
        state = CrossingState.CLOSED
    else:
        state = None

    closure_window: ClosureWindow | None = None
    window_match = _WINDOW_PATTERN.search(text)
    if window_match and low_confidence:
        if "low_ocr_confidence" not in warnings:
            warnings.append("low_ocr_confidence")
    elif window_match:
        try:
            starts_at = _parse_local_datetime(
                window_match.group("start_date"),
                window_match.group("start_time"),
            )
            ends_at = _parse_local_datetime(
                window_match.group("end_date"),
                window_match.group("end_time"),
            )
            if ends_at <= starts_at:
                raise ValueError("Closure end must follow its start")
            closure_window = ClosureWindow(
                starts_at=starts_at,
                ends_at=ends_at,
            )
        except ValueError:
            warnings.append("invalid_schedule")
    elif _DATE_LIKE_PATTERN.search(text) and not low_confidence:
        warnings.append("invalid_schedule")

    return InterpretedNotice(
        state=state,
        closure_window=closure_window,
        no_schedule_information=bool(_NO_SCHEDULE_PATTERN.search(text)),
        warnings=tuple(warnings),
    )
