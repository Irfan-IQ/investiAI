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


def _numbers(text: str) -> list[float]:
    values: list[float] = []
    for raw in _NUMBER_RE.findall(text):
        try:
            values.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return values


def _significant_words(text: str) -> set[str]:
    return {w for w in _WORD_RE.findall(text.lower()) if len(w) > 3 and w not in _STOPWORDS}


def _number_supported(value: float, passages: str) -> bool:
    candidates = _numbers(passages)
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

        return claim.model_copy(
            update={
                "validation_status": ValidationStatus.SUPPORTED,
                "validation_reason": f"supported by {len(known)} cited passage(s)",
            }
        )

    def validate_all(self, claims: list[Claim]) -> list[Claim]:
        return [self.validate(c) for c in claims]
