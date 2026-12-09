"""Research run and feed item contracts."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field, SecretStr

from app.schemas.agents import AgentReport, Rebuttal, Thesis
from app.schemas.common import Mode, RunStatus, new_id, utc_now
from app.schemas.evidence import Evidence, QuarantinedItem
from app.schemas.forecast import Forecast, ScenarioAdjustment


class MarketObservation(BaseModel):
    """One timestamped, deterministic market fact. The source of every numeric claim."""

    ticker: str
    as_of: datetime
    session_date: str
    last_close: float
    previous_close: float | None = None
    currency: str = "INR"
    return_1d: float | None = None
    return_5d: float | None = None
    return_20d: float | None = None
    return_60d: float | None = None
    volatility_20d_annualised: float | None = None
    relative_return_20d: float | None = None
    benchmark: str
    benchmark_return_20d: float | None = None
    volume: float | None = None
    sample_rows: int = 0
    provider: str = "yfinance"
    mode: Mode = Mode.LIVE
    is_delayed: bool = True
    data_note: str = "End-of-day adjusted history. Not a real-time quote."


class StageStatus(BaseModel):
    name: str
    status: str
    detail: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class FeedItem(BaseModel):
    """Arbitrary judge-submitted content. event_type is an untrusted hint only."""

    id: str = Field(default_factory=lambda: new_id("fi"))
    ticker: str | None = None
    text: str
    source_url: str | None = None
    submitted_at: datetime = Field(default_factory=utc_now)
    event_type: str | None = None


class ResearchRun(BaseModel):
    id: str = Field(default_factory=lambda: new_id("run"))
    ticker: str
    company_name: str | None = None
    sector: str | None = None
    status: RunStatus = RunStatus.PENDING
    mode: Mode = Mode.LIVE
    observation: MarketObservation | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    quarantined_items: list[QuarantinedItem] = Field(default_factory=list)
    agent_reports: list[AgentReport] = Field(default_factory=list)
    rebuttals: list[Rebuttal] = Field(default_factory=list)
    thesis: Thesis | None = None
    forecast: Forecast | None = None
    scenario: ScenarioAdjustment | None = None
    injected_items: list[FeedItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    stages: list[StageStatus] = Field(default_factory=list)
    previous_run_id: str | None = None
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    disclosure: str = (
        "Educational research and paper trading only. Not investment advice. "
        "No returns are promised and no real trades are placed."
    )


class RunDiff(BaseModel):
    """Audit trail between a previous run and a rerun after injection."""

    previous_run_id: str
    new_run_id: str
    evidence_added: int
    evidence_removed: int
    items_quarantined: int
    previous_probability: float | None = None
    new_probability: float | None = None
    probability_delta: float | None = None
    previous_volatility_20d_annualised: float | None = None
    new_volatility_20d_annualised: float | None = None
    probability_changed: bool = False
    explanation: list[str] = Field(default_factory=list)


class CompanyInfo(BaseModel):
    ticker: str
    name: str
    sector: str
    news_query: str


class CreateRunRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=24)
    gemini_api_key: SecretStr | None = Field(default=None, min_length=1, max_length=512, exclude=True)


class ShockRequest(BaseModel):
    """Arbitrary judge-submitted content. event_type is an untrusted hint."""

    text: str = Field(min_length=1)
    source_url: str | None = Field(default=None, max_length=2048)
    event_type: str | None = Field(default=None, max_length=64)
    gemini_api_key: SecretStr | None = Field(default=None, min_length=1, max_length=512, exclude=True)


class ShockResponse(BaseModel):
    run: ResearchRun
    diff: RunDiff
    previous_run: ResearchRun
    # The item just submitted, so the client can show how *this* item was handled
    # rather than every item carried forward from earlier reruns.
    item: FeedItem
