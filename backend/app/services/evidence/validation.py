"""Validate agent claims against the evidence set.

A claim survives only if:
  * every cited evidence ID exists in this run's trusted evidence, and
  * a factual claim cites at least one piece of evidence, and
  * every number in the claim appears in a cited passage, and
  * the claim shares meaningful wording with a cited passage.

Rejecting a claim for a missing ID is not enough: a real ID attached to an unrelated
passage is also rejected.
"""

from __future__ import annotations

import re

from app.schemas.common import ClaimKind, ValidationStatus
from app.schemas.evidence import Claim, Evidence

_NUMBER_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
_WORD_RE = re.compile(r"[a-z0-9]+")
_NUMERIC_TOLERANCE = 0.02

_STOPWORDS = frozenset(
    """a an the and or but if then than that this these those of for to in on at by with from
    is are was were be been being as it its it's into over under about above below after before
    not no nor so such very more most less least much many few own same too can will just should
    now also however while during between against because they them their there here when where
    which who whom whose what why how all any both each other some only than yet still per vs
    company stock share shares price prices market markets investor investors""".split()
)


def extract_numbers(text: str) -> list[float]:
    values: list[float] = []
    for raw in _NUMBER_RE.findall(text):
        try:
            values.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return values


def _numbers(text: str) -> list[float]:
    return extract_numbers(text)


