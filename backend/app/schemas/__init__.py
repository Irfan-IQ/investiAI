"""Shared Pydantic contracts. Mirrored by frontend/src/types/contracts.ts."""

from app.schemas.agents import AgentReport, Rebuttal, Thesis
from app.schemas.common import (
    AgentRole,
    CalibrationStatus,
    ClaimKind,
    Mode,
    RunStatus,
    SourceType,
    ValidationStatus,
    VerificationStatus,
    content_hash,
    new_id,
    utc_now,
)
from app.schemas.evidence import Claim, Evidence, Locator, Provenance, QuarantinedItem
from app.schemas.forecast import Forecast, ForecastDiagnostics, ScenarioAdjustment
from app.schemas.portfolio import (
    ConstraintViolation,
    Holding,
    Portfolio,
    PortfolioConstraints,
    RiskMetrics,
    StressResult,
    StressShock,
)
from app.schemas.research import (
    CompanyInfo,
    FeedItem,
    MarketObservation,
    ResearchRun,
    RunDiff,
    StageStatus,
)

__all__ = [
    "AgentReport",
    "AgentRole",
    "CalibrationStatus",
    "Claim",
    "ClaimKind",
    "CompanyInfo",
    "ConstraintViolation",
    "Evidence",
    "FeedItem",
    "Forecast",
    "ForecastDiagnostics",
    "Holding",
    "Locator",
    "MarketObservation",
    "Mode",
    "Portfolio",
    "PortfolioConstraints",
    "Provenance",
    "QuarantinedItem",
    "Rebuttal",
    "ResearchRun",
    "RiskMetrics",
    "RunDiff",
    "RunStatus",
    "ScenarioAdjustment",
    "SourceType",
    "StageStatus",
    "StressResult",
    "StressShock",
    "Thesis",
    "ValidationStatus",
    "VerificationStatus",
    "content_hash",
    "new_id",
    "utc_now",
]
