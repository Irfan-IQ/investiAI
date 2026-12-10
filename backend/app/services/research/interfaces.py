"""Service contracts consumed by research orchestration."""
from typing import Protocol

from app.schemas.common import Mode
from app.schemas.evidence import Evidence
from app.schemas.forecast import Forecast
from app.schemas.research import MarketObservation
from app.services.agents.debate import DebateOutcome
from app.services.evidence.verification import VerificationResult
from app.services.ingestion.base import RawDocument
from app.services.ingestion.market_data import PriceHistory


class MarketData(Protocol):
    def fetch_history(self, ticker: str) -> PriceHistory: ...
    def fetch_benchmark_history(self) -> PriceHistory: ...
    def build_observation(self, history: PriceHistory, benchmark: PriceHistory) -> MarketObservation: ...


class News(Protocol):
    def fetch(self, query: str) -> list[RawDocument]: ...


class Filings(Protocol):
    def fetch(self, url: str, ticker: str) -> RawDocument: ...


class Verifier(Protocol):
    def verify_observation(self, observation: MarketObservation) -> Evidence: ...
    def verify_documents(self, ticker: str, documents: list[RawDocument]) -> VerificationResult: ...
    def corroborate_feed_item(
        self, item_text: str, *, source_url: str | None, candidates: list[Evidence]
    ) -> tuple[Evidence | None, list[str]]: ...


class Debate(Protocol):
    @property
    def mode(self) -> Mode: ...
    async def run(self, *, company_name: str, ticker: str, observation: MarketObservation,
                  evidence: list[Evidence], quarantined_count: int) -> DebateOutcome: ...


class Forecasting(Protocol):
    def forecast(self, *, stock: PriceHistory, benchmark: PriceHistory,
                 evidence_ids: list[str]) -> Forecast: ...
