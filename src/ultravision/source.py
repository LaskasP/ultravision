from __future__ import annotations

import asyncio
import time
import unicodedata
from collections import defaultdict
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from .models import CrossingName


class SourceUnavailable(RuntimeError):
    """The upstream page could not provide usable content."""


class NoticeDownloadError(RuntimeError):
    """A discovered notice image could not be downloaded safely."""


def _normalise_heading(value: str) -> str:
    decomposed = unicodedata.normalize("NFD", value.upper())
    without_marks = "".join(
        character
        for character in decomposed
        if unicodedata.category(character) != "Mn"
    )
    return " ".join(without_marks.split())


_CROSSING_HEADINGS = {
    "ΠΟΣΕΙΔΩΝΙΑ": CrossingName.POSEIDONIA,
    "ΙΣΘΜΙΑ": CrossingName.ISTHMIA,
}


class CrossingNoticeParser(HTMLParser):
    """Extract operational image sources under the two crossing headings."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._heading_depth = 0
        self._heading_parts: list[str] = []
        self._current_crossing: CrossingName | None = None
        self.sources: dict[CrossingName, list[str]] = defaultdict(list)

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, str | None]]
    ) -> None:
        lowered = tag.lower()
        if lowered in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            self._heading_depth += 1
            self._heading_parts.clear()
            return

        if lowered != "img" or self._current_crossing is None:
            return

        attributes = dict(attrs)
        source = attributes.get("src")
        if source and "image-bridge-" in source:
            self.sources[self._current_crossing].append(source)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() not in {"h1", "h2", "h3", "h4", "h5", "h6"}:
            return
        if self._heading_depth == 0:
            return

        self._heading_depth -= 1
        heading = _normalise_heading("".join(self._heading_parts))
        self._current_crossing = _CROSSING_HEADINGS.get(heading)
        self._heading_parts.clear()

    def handle_data(self, data: str) -> None:
        if self._heading_depth:
            self._heading_parts.append(data)


def discover_notice_urls(
    html: str, page_url: str
) -> dict[CrossingName, list[str]]:
    parser = CrossingNoticeParser()
    parser.feed(html)

    page = urlsplit(page_url)
    discovered: dict[CrossingName, list[str]] = {}
    for crossing, raw_sources in parser.sources.items():
        accepted: list[str] = []
        for raw_source in raw_sources:
            resolved = urlsplit(urljoin(page_url, raw_source))
            if (resolved.scheme, resolved.netloc) != (page.scheme, page.netloc):
                continue
            if not resolved.path.startswith(page.path):
                continue
            if not resolved.path.rsplit("/", 1)[-1].startswith("image-bridge-"):
                continue

            url = urlunsplit(resolved)
            if url not in accepted:
                accepted.append(url)
        if accepted:
            discovered[crossing] = accepted
    return discovered


def _cache_busted(url: str) -> str:
    parsed = urlsplit(url)
    return urlunsplit(parsed._replace(query=f"uv={time.time_ns()}"))


class TopvisionClient:
    def __init__(
        self,
        page_url: str,
        timeout_seconds: float,
        maximum_image_bytes: int,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._page_url = page_url
        self._maximum_image_bytes = maximum_image_bytes
        self._client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=httpx.Timeout(timeout_seconds),
            transport=transport,
            headers={
                "User-Agent": "ultravision/0.1 (personal status client)",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            },
        )

    async def __aenter__(self) -> TopvisionClient:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        await self._client.aclose()

    async def discover(self) -> dict[CrossingName, list[str]]:
        try:
            response = await self._client.get(_cache_busted(self._page_url))
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise SourceUnavailable("Topvision page request failed") from error

        try:
            html = response.content.decode("utf-8")
        except UnicodeDecodeError as error:
            raise SourceUnavailable("Topvision page is not valid UTF-8") from error

        discovered = discover_notice_urls(html, self._page_url)
        if not discovered:
            raise SourceUnavailable("Topvision page contained no crossing notices")
        return discovered

    async def download_many(
        self, urls: list[str]
    ) -> list[bytes | NoticeDownloadError]:
        results = await asyncio.gather(
            *(self._download(url) for url in urls),
            return_exceptions=True,
        )
        downloads: list[bytes | NoticeDownloadError] = []
        for result in results:
            if isinstance(result, bytes):
                downloads.append(result)
            elif isinstance(result, NoticeDownloadError):
                downloads.append(result)
            else:
                downloads.append(NoticeDownloadError("Notice download failed"))
        return downloads

    async def _download(self, url: str) -> bytes:
        try:
            response = await self._client.get(_cache_busted(url))
            response.raise_for_status()
        except httpx.HTTPError as error:
            raise NoticeDownloadError("Notice request failed") from error

        content_type = response.headers.get("content-type", "").lower()
        if not content_type.startswith("image/"):
            raise NoticeDownloadError("Notice response was not an image")
        if len(response.content) > self._maximum_image_bytes:
            raise NoticeDownloadError("Notice image exceeded the size limit")
        return response.content

