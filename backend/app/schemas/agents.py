"""Analyst, rebuttal and judge contracts."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.common import AgentRole, Mode, new_id
from app.schemas.evidence import Claim


class AgentReport(BaseModel):
    id: str = Field(default_factory=lambda: new_id("ar"))
    role: AgentRole
    claims: list[Claim] = Field(default_factory=list)
    arguments: list[str] = Field(default_factory=list)
    counterarguments: list[str] = Field(default_factory=list)
    uncertainty: str
    proposed_outlook: str
    mode: Mode = Mode.LIVE
    model_name: str | None = None


class Rebuttal(BaseModel):
    """One bounded cross-examination round: role responds to an opponent."""

    id: str = Field(default_factory=lambda: new_id("rb"))
    role: AgentRole
    responds_to: AgentRole
    points: list[str] = Field(default_factory=list)
    concessions: list[str] = Field(default_factory=list)
    mode: Mode = Mode.LIVE


class Thesis(BaseModel):
    id: str = Field(default_factory=lambda: new_id("th"))
    summary: str
    beginner_explanation: str
    key_disagreements: list[str] = Field(default_factory=list)
    uncertainty: str
    supporting_claims: list[Claim] = Field(default_factory=list)
    outlook: str
    mode: Mode = Mode.LIVE
    model_name: str | None = None
