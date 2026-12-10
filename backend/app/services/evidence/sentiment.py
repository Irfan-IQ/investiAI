"""Lightweight, deterministic local sentiment analysis with source references.

Runs strictly over verified non-market evidence (news, filings, verified feed items)
without consuming LLM tokens or external APIs. Every sentiment item links back to its
exact Evidence ID, URL, publisher and timestamp.
"""

from __future__ import annotations

import re

from app.schemas.common import SourceType
from app.schemas.evidence import Evidence
from app.schemas.research import SentimentItem, SentimentSummary

_TOKEN_RE = re.compile(r"[a-z]+(?:'[a-z]+)?")

_NEGATIONS: frozenset[str] = frozenset(
    {"not", "no", "never", "neither", "nor", "without", "didn't", "doesn't", "don't", "failed", "unable"}
)

_POSITIVE_TERMS: frozenset[str] = frozenset(
    {
        "approve",
        "approved",
        "beat",
        "beats",
        "boost",
        "boosted",
        "contract",
        "contracts",
        "deal",
        "deals",
        "dividend",
        "expansion",
        "gain",
        "gains",
        "grew",
        "growth",
        "higher",
        "improve",
        "improved",
        "improvement",
        "modernisation",
        "modernization",
        "order",
        "orders",
        "outperform",
        "outperformed",
        "profit",
        "profitable",
        "profits",
        "rally",
        "record",
        "recovery",
        "resilient",
        "rise",
        "risen",
        "rose",
        "secured",
        "strong",
        "surge",
        "surged",
        "upgrade",
        "upgraded",
        "win",
        "wins",
        "won",
    }
)

_NEGATIVE_TERMS: frozenset[str] = frozenset(
    {
        "adversely",
        "bankruptcy",
        "concern",
        "concerns",
        "cut",
        "cuts",
        "decline",
        "declined",
        "default",
        "defaulted",
        "downgrade",
        "downgraded",
        "drop",
        "dropped",
        "fall",
        "fallen",
        "fell",
        "fine",
        "fined",
        "fraud",
        "hike",
        "hiked",
        "inflation",
        "investigation",
        "lawsuit",
        "layoff",
        "layoffs",
        "loss",
        "losses",
        "lower",
        "lowered",
        "miss",
        "missed",
        "penalty",
        "pressure",
        "probe",
        "risk",
        "risks",
        "shrink",
        "slump",
        "slumped",
        "slowdown",
        "tightening",
        "warning",
        "weak",
        "weakness",
    }
)


def score_text_sentiment(text: str) -> tuple[str, float, list[str], list[str]]:
    """Return (label, score, matched_positive, matched_negative) for one text."""
    tokens = _TOKEN_RE.findall(text.lower())
    pos_hits: list[str] = []
    neg_hits: list[str] = []

    for idx, token in enumerate(tokens):
        negated = any(tokens[j] in _NEGATIONS for j in range(max(0, idx - 3), idx))
        if token in _POSITIVE_TERMS:
            if negated:
                neg_hits.append(f"not {token}")
            else:
                pos_hits.append(token)
        elif token in _NEGATIVE_TERMS:
            if negated:
                pos_hits.append(f"not {token}")
            else:
                neg_hits.append(token)

    total = len(pos_hits) + len(neg_hits)
    score = round((len(pos_hits) - len(neg_hits)) / total, 4) if total else 0.0
    if score >= 0.2:
        label = "positive"
    elif score <= -0.2:
        label = "negative"
    else:
        label = "neutral"
    return label, score, sorted(set(pos_hits)), sorted(set(neg_hits))


def analyze_evidence_sentiment(evidence: list[Evidence]) -> SentimentSummary:
    """Compute local sentiment across verified news, filings and verified feed items."""
    items: list[SentimentItem] = []
    for entry in evidence:
        if not entry.is_trusted or entry.source_type == SourceType.MARKET_OBSERVATION:
            continue
        label, score, pos_hits, neg_hits = score_text_sentiment(
            f"{entry.document_title}. {entry.passage}"
        )
        items.append(
            SentimentItem(
                evidence_id=entry.id,
                source_type=entry.source_type,
                document_title=entry.document_title,
                source_url=entry.source_url,
                publisher=entry.provenance.publisher or entry.provenance.provider,
                published_at=entry.published_at,
                label=label,
                score=score,
                matched_positive=pos_hits,
                matched_negative=neg_hits,
            )
        )

    if not items:
        return SentimentSummary(overall_label="unavailable")

    pos_count = sum(1 for item in items if item.label == "positive")
    neg_count = sum(1 for item in items if item.label == "negative")
    neu_count = sum(1 for item in items if item.label == "neutral")
    avg_score = round(sum(item.score for item in items) / len(items), 4)

    if pos_count > 0 and neg_count > 0 and abs(avg_score) < 0.2:
        overall = "mixed"
    elif avg_score >= 0.2:
        overall = "positive"
    elif avg_score <= -0.2:
        overall = "negative"
    else:
        overall = "neutral"

    return SentimentSummary(
        overall_label=overall,
        average_score=avg_score,
        positive_count=pos_count,
        negative_count=neg_count,
        neutral_count=neu_count,
        evidence_ids=[item.evidence_id for item in items],
        items=items,
    )
