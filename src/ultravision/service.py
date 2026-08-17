from __future__ import annotations

import asyncio
from datetime import datetime
from statistics import fmean

from .config import Settings
from .interpreter import ATHENS, InterpretedNotice, interpret_notice
from .models import (
    CrossingName,
    CrossingState,
    CrossingStatus,
    NoticeResult,
    StatusResponse,
)
from .ocr import OcrError, OcrResult, read_greek_text
from .source import NoticeDownloadError, SourceUnavailable, TopvisionClient


class StatusUnavailable(RuntimeError):
    """Neither crossing could provide a reliable road state."""


def _crossing_label(crossing: CrossingName) -> str:
    return {
        CrossingName.POSEIDONIA: "Ποσειδωνία",
        CrossingName.ISTHMIA: "Ίσθμια",
    }[crossing]


def _render_crossing_summary(
    crossing: CrossingName,
    status: CrossingStatus,
    no_schedule_information: bool,
) -> str:
    label = _crossing_label(crossing)
    if status.state is CrossingState.UNKNOWN:
        headline = f"{label}: Άγνωστη κατάσταση"
    else:
        state = "Ανοιχτή" if status.state is CrossingState.OPEN else "Κλειστή"
        if status.closure_window is not None:
            window = status.closure_window
            if status.state is CrossingState.CLOSED:
                headline = f"{label}: {state} έως {window.ends_at:%H:%M}"
            else:
                headline = (
                    f"{label}: {state} — επόμενο κλείσιμο "
                    f"{window.starts_at:%H:%M}–{window.ends_at:%H:%M}"
                )
        elif no_schedule_information and status.state is CrossingState.OPEN:
            headline = (
                f"{label}: {state} — χωρίς ενημέρωση για επόμενο κλείσιμο"
            )
        else:
            headline = f"{label}: {state}"

    return f"{headline}\n{status.text_el}"


def _aggregate_crossing(
    crossing: CrossingName,
    ocr_results: list[OcrResult],
    interpretations: list[InterpretedNotice],
    extra_warnings: list[str],
) -> tuple[CrossingStatus, bool]:
    warnings = list(extra_warnings)
    for interpretation in interpretations:
        warnings.extend(interpretation.warnings)

    evidence = [
        interpretation.state
        for interpretation in interpretations
        if interpretation.state is not None
    ]
    known_evidence = {
        state for state in evidence if state is not CrossingState.UNKNOWN
    }
    if len(known_evidence) > 1:
        state = CrossingState.UNKNOWN
        warnings.append("conflicting_text")
    elif any(state is CrossingState.UNKNOWN for state in evidence):
        state = CrossingState.UNKNOWN
    elif known_evidence:
        state = next(iter(known_evidence))
    else:
        state = CrossingState.UNKNOWN
        warnings.append("unrecognised_state")

    windows = [
        interpretation.closure_window
        for interpretation in interpretations
        if interpretation.closure_window is not None
    ]
    closure_window = windows[0] if windows else None
    if len(windows) > 1:
        warnings.append("multiple_closure_windows")

    no_schedule_information = any(
        interpretation.no_schedule_information
        for interpretation in interpretations
    )
    notices = [
        NoticeResult(text_el=result.text, confidence=result.confidence)
        for result in ocr_results
    ]
    text_el = "\n".join(result.text for result in ocr_results)
    confidence = (
        round(fmean(result.confidence for result in ocr_results), 2)
        if ocr_results
        else None
    )
    status = CrossingStatus(
        state=state,
        closure_window=closure_window,
        text_el=text_el or "Δεν ήταν δυνατή η ανάγνωση της ενημέρωσης.",
        confidence=confidence,
        notices=notices,
        warnings=list(dict.fromkeys(warnings)),
    )
    summary = _render_crossing_summary(
        crossing,
        status,
        no_schedule_information,
    )
    return status, bool(status.warnings)


class StatusService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def check(self) -> StatusResponse:
        observed_at = datetime.now(ATHENS)
        async with TopvisionClient(
            page_url=self._settings.upstream_url,
            timeout_seconds=self._settings.upstream_timeout_seconds,
            maximum_image_bytes=self._settings.maximum_image_bytes,
        ) as source:
            discovered = await source.discover()
            crossing_results = await asyncio.gather(
                *(
                    self._read_crossing(source, crossing, discovered.get(crossing, []))
                    for crossing in CrossingName
                )
            )

        statuses: dict[CrossingName, CrossingStatus] = {}
        summaries: list[str] = []
        is_partial = False
        for crossing, (status, summary, has_degradation) in zip(
            CrossingName,
            crossing_results,
            strict=True,
        ):
            statuses[crossing] = status
            summaries.append(summary)
            is_partial = is_partial or has_degradation

        if all(
            status.state is CrossingState.UNKNOWN for status in statuses.values()
        ):
            raise StatusUnavailable("No crossing state could be interpreted")

        return StatusResponse(
            result="partial" if is_partial else "complete",
            observed_at=observed_at,
            summary_el="\n".join(summaries),
            crossings=statuses,
        )

    async def _read_crossing(
        self,
        source: TopvisionClient,
        crossing: CrossingName,
        urls: list[str],
    ) -> tuple[CrossingStatus, str, bool]:
        if not urls:
            status, _ = _aggregate_crossing(
                crossing,
                [],
                [],
                ["notices_not_found"],
            )
            return (
                status,
                _render_crossing_summary(crossing, status, False),
                True,
            )

        downloads = await source.download_many(urls)
        ocr_results: list[OcrResult] = []
        extra_warnings: list[str] = []

        async def run_ocr(download: bytes) -> OcrResult:
            return await asyncio.to_thread(
                read_greek_text,
                download,
                self._settings.ocr_timeout_seconds,
                debug_directory=self._settings.ocr_debug_dir,
                preprocessing_enabled=self._settings.ocr_preprocessing_enabled,
            )

        tasks = [
            run_ocr(download)
            for download in downloads
            if isinstance(download, bytes)
        ]
        if tasks:
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for result in results:
                if isinstance(result, OcrResult):
                    ocr_results.append(result)
                elif isinstance(result, OcrError):
                    extra_warnings.append("ocr_failed")
                else:
                    extra_warnings.append("ocr_failed")

        extra_warnings.extend(
            "notice_download_failed"
            for download in downloads
            if isinstance(download, NoticeDownloadError)
        )
        interpretations = [
            interpret_notice(
                result,
                self._settings.minimum_ocr_confidence,
            )
            for result in ocr_results
        ]
        status, has_degradation = _aggregate_crossing(
            crossing,
            ocr_results,
            interpretations,
            extra_warnings,
        )
        return (
            status,
            _render_crossing_summary(
                crossing,
                status,
                any(
                    interpretation.no_schedule_information
                    for interpretation in interpretations
                ),
            ),
            has_degradation,
        )
