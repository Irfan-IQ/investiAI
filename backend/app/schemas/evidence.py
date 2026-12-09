"""Evidence and claim contracts. Every factual statement must trace to an Evidence row."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import (
    ClaimKind,
    Mode,
    SourceType,
    ValidationStatus,
    VerificationStatus,
    new_id,
    utc_now,
)


class Locator(BaseModel):
    """Where inside a source the passage sits, so a human can re-check it."""

    page: int | None = None
    section: str | None = None
    row: str | None = None
    date: str | None = None


class Provenance(BaseModel):
    provider: str
    publisher: str | None = None
    publisher_domain: str | None = None
    mode: Mode = Mode.LIVE
    retrieval_note: str | None = None


class Evidence(BaseModel):
    id: str = Field(default_factory=lambda: new_id("ev"))
    ticker: str
    source_type: SourceType
    source_url: str | None = None
    document_title: str
    published_at: datetime | None = None
    retrieved_at: datetime = Field(default_factory=utc_now)
    passage: str
    locator: Locator = Field(default_factory=Locator)
    content_hash: str
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    verification_reasons: list[str] = Field(default_factory=list)
    provenance: Provenance
    injection_flags: list[str] = Field(default_factory=list)
    origin_id: str | None = None

    @property
    def is_trusted(self) -> bool:
        return self.verification_status == VerificationStatus.VERIFIED


class QuarantinedItem(BaseModel):
    """Anything excluded from analyst context, with the reason kept for audit."""

    id: str = Field(default_factory=lambda: new_id("qr"))
    ticker: str | None = None
    source_type: SourceType
    source_url: str | None = None
    document_title: str
    passage: str
    verification_status: VerificationStatus
    reasons: list[str] = Field(default_factory=list)
    injection_flags: list[str] = Field(default_factory=list)
    origin_id: str | None = None
    quarantined_at: datetime = Field(default_factory=utc_now)


class Claim(BaseModel):
    id: str = Field(default_factory=lambda: new_id("cl"))
    text: str
    evidence_ids: list[str] = Field(default_factory=list)
    kind: ClaimKind = ClaimKind.FACT
    validation_status: ValidationStatus = ValidationStatus.UNSUPPORTED
    validation_reason: str | None = None
