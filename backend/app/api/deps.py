"""Wiring. One instance of each service for the process lifetime."""

from __future__ import annotations

from functools import lru_cache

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


@lru_cache
def get_repository() -> InMemoryResearchRepository:
    return InMemoryResearchRepository()


@lru_cache
def get_portfolio_service() -> PortfolioService:
    return PortfolioService(get_settings())


@lru_cache
def get_pipeline() -> ResearchPipeline:
    settings: Settings = get_settings()
    return ResearchPipeline(
        settings=settings,
        repository=get_repository(),
        market=MarketDataService(settings),
        news=NewsService(settings),
        verifier=VerificationService(settings),
        debate=DebateService(settings, build_llm_client(settings)),
        forecaster=ForecastService(settings),
    )
