"""Inspectable research dependencies, uncertainty and decision history."""

from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel, Field

from app.schemas.common import AgentRole, VerificationStatus, utc_now
from app.schemas.evidence import Locator


class SourcePassage(BaseModel):
    evidence_id: str
    source_url: str | None = None
    document_title: str
    passage: str
    locator: Locator
    content_hash: str
    verification_status: VerificationStatus


class ClaimDependency(BaseModel):
    claim_id: str
    claim_text: str
    originating_agent: AgentRole
    sources: list[SourcePassage] = Field(default_factory=list)
    downstream_ids: list[str] = Field(default_factory=list)


class DependencyGraph(BaseModel):
    claims: list[ClaimDependency] = Field(default_factory=list)
    forecast_evidence_ids: list[str] = Field(default_factory=list)
    scenario_evidence_ids: list[str] = Field(default_factory=list)
    note: str = "Edges show explicit citations and possible downstream use, not proven causality."


class ConfidenceDiagnostics(BaseModel):
    assessment: str
    abstain: bool
    verified_documents: int
    quarantined_items: int
    independent_publishers: int
    stale_or_undated_documents: int
    opposing_outlooks: bool
    calibration_status: str | None = None
    conflicting_evidence_ids: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    note: str = "Rule-based research sufficiency assessment, not a calibrated probability."


class ExecutionMetrics(BaseModel):
    elapsed_ms: int = 0
    debate_cache_hit: bool = False
    llm_requests: int = 0
    estimated_tokens: int = 0
    note: str = "Token count is a character-based estimate; provider billing may differ."


class AuditEvent(BaseModel):
    run_id: str | None = None
    at: datetime = Field(default_factory=utc_now)
    stage: str
    decision: str
    detail: str
    evidence_ids: list[str] = Field(default_factory=list)


class EvidenceImpact(BaseModel):
    run_id: str
    evidence_id: str
    claim_ids: list[str] = Field(default_factory=list)
    thesis_may_depend: bool = False
    forecast_depends: bool = False
    scenario_depends: bool = False
    portfolio_ids: list[str] = Field(default_factory=list)
    note: str = "Impact is a conservative dependency trace; rerun research before acting on an invalidation."


class ShockPath(BaseModel):
    label: str
    research_run_id: str
    statistical_probability: float | None = None
    hypothetical_scenario_probability: float | None = None
    portfolio_id: str | None = None


class ShockCounterfactual(BaseModel):
    accepted_path: ShockPath | None = None
    rejected_path: ShockPath | None = None
    affected_evidence_ids: list[str] = Field(default_factory=list)
    affected_position_tickers: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
