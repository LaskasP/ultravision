from ultravision.interpreter import interpret_notice
from ultravision.models import CrossingState
from ultravision.ocr import OcrResult


def test_reads_open_as_open_for_cars() -> None:
    result = interpret_notice(
        OcrResult("Η γέφυρα είναι ανοιχτή", 96.0),
        minimum_confidence=65.0,
    )

    assert result.state is CrossingState.OPEN
    assert result.closure_window is None


def test_no_schedule_notice_does_not_imply_closed() -> None:
    result = interpret_notice(
        OcrResult(
            "Δεν υπάρχουν πληροφορίες για το επόμενο "
            "προγραμματισμένο κλείσιμο της γέφυρας",
            94.0,
        ),
        minimum_confidence=65.0,
    )

    assert result.state is None
    assert result.no_schedule_information is True


def test_reads_closed_and_parses_athens_closure_window() -> None:
    result = interpret_notice(
        OcrResult(
            "Η γέφυρα θα παραμείνει κλειστή από "
            "26/07/2026 20:55 έως 26/07/2026 21:30",
            93.0,
        ),
        minimum_confidence=65.0,
    )

    assert result.state is CrossingState.CLOSED
    assert result.closure_window is not None
    assert result.closure_window.starts_at.isoformat() == "2026-07-26T20:55:00+03:00"
    assert result.closure_window.ends_at.isoformat() == "2026-07-26T21:30:00+03:00"


def test_keeps_closed_state_when_schedule_is_invalid() -> None:
    result = interpret_notice(
        OcrResult(
            "Η γέφυρα είναι κλειστή από "
            "26/07/2026 21:30 έως 26/07/2026 20:55",
            93.0,
        ),
        minimum_confidence=65.0,
    )

    assert result.state is CrossingState.CLOSED
    assert result.closure_window is None
    assert "invalid_schedule" in result.warnings


def test_low_confidence_state_and_schedule_are_not_trusted() -> None:
    result = interpret_notice(
        OcrResult(
            "Η γέφυρα θα παραμείνει κλειστή από "
            "26/07/2026 20:55 έως 26/07/2026 21:30",
            40.0,
        ),
        minimum_confidence=65.0,
    )

    assert result.state is CrossingState.UNKNOWN
    assert result.closure_window is None
    assert "low_ocr_confidence" in result.warnings

