"""Shared primitives for every contract: IDs, clocks, enums."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from enum import Enum
from uuid import uuid4


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:12]}"


def content_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:32]


class SourceType(str, Enum):
    MARKET_OBSERVATION = "market_observation"
    NEWS = "news"
    FILING = "filing"
    FEED_ITEM = "feed_item"


class VerificationStatus(str, Enum):
    VERIFIED = "verified"
    UNVERIFIED = "unverified"
    CONTRADICTED = "contradicted"
    MALICIOUS = "malicious"


class ClaimKind(str, Enum):
    FACT = "fact"
    INFERENCE = "inference"


class ValidationStatus(str, Enum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN_EVIDENCE = "unknown_evidence"
    NUMERIC_MISMATCH = "numeric_mismatch"


class AgentRole(str, Enum):
    BULL = "bull"
    BEAR = "bear"
    QUANT = "quant"
    JUDGE = "judge"


class RunStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETE = "complete"
    FAILED = "failed"
    PARTIAL = "partial"


class CalibrationStatus(str, Enum):
    """Never claim calibration we have not measured out-of-sample."""

    UNVALIDATED = "unvalidated"
    BACKTESTED = "backtested"
    UNAVAILABLE = "unavailable"


class Mode(str, Enum):
    """Whether a result came from a real provider or a labelled fixture."""

    LIVE = "live"
    FIXTURE = "fixture"
