"""Provider independent entry point for timestamped, validated evidence."""

from __future__ import annotations

from typing import Protocol

from app.schemas.research import MarketObservation
from app.services.evidence.verification import VerificationResult, VerificationService
from app.services.ingestion.base import RawDocument
from app.services.ingestion.filings import FilingProviderError
from app.services.ingestion.news import NewsProviderError


class NewsSource(Protocol):
    def fetch(self, query: str) -> list[RawDocument]: ...


class FilingSource(Protocol):
    def fetch(self, url: str, ticker: str) -> RawDocument: ...


class EvidenceCollector:
    """Return verified evidence and quarantined candidates with provider warnings."""

    def __init__(
        self, verifier: VerificationService, news: NewsSource, filings: FilingSource
    ) -> None:
        self._verifier = verifier
        self._news = news
        self._filings = filings

    def collect(
        self,
        *,
        ticker: str,
        news_query: str,
        observation: MarketObservation | None = None,
        filing_urls: list[str] | None = None,
    ) -> VerificationResult:
        documents: list[RawDocument] = []
        warnings: list[str] = []
        if observation is not None and observation.ticker != ticker:
            raise ValueError("market observation ticker does not match evidence request")
        try:
            documents.extend(self._news.fetch(news_query))
        except NewsProviderError:
            warnings.append("News provider unavailable; no news evidence was added.")
        for url in filing_urls or []:
            try:
                documents.append(self._filings.fetch(url, ticker))
            except FilingProviderError:
                warnings.append(f"Filing unavailable at {url}; no filing evidence was added.")
        result = self._verifier.verify_documents(ticker, documents)
        if observation is not None:
            result.evidence.insert(0, self._verifier.verify_observation(observation))
        result.warnings.extend(warnings)
        return result
