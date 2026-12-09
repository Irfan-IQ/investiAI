"""Provider-agnostic ingestion types."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.schemas.common import Mode, SourceType


@dataclass
class RawDocument:
    """A normalised, timestamped document before verification turns it into Evidence."""

    title: str
    text: str
    source_type: SourceType
    provider: str
    url: str | None = None
    publisher: str | None = None
    publisher_domain: str | None = None
    published_at: datetime | None = None
    mode: Mode = Mode.LIVE
    retrieval_note: str | None = None
    extra: dict[str, str] = field(default_factory=dict)
