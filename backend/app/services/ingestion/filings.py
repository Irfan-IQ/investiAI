"""Fetch public HTML filings from an exchange or a configured company domain."""

from __future__ import annotations

from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from app.config import Settings
from app.schemas.common import Mode, SourceType
from app.services.ingestion.base import RawDocument
from app.services.ingestion.http_fetch import UnsafeUrlError, fetch_text


class FilingProviderError(RuntimeError):
    """A filing could not be retrieved as inspectable source text."""


class _PassageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.hidden = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1
        elif tag in {"p", "h1", "h2", "h3", "li", "tr", "br"}:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"} and self.hidden:
            self.hidden -= 1

    def handle_data(self, data: str) -> None:
        if not self.hidden:
            self.parts.append(data)


def extract_html_passage(html: str, max_chars: int) -> str:
    parser = _PassageParser()
    parser.feed(html)
    lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
    return "\n".join(line for line in lines if line)[:max_chars]


class FilingService:
    """Retrieve one HTML source with a caller supplied company allowlist."""

    def __init__(self, settings: Settings, company_domains: set[str] | None = None) -> None:
        self._settings = settings
        self._domains = {"nseindia.com", "bseindia.com", *(company_domains or set())}

    def fetch(self, url: str, ticker: str) -> RawDocument:
        host = (urlparse(url).hostname or "").lower()
        if not any(host == domain or host.endswith("." + domain) for domain in self._domains):
            raise FilingProviderError("filing host is outside the configured source domains")
        try:
            final_url, html = fetch_text(
                url,
                timeout=self._settings.news_timeout_seconds,
                max_bytes=self._settings.http_max_response_bytes,
            )
        except (UnsafeUrlError, httpx.HTTPError) as exc:
            raise FilingProviderError("filing retrieval failed") from exc
        final_host = (urlparse(final_url).hostname or "").lower()
        if not any(final_host == domain or final_host.endswith("." + domain) for domain in self._domains):
            raise FilingProviderError("filing redirected outside the configured source domains")
        if html.lstrip().startswith("%PDF"):
            raise FilingProviderError("PDF filing extraction is unavailable")
        passage = extract_html_passage(html, self._settings.max_passage_chars)
        if not passage:
            raise FilingProviderError("filing returned no inspectable text")
        return RawDocument(
            title=f"{ticker} filing at {final_host}",
            text=passage,
            source_type=SourceType.FILING,
            provider="official_filing_html",
            url=final_url,
            publisher=final_host,
            publisher_domain=final_host,
            published_at=None,
            mode=Mode.LIVE,
            retrieval_note="HTML text fetched from the source URL. Publication time unavailable.",
        )
