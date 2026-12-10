"""Fetch public HTML or PDF filings from an exchange or a configured company domain."""

from __future__ import annotations

import io
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx
from pypdf import PdfReader

from app.config import Settings
from app.schemas.common import Mode, SourceType
from app.services.ingestion.base import RawDocument
from app.services.ingestion.http_fetch import UnsafeUrlError, fetch_bytes, fetch_text

_DEFAULT_FETCH_TEXT = fetch_text
_MAX_PDF_PAGES = 10

# Official investor pages verified on 10 December 2026. These are discovery
# starting points, never evidence or substitute citations themselves.
DISCOVERY_PAGES = {
    "TCS.NS": "https://www.tcs.com/investor-relations",
    "INFY.NS": "https://www.infosys.com/investors/reports-filings/annual-report/",
    "RELIANCE.NS": "https://www.ril.com/investors/financial-reporting",
    "HDFCBANK.NS": "https://www.hdfc.bank.in/about-us/investor-relations",
    "SUNPHARMA.NS": "https://sunpharma.com/investors-annual-reports-presentations/",
}
_FILING_TERMS = ("annual report", "financial results", "quarterly results", "earnings presentation", "integrated report")
_COMPANY_HOSTS = {
    "RELIANCE.NS": {"ril.com", "relianceindustries.com"},
    "HDFCBANK.NS": {"hdfc.bank.in", "hdfcbank.com"},
}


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


class _LinkParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self._href = dict(attrs).get("href")
            self._text = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._href:
            self.links.append((self._href, " ".join(self._text)))
            self._href = None
            self._text = []


def extract_html_passage(html: str, max_chars: int) -> str:
    parser = _PassageParser()
    parser.feed(html)
    lines = [" ".join(line.split()) for line in "".join(parser.parts).splitlines()]
    return "\n".join(line for line in lines if line)[:max_chars]


