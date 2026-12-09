"""Deterministic test doubles. No network access in the default test run."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import pytest

from app.config import Settings
from app.repositories.memory import InMemoryResearchRepository
from app.schemas.common import Mode, SourceType
from app.services.agents.debate import DebateService
from app.services.evidence.verification import VerificationService
from app.services.forecasting.engine import ForecastService
from app.services.ingestion.base import RawDocument
from app.services.ingestion.market_data import PriceHistory
from app.services.research.pipeline import ResearchPipeline


def make_price_history(
    ticker: str, *, rows: int = 900, drift: float = 0.0004, seed: int = 7
) -> PriceHistory:
    """Synthetic but realistic daily series: geometric random walk on business days."""
    rng = np.random.default_rng(seed)
    index = pd.bdate_range(end=pd.Timestamp("2026-12-09"), periods=rows, tz="Asia/Kolkata")
    shocks = rng.normal(loc=drift, scale=0.012, size=rows)
    close = pd.Series(100.0 * np.exp(np.cumsum(shocks)), index=index)
    volume = pd.Series(rng.integers(1_000_000, 9_000_000, size=rows).astype(float), index=index)
    return PriceHistory(ticker=ticker, close=close, volume=volume)


class StubMarketDataService:
    """Returns synthetic history. Real provider behaviour is covered by the live tests."""

    def __init__(self, settings: Settings, *, fail: bool = False) -> None:
        from app.services.ingestion.market_data import MarketDataService

        self._inner = MarketDataService(settings)
        self._settings = settings
        self._fail = fail

    def fetch_history(self, ticker: str) -> PriceHistory:
        if self._fail:
            from app.services.ingestion.market_data import ProviderError

            raise ProviderError(f"stub provider outage for {ticker}")
        return make_price_history(ticker, drift=0.0006, seed=11)

    def fetch_benchmark_history(self) -> PriceHistory:
        if self._fail:
            from app.services.ingestion.market_data import ProviderError

            raise ProviderError("stub provider outage for benchmark")
        return make_price_history(self._settings.benchmark_ticker, drift=0.0004, seed=3)

    def build_observation(self, history, benchmark):
        return self._inner.build_observation(history, benchmark)


class StubNewsService:
    def __init__(self, documents: list[RawDocument] | None = None, *, fail: bool = False) -> None:
        self._documents = documents if documents is not None else [trusted_news_document()]
        self._fail = fail

    def fetch(self, query: str) -> list[RawDocument]:
        if self._fail:
            from app.services.ingestion.news import NewsProviderError

            raise NewsProviderError("stub news outage")
        return list(self._documents)


def trusted_news_document(
    title: str = "TCS wins a large cloud modernisation contract - Business Standard",
    text: str = "Tata Consultancy Services secured a multi-year cloud modernisation deal.",
    *,
    domain: str = "business-standard.com",
    publisher: str = "Business Standard",
    age_days: int = 1,
) -> RawDocument:
    from app.services.ingestion.news import normalise_headline

    return RawDocument(
        title=title,
        text=text,
        source_type=SourceType.NEWS,
        provider="stub_news",
        url=f"https://{domain}/article",
        publisher=publisher,
        publisher_domain=domain,
        published_at=datetime.now(timezone.utc) - timedelta(days=age_days),
        mode=Mode.LIVE,
        extra={"headline_fingerprint": normalise_headline(title)},
    )


@pytest.fixture
def settings() -> Settings:
    return Settings(
        anthropic_api_key=None,
        openai_api_key=None,
        forecast_lookback_trading_days=900,
    )


@pytest.fixture
def repository() -> InMemoryResearchRepository:
    return InMemoryResearchRepository()


@pytest.fixture
def pipeline(settings: Settings, repository: InMemoryResearchRepository) -> ResearchPipeline:
    return ResearchPipeline(
        settings=settings,
        repository=repository,
        market=StubMarketDataService(settings),
        news=StubNewsService(),
        verifier=VerificationService(settings),
        debate=DebateService(settings, None),
        forecaster=ForecastService(settings),
    )


def build_pipeline(
    settings: Settings,
    repository: InMemoryResearchRepository,
    *,
    documents: list[RawDocument] | None = None,
    market_fails: bool = False,
    news_fails: bool = False,
) -> ResearchPipeline:
    return ResearchPipeline(
        settings=settings,
        repository=repository,
        market=StubMarketDataService(settings, fail=market_fails),
        news=StubNewsService(documents, fail=news_fails),
        verifier=VerificationService(settings),
        debate=DebateService(settings, None),
        forecaster=ForecastService(settings),
    )
