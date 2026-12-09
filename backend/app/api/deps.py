"""FastAPI composition root. All requests share the selected repository."""

from __future__ import annotations

from functools import lru_cache
from threading import Lock
from typing import Annotated
from fastapi import Depends
from app.repositories.base import ResearchRepository

from app.config import Settings, get_settings
from app.repositories.memory import InMemoryResearchRepository
from app.services.agents.debate import DebateService
from app.services.agents.llm import build_llm_client
from app.services.evidence.verification import VerificationService
from app.services.forecasting.engine import ForecastService
from app.services.ingestion.market_data import MarketDataService
from app.services.ingestion.news import NewsService
from app.services.portfolio.engine import PortfolioService
from app.services.research.pipeline import ResearchPipeline


_repository_lock = Lock()


def get_repository() -> ResearchRepository:
    with _repository_lock:
        return _configured_repository()


@lru_cache
def _configured_repository() -> ResearchRepository:
    settings = get_settings()
    if settings.mongodb_uri:
        from pymongo.errors import PyMongoError
        from app.repositories.mongo import MongoRepository
        try:
            return MongoRepository(settings.mongodb_uri.get_secret_value(), settings.mongodb_database)
        except PyMongoError:
            fallback = InMemoryResearchRepository()
            fallback.backend_name = "in-memory (configured MongoDB unavailable; not durable)"
            return fallback
    return InMemoryResearchRepository()


@lru_cache
def get_portfolio_service() -> PortfolioService:
    return PortfolioService(get_settings())


def get_pipeline(
    settings: Annotated[Settings, Depends(get_settings)] = None,
    repository: Annotated[ResearchRepository, Depends(get_repository)] = None,
) -> ResearchPipeline:
    settings = settings or get_settings()
    return ResearchPipeline(
        settings=settings,
        repository=repository or get_repository(),
        market=MarketDataService(settings),
        news=NewsService(settings),
        verifier=VerificationService(settings),
        debate=DebateService(settings, build_llm_client(settings)),
        forecaster=ForecastService(settings),
    )
