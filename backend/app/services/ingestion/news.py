"""News ingestion via Google News RSS (India edition).

Returns normalised, timestamped documents with the originating publisher recorded.
Google News is a syndicator, so the publisher domain comes from the <source> element,
not from the wrapper link. Provider failures are reported, never replaced with fixtures.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote, urlparse

import httpx

from app.config import Settings
from app.schemas.common import Mode, SourceType
from app.services.ingestion.base import RawDocument

GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-IN&gl=IN&ceid=IN:en"
_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


class NewsProviderError(RuntimeError):
    """The news provider failed."""


def _clean(text: str | None) -> str:
    if not text:
        return ""
    return _WS_RE.sub(" ", _TAG_RE.sub(" ", text)).strip()


def _parse_published(raw: str | None) -> datetime | None:
    if not raw:
        return None
    try:
        parsed = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _domain(url: str | None) -> str | None:
    if not url:
        return None
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host or None


def normalise_headline(title: str) -> str:
    """Fingerprint for syndication dedup: drop the ' - Publisher' suffix and punctuation."""
    base = title.rsplit(" - ", 1)[0] if " - " in title else title
    base = re.sub(r"[^a-z0-9 ]+", " ", base.lower())
    return _WS_RE.sub(" ", base).strip()


class NewsService:
    """Fetches recent news headlines and summaries for a company."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def fetch(self, query: str) -> list[RawDocument]:
        url = GOOGLE_NEWS_RSS.format(query=quote(query))
        try:
            response = httpx.get(
                url,
                timeout=self._settings.news_timeout_seconds,
                follow_redirects=True,
                headers={"User-Agent": "PromptWavesResearchDesk/0.1"},
            )
            response.raise_for_status()
            if len(response.content) > self._settings.http_max_response_bytes:
                raise NewsProviderError("Google News RSS response exceeds size limit")
            root = ET.fromstring(response.content)
        except (httpx.HTTPError, ET.ParseError) as exc:
            raise NewsProviderError(f"Google News RSS failed: {exc}") from exc

        documents: list[RawDocument] = []
        for item in root.findall(".//item")[: self._settings.news_max_items]:
            title = _clean(item.findtext("title"))
            if not title:
                continue
            source_el = item.find("source")
            publisher = _clean(source_el.text) if source_el is not None else None
            publisher_url = source_el.get("url") if source_el is not None else None
            summary = _clean(item.findtext("description"))
            body = summary[: self._settings.max_passage_chars] or title
            documents.append(
                RawDocument(
                    title=title,
                    text=body,
                    source_type=SourceType.NEWS,
                    provider="google_news_rss",
                    url=_clean(item.findtext("link")) or None,
                    publisher=publisher,
                    publisher_domain=_domain(publisher_url),
                    published_at=_parse_published(item.findtext("pubDate")),
                    mode=Mode.LIVE,
                    retrieval_note="Headline and RSS summary only; full article body not fetched.",
                    extra={"headline_fingerprint": normalise_headline(title)},
                )
            )
        return documents