def _stem(word: str) -> str:
    if word == "growth":
        return "grow"
    for suffix in ("ings", "ing", "ied", "ies", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _significant_words(text: str) -> set[str]:
    return {_stem(w) for w in _WORD_RE.findall(text.lower()) if len(w) > 3 and w not in _STOPWORDS}


def number_supported(value: float, passages: str) -> bool:
    candidates = extract_numbers(passages)
    for candidate in candidates:
        if value == candidate:
            return True
        scale = max(abs(value), abs(candidate), 1e-9)
        if abs(value - candidate) / scale <= _NUMERIC_TOLERANCE:
            return True
        # A claim may quote a percentage the passage expresses as a fraction, or vice versa.
        for converted in (candidate * 100.0, candidate / 100.0):
            scale = max(abs(value), abs(converted), 1e-9)
            if abs(value - converted) / scale <= _NUMERIC_TOLERANCE:
                return True
    return False


def _number_supported(value: float, passages: str) -> bool:
    return number_supported(value, passages)


_NEGATION_RE = re.compile(
    r"\b(not|no|never|neither|nor|without|didn't|did not|doesn't|does not|hasn't|has not|denied)\b",
    re.IGNORECASE,
)

_POLARITY_PAIRS: tuple[tuple[frozenset[str], frozenset[str]], ...] = (
    (
        frozenset({"rose", "risen", "rise", "raised", "hiked", "hike", "increased", "increase", "grew", "growth", "gain", "gains", "surged", "higher", "outperformed", "beat", "beats"}),
        frozenset({"fell", "fallen", "fall", "cut", "cuts", "lowered", "lower", "slashed", "decreased", "decrease", "declined", "decline", "loss", "losses", "dropped", "drop", "underperformed", "lagged", "missed", "miss"}),
    ),
    (
        frozenset({"approved", "approve", "confirmed", "confirm", "won", "win", "secured", "signed", "accepted"}),
        frozenset({"rejected", "reject", "cancelled", "canceled", "cancel", "lost", "denied", "deny", "terminated", "failed"}),
    ),
    (
        frozenset({"profit", "profits", "profitable", "surplus"}),
        frozenset({"loss", "losses", "deficit", "bankrupt", "bankruptcy", "insolvency"}),
    ),
)


def _negated_topics(text: str) -> set[str]:
    """Significant words appearing within a short window after a negation cue."""
    tokens = _WORD_RE.findall(text.lower())
    negated: set[str] = set()
    for idx, token in enumerate(tokens):
        if token in {"not", "no", "never", "neither", "nor", "without", "didn", "doesn", "hasn", "denied"}:
            for j in range(idx + 1, min(len(tokens), idx + 5)):
                if len(tokens[j]) > 3 and tokens[j] not in _STOPWORDS:
                    negated.add(_stem(tokens[j]))
    return negated


def find_contradiction(statement: str, passage: str) -> str | None:
    """Detect obvious polarity or negation contradictions on a shared topic."""
    stmt_words = _significant_words(statement)
    pass_words = _significant_words(passage)
    shared = stmt_words & pass_words
    if len(shared) < 2 and not (shared and min(len(stmt_words), len(pass_words)) <= 3):
        return None

    stmt_tokens = set(_WORD_RE.findall(statement.lower()))
    pass_tokens = set(_WORD_RE.findall(passage.lower()))
    for pos_side, neg_side in _POLARITY_PAIRS:
        stmt_pos = bool(stmt_tokens & pos_side)
        stmt_neg = bool(stmt_tokens & neg_side)
        pass_pos = bool(pass_tokens & pos_side)
        pass_neg = bool(pass_tokens & neg_side)
        if (stmt_pos and not stmt_neg and pass_neg and not pass_pos) or (
            stmt_neg and not stmt_pos and pass_pos and not pass_neg
        ):
            return "directional or outcome polarity conflicts with cited passage"

    stmt_negated = _negated_topics(statement)
    pass_negated = _negated_topics(passage)
    if (stmt_negated & pass_words - pass_negated) or (pass_negated & stmt_words - stmt_negated):
        return "negation polarity conflicts with cited passage"

    return None


class ClaimValidator:
    """Checks claims against a fixed evidence set. Does not mutate the evidence."""

    def __init__(self, evidence: list[Evidence]) -> None:
        self._by_id = {e.id: e for e in evidence}

    def validate(self, claim: Claim) -> Claim:
        known = [eid for eid in claim.evidence_ids if eid in self._by_id]
        unknown = [eid for eid in claim.evidence_ids if eid not in self._by_id]

        if unknown:
            return claim.model_copy(
                update={
                    "validation_status": ValidationStatus.UNKNOWN_EVIDENCE,
                    "validation_reason": (
                        f"cited evidence not in this run: {', '.join(unknown[:3])}"
                    ),
                }
            )

        if claim.kind == ClaimKind.FACT and not known:
            return claim.model_copy(
                update={
                    "validation_status": ValidationStatus.UNSUPPORTED,
                    "validation_reason": "factual claim cites no evidence",
                }
            )

        if claim.kind == ClaimKind.INFERENCE and not known:
            # An inference may reason beyond a single passage, but must be labelled.
            return claim.model_copy(
                update={
                    "validation_status": ValidationStatus.SUPPORTED,
                    "validation_reason": "inference with no direct citation; shown as opinion",
                }
            )

        passages = "\n".join(
            f"{self._by_id[eid].document_title}\n{self._by_id[eid].passage}" for eid in known
        )

        unsupported_numbers = [
            value for value in _numbers(claim.text) if not _number_supported(value, passages)
        ]
        if unsupported_numbers:
            return claim.model_copy(
                update={
                    "validation_status": ValidationStatus.NUMERIC_MISMATCH,
                    "validation_reason": (
                        "numbers absent from cited passages: "
                        + ", ".join(f"{v:g}" for v in unsupported_numbers[:4])
                    ),
                }
            )

        claim_words = _significant_words(claim.text)
        passage_words = _significant_words(passages)
        if claim_words:
            overlap = len(claim_words & passage_words) / len(claim_words)
            if overlap < 0.25:
                return claim.model_copy(
                    update={
                        "validation_status": ValidationStatus.UNSUPPORTED,
                        "validation_reason": (
                            f"cited passage does not discuss this claim "
                            f"(term overlap {overlap:.0%})"
                        ),
                    }
                )

        contradiction = find_contradiction(claim.text, passages)
        if contradiction:
            return claim.model_copy(
                update={
                    "validation_status": ValidationStatus.UNSUPPORTED,
                    "validation_reason": f"contradicts cited passage: {contradiction}",
                }
            )

        return claim.model_copy(
            update={
                "validation_status": ValidationStatus.SUPPORTED,
                "validation_reason": f"supported by {len(known)} cited passage(s)",
            }
        )

    def validate_all(self, claims: list[Claim]) -> list[Claim]:
        return [self.validate(c) for c in claims]

    def _all_passages(self) -> str:
        return "\n".join(
            f"{e.document_title}\n{e.passage}" for e in self._by_id.values()
        )

    def validate_text(
        self,
        text: str,
        *,
        allowed_numbers: set[float] | None = None,
        masked_tokens: tuple[str, ...] = (),
    ) -> str | None:
        """Return a rejection reason if prose contains unsupported numbers or contradictions."""
        if not text or not self._by_id:
            return None
        cleaned = text
        for token in masked_tokens:
            if token:
                cleaned = re.sub(re.escape(token), " ", cleaned, flags=re.IGNORECASE)
        all_passages = self._all_passages()
        allowed = allowed_numbers or set()
        unsupported = [
            value
            for value in extract_numbers(cleaned)
            if value not in allowed and not number_supported(value, all_passages)
        ]
        if unsupported:
            return (
                "unsupported number(s): "
                + ", ".join(f"{v:g}" for v in unsupported[:4])
            )
        for ev in self._by_id.values():
            contradiction = find_contradiction(text, f"{ev.document_title}\n{ev.passage}")
            if contradiction:
                return f"contradicts {ev.id}: {contradiction}"
        return None

    def validate_text_items(
        self,
        items: list[str],
        *,
        allowed_numbers: set[float] | None = None,
        masked_tokens: tuple[str, ...] = (),
    ) -> tuple[list[str], list[str]]:
        """Filter a list of prose items, returning (kept, rejection_reasons)."""
        kept: list[str] = []
        reasons: list[str] = []
        for item in items:
            reason = self.validate_text(
                item, allowed_numbers=allowed_numbers, masked_tokens=masked_tokens
            )
            if reason:
                reasons.append(reason)
            else:
                kept.append(item)
        return kept, reasons
