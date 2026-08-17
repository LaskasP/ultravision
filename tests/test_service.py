from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from ultravision.models import (
    ClosureWindow,
    CrossingName,
    CrossingState,
    CrossingStatus,
)
from ultravision.service import _render_crossing_summary


@pytest.mark.parametrize(
    ("crossing", "status", "expected"),
    [
        (
            CrossingName.POSEIDONIA,
            CrossingStatus(
                state=CrossingState.OPEN,
                text_el="Η γέφυρα είναι ανοιχτή για τα οχήματα.",
            ),
            "Ποσειδωνία: Ανοιχτή\nΗ γέφυρα είναι ανοιχτή για τα οχήματα.",
        ),
        (
            CrossingName.ISTHMIA,
            CrossingStatus(
                state=CrossingState.CLOSED,
                closure_window=ClosureWindow(
                    starts_at=datetime(
                        2026, 8, 17, 20, 0, tzinfo=ZoneInfo("Europe/Athens")
                    ),
                    ends_at=datetime(
                        2026, 8, 17, 21, 30, tzinfo=ZoneInfo("Europe/Athens")
                    ),
                ),
                text_el="Η γέφυρα θα παραμείνει κλειστή μέχρι τις 21:30.",
            ),
            (
                "Ίσθμια: Κλειστή έως 21:30\n"
                "Η γέφυρα θα παραμείνει κλειστή μέχρι τις 21:30."
            ),
        ),
        (
            CrossingName.ISTHMIA,
            CrossingStatus(
                state=CrossingState.UNKNOWN,
                text_el="Το κείμενο δεν αναγνωρίστηκε πλήρως.",
            ),
            (
                "Ίσθμια: Άγνωστη κατάσταση\n"
                "Το κείμενο δεν αναγνωρίστηκε πλήρως."
            ),
        ),
    ],
)
def test_render_crossing_summary_includes_status_then_complete_text(
    crossing: CrossingName,
    status: CrossingStatus,
    expected: str,
) -> None:
    assert _render_crossing_summary(crossing, status, False) == expected
