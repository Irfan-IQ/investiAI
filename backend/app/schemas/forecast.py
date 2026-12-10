"""Forecast contract. A probability we cannot measure is reported as unavailable."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import CalibrationStatus, new_id, utc_now


class ForecastDiagnostics(BaseModel):
    """Everything a judge needs to decide whether to trust the number."""

    sample_size: int
    positive_cases: int
    lookback_trading_days: int
    base_rate: float | None = None
    brier_score: float | None = None
    baseline_brier_score: float | None = None
    model_brier_score: float | None = None
    training_rows: int | None = None
    validation_rows: int | None = None
    training_positive_rate: float | None = None
    validation_positive_rate: float | None = None
    validation_mean_probability: float | None = None
    validation_calibration_gap: float | None = None
    stock_lookback_return: float | None = None
    benchmark_lookback_return: float | None = None
    relative_lookback_return: float | None = None
    uncertainty_note: str | None = None
    validation_scheme: str | None = None
    purge_trading_days: int | None = None


class Forecast(BaseModel):
    id: str = Field(default_factory=lambda: new_id("fc"))
    event: str
    benchmark: str
    horizon_trading_days: int
    probability: float | None = Field(default=None, ge=0.0, le=1.0)
    direction: Literal["outperform", "underperform", "undetermined", "unavailable"] = "unavailable"
    method: str
    calibration_status: CalibrationStatus = CalibrationStatus.UNVALIDATED
    as_of: datetime = Field(default_factory=utc_now)
    evidence_ids: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    diagnostics: ForecastDiagnostics | None = None
    available: bool = True
    unavailable_reason: str | None = None


class ScenarioAdjustment(BaseModel):
    """A separately labelled scenario estimate. Never overwrites the statistical baseline."""

    id: str = Field(default_factory=lambda: new_id("sc"))
    label: str
    direction: Literal["positive", "negative", "ambiguous"] = "ambiguous"
    rationale: str
    rule_applied: str
    baseline_probability: float | None = None
    scenario_probability: float | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    is_hypothetical: bool = True
