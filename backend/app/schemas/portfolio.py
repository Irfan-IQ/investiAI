"""Paper portfolio contracts. Constraints are enforced in deterministic code, never by an LLM."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import new_id, utc_now


class PortfolioConstraints(BaseModel):
    """Design defaults, configurable per request. Not official competition requirements."""

    max_position_weight: float = Field(default=0.20, gt=0, le=1)
    max_sector_weight: float = Field(default=0.35, gt=0, le=1)
    min_cash_weight: float = Field(default=0.10, ge=0, lt=1)
    drawdown_intervention: float = Field(default=0.10, gt=0, le=1)
    long_only: bool = True
    # A long-only book benchmarked to the index should not hold a name it expects to
    # underperform, so the default is a coin flip. Lowering it means deliberately
    # holding names with no modelled edge; that is the operator's call, not a default.
    min_probability: float = Field(default=0.50, ge=0, lt=1)


class Holding(BaseModel):
    ticker: str
    sector: str
    weight: float
    value: float
    shares: float
    reference_price: float
    probability: float | None = None
    run_id: str | None = None


class RiskMetrics(BaseModel):
    gross_exposure: float
    cash_weight: float
    largest_position_weight: float
    largest_sector_weight: float
    concentration_hhi: float
    # No live track record exists for a portfolio built in this session, so this stays
    # null until the portfolio has actually been held. It is not the same number as
    # simulated_drawdown below.
    observed_drawdown: float | None = None
    observed_drawdown_note: str | None = None
    simulated_drawdown: float | None = None
    simulated_drawdown_note: str | None = None
    drawdown_breached: bool = False


class ConstraintViolation(BaseModel):
    constraint: str
    detail: str
    severity: str = "blocked"


class StressShock(BaseModel):
    label: str
    ticker_shocks: dict[str, float] = Field(default_factory=dict)
    market_shock: float | None = None


class StressResult(BaseModel):
    label: str
    hypothetical_loss_value: float
    hypothetical_loss_pct: float
    per_holding: dict[str, float] = Field(default_factory=dict)
    note: str = "Hypothetical scenario loss, not an observed drawdown."


class PaperNavMark(BaseModel):
    """Value of a paper book at a later, provider-dated close."""

    as_of: datetime
    value: float = Field(gt=0)
    provider: str


class Portfolio(BaseModel):
    id: str = Field(default_factory=lambda: new_id("pf"))
    virtual_capital: float
    holdings: list[Holding] = Field(default_factory=list)
    cash: float
    sector_exposure: dict[str, float] = Field(default_factory=dict)
    constraints: PortfolioConstraints
    risk_metrics: RiskMetrics
    violations: list[ConstraintViolation] = Field(default_factory=list)
    stress_results: list[StressResult] = Field(default_factory=list)
    stress_shocks: list[StressShock] = Field(default_factory=list)
    run_ids: list[str] = Field(default_factory=list)
    previous_portfolio_id: str | None = None
    paper_starting_capital: float | None = None
    paper_nav_history: list[PaperNavMark] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    as_of: datetime = Field(default_factory=utc_now)


class PortfolioReassessment(BaseModel):
    event_accepted: bool
    previous: Portfolio
    current: Portfolio
    explanation: list[str] = Field(default_factory=list)