def extract_pdf_passage(
    raw_bytes: bytes, max_chars: int, *, max_pages: int = _MAX_PDF_PAGES
) -> tuple[str, int | None]:
    """Extract normalised text from a PDF filing, returning (passage, first_page)."""
    try:
        reader = PdfReader(io.BytesIO(raw_bytes))
    except Exception as exc:
        raise FilingProviderError("PDF filing could not be parsed") from exc

    parts: list[str] = []
    first_page: int | None = None
    total_len = 0
    for page_num, page in enumerate(reader.pages[:max_pages], start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            continue
        cleaned = "\n".join(
            line for line in (" ".join(raw.split()) for raw in text.splitlines()) if line
        )
        if not cleaned:
            continue
        if first_page is None:
            first_page = page_num
        parts.append(cleaned)
        total_len += len(cleaned) + 1
        if total_len >= max_chars:
            break
    passage = "\n".join(parts)[:max_chars]
    return passage, first_page


class FilingService:
    """Retrieve an HTML or PDF filing from an allowlisted exchange or company domain."""

    def __init__(self, settings: Settings, company_domains: set[str] | None = None) -> None:
        self._settings = settings
        self._domains = {"nseindia.com", "bseindia.com", "sebi.gov.in", "ril.com", "hdfc.bank.in", *(company_domains or set())}

    def _is_allowed_host(self, host: str) -> bool:
        return any(host == domain or host.endswith("." + domain) for domain in self._domains)

    def _is_company_or_exchange_host(self, host: str, ticker: str) -> bool:
        company = self._settings.company(ticker)
        domains = {"nseindia.com", "bseindia.com", "sebi.gov.in", *_COMPANY_HOSTS.get(ticker.upper(), set())}
        if company and company.official_domain:
            domains.add(company.official_domain)
        return any(host == domain or host.endswith("." + domain) for domain in domains)

    def discover(self, ticker: str) -> list[str]:
        """Find document links on the company's current official investor page.

        Only fetched document URLs become candidate evidence. Failure to discover
        returns no documents and is surfaced by the pipeline as a partial stage.
        """
        start = DISCOVERY_PAGES.get(ticker.upper())
        if not start:
            return []
        links: list[str] = []
        pending = [start]
        seen: set[str] = set()
        while pending and len(links) < self._settings.filing_discovery_max_documents:
            page = pending.pop(0)
            if page in seen:
                continue
            seen.add(page)
            try:
                final_url, html = fetch_text(
                    page, timeout=self._settings.news_timeout_seconds,
                    max_bytes=self._settings.http_max_response_bytes,
                )
            except (UnsafeUrlError, httpx.HTTPError) as exc:
                if page == start:
                    raise FilingProviderError("official filing index unavailable") from exc
                continue
            if not self._is_company_or_exchange_host((urlparse(final_url).hostname or "").lower(), ticker):
                if page == start:
                    raise FilingProviderError("filing index redirected outside official domains")
                continue
            parser = _LinkParser()
            parser.feed(html)
            for href, label in parser.links[:500]:
                candidate = urljoin(final_url, href)
                parsed = urlparse(candidate)
                if parsed.scheme != "https" or not self._is_company_or_exchange_host((parsed.hostname or "").lower(), ticker):
                    continue
                words = (label + " " + parsed.path.replace("-", " ").replace("_", " ")).lower()
                if not any(term in words for term in _FILING_TERMS):
                    continue
                clean = parsed._replace(fragment="").geturl()
                if parsed.path.lower().endswith(".pdf"):
                    if clean not in links:
                        links.append(clean)
                    if len(links) >= self._settings.filing_discovery_max_documents:
                        break
                elif page == start and clean not in pending and len(pending) < 2:
                    pending.append(clean)
        return links

    def fetch(self, url: str, ticker: str) -> RawDocument:
        parsed_url = urlparse(url)
        host = (parsed_url.hostname or "").lower()
        if parsed_url.scheme != "https":
            raise FilingProviderError("official filing URL must use HTTPS")
        if not self._is_company_or_exchange_host(host, ticker):
            raise FilingProviderError("filing host is outside the configured source domains")
        try:
            if fetch_text is not _DEFAULT_FETCH_TEXT:
                final_url, html = fetch_text(
                    url,
                    timeout=self._settings.news_timeout_seconds,
                    max_bytes=self._settings.http_max_response_bytes,
                )
                content_type = "text/html"
                raw_bytes = html.encode("utf-8", errors="replace")
            else:
                final_url, content_type, raw_bytes = fetch_bytes(
                    url,
                    timeout=self._settings.news_timeout_seconds,
                    max_bytes=self._settings.http_max_response_bytes,
                )
        except (UnsafeUrlError, httpx.HTTPError) as exc:
            raise FilingProviderError("filing retrieval failed") from exc

        final_host = (urlparse(final_url).hostname or "").lower()
        if not self._is_company_or_exchange_host(final_host, ticker):
            raise FilingProviderError("filing redirected outside the configured source domains")

        is_pdf = raw_bytes.lstrip().startswith(b"%PDF") or "pdf" in content_type.lower()
        if is_pdf:
            passage, first_page = extract_pdf_passage(raw_bytes, self._settings.max_passage_chars)
            provider = "official_filing_pdf"
            section = "filing_pdf"
            note = "PDF text extracted from the source URL. Publication time unavailable."
        else:
            passage = extract_html_passage(
                raw_bytes.decode("utf-8", errors="replace"),
                self._settings.max_passage_chars,
            )
            first_page = None
            provider = "official_filing_html"
            section = "filing_html"
            note = "HTML text fetched from the source URL. Publication time unavailable."

        if not passage:
            raise FilingProviderError("filing returned no inspectable text")
        return RawDocument(
            title=f"{ticker} filing at {final_host}",
            text=passage,
            source_type=SourceType.FILING,
            provider=provider,
            url=final_url,
            publisher=final_host,
            publisher_domain=final_host,
            published_at=None,
            mode=Mode.LIVE,
            retrieval_note=note,
            extra={
                "page": first_page,
                "section": section,
                "headline_fingerprint": f"filing::{final_url}",
            },
        )
