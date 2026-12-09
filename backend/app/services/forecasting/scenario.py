"""Scenario overlay for verified events.

The statistical forecast is never overwritten. When a *verified* event matches one of the
documented rules below we publish a separate, explicitly hypothetical scenario estimate
alongside it, and we say that the magnitude is a declared assumption rather than a fitted
quantity. Events that match no rule leave the probability unchanged, and that is reported
too: not every shock should move a number.

Unverified or quarantined content never reaches this code.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.schemas.evidence import Evidence
from app.schemas.forecast import Forecast, ScenarioAdjustment


@dataclass(frozen=True)
class ScenarioRule:
    category: str
    pattern: re.Pattern[str]
    direction: str  # "up", "down" or "unclear"
    magnitude: float  # probability points, a declared assumption
    rationale: str


# Magnitudes are deliberately small and uniform: they encode "this matters a little, in
# this direction", not a fitted effect size. They are assumptions, and labelled as such.
RULES: tuple[ScenarioRule, ...] = (
    ScenarioRule(
        category="monetary_policy",
        pattern=re.compile(
            r"\b(rbi|reserve\s+bank)\b[^.\n]{0,60}\b(repo|rate|policy|mpc)\b"
            r"|\b(repo\s+rate|rate\s+(hike|cut)|monetary\s+policy)\b",
            re.IGNORECASE,
        ),
        direction="unclear",
        magnitude=0.0,
        rationale=(
            "A policy rate change moves the discount rate for every listed company. Its "
            "effect on one stock *relative to the index* is not determined by the event "
            "itself, so the relative-performance probability is left unchanged and the "
            "uncertainty is widened instead."
        ),
    ),
    ScenarioRule(
        category="earnings_or_guidance",
        pattern=re.compile(
            r"\b(q[1-4]\s+results?|quarterly\s+results?|earnings|guidance|"
            r"profit\s+(rose|fell|jumped|declined)|revenue\s+(rose|fell|growth)|"
            r"margin\s+(expansion|contraction)|beat\s+estimates|missed\s+estimates)\b",
            re.IGNORECASE,
        ),
        direction="unclear",
        magnitude=0.04,
        rationale=(
            "Company-specific earnings news is the main channel through which a single "
            "stock diverges from the index, so a verified earnings event justifies a "
            "scenario shift. The direction is read from the wording of the verified "
            "passage; the size is a declared assumption."
        ),
    ),
    ScenarioRule(
        category="regulatory_or_legal",
        pattern=re.compile(
            r"\b(sebi|cci|nclt|tribunal|court|penalt\w+|fine[ds]?|"
            r"regulator\w*\s+(order|action|approval)|ban(ned)?)\b",
            re.IGNORECASE,
        ),
        direction="down",
        magnitude=0.04,
        rationale=(
            "A verified adverse regulatory or legal outcome is company-specific and "
            "typically raises the cost of doing business relative to peers."
        ),
    ),
    ScenarioRule(
        category="contract_or_order_win",
        pattern=re.compile(
            r"\b(wins?|won|secures?|secured|bags?|bagged|awarded)\b[^.\n]{0,50}"
            r"\b(contract|deal|order|project|mandate|tender)\b",
            re.IGNORECASE,
        ),
        direction="up",
        magnitude=0.03,
        rationale=(
            "A verified new contract adds company-specific revenue visibility that the "
            "index does not share."
        ),
    ),
)

_POSITIVE_WORDS = re.compile(
    r"\b(beat|beats|rose|rise|jumped|surge\w*|growth|expansion|upgrade\w*|"
    r"higher|strong\w*|record|wins?|won|approval)\b",
    re.IGNORECASE,
)
_NEGATIVE_WORDS = re.compile(
    r"\b(miss\w*|fell|fall|decline\w*|drop\w*|slump\w*|contraction|downgrade\w*|"
    r"lower|weak\w*|loss|cut|penalt\w+|fine[ds]?|ban\w*)\b",
    re.IGNORECASE,
)


def _resolve_direction(rule: ScenarioRule, text: str) -> tuple[str, str]:
    if rule.direction != "unclear":
        return rule.direction, f"rule direction fixed as '{rule.direction}'"
    positives = len(_POSITIVE_WORDS.findall(text))
    negatives = len(_NEGATIVE_WORDS.findall(text))
    if positives > negatives:
        return "up", f"wording leans positive ({positives} vs {negatives} markers)"
    if negatives > positives:
        return "down", f"wording leans negative ({negatives} vs {positives} markers)"
    return "none", "wording is directionally ambiguous, so no shift is applied"


def build_scenario(
    *, forecast: Forecast, new_evidence: list[Evidence]
) -> ScenarioAdjustment | None:
    """Return a labelled scenario estimate, or None when no documented rule fires."""
    if not new_evidence or not forecast.available or forecast.probability is None:
        return None

    for rule in RULES:
        matches = [
            e for e in new_evidence if rule.pattern.search(f"{e.document_title} {e.passage}")
        ]
        if not matches:
            continue

        text = " ".join(f"{e.document_title} {e.passage}" for e in matches)
        direction, direction_note = _resolve_direction(rule, text)

        if rule.magnitude == 0.0 or direction == "none":
            # With no magnitude the direction reading is irrelevant, so leave it out.
            note = "" if rule.magnitude == 0.0 else f" {direction_note.capitalize()}."
            return ScenarioAdjustment(
                label=f"Verified {rule.category.replace('_', ' ')} event",
                rationale=f"{rule.rationale}{note}",
                rule_applied=(
                    f"{rule.category}: no change to the relative-performance probability"
                ),
                baseline_probability=forecast.probability,
                scenario_probability=forecast.probability,
                evidence_ids=[e.id for e in matches],
                is_hypothetical=True,
            )

        delta = rule.magnitude if direction == "up" else -rule.magnitude
        scenario_probability = min(0.95, max(0.05, forecast.probability + delta))
        return ScenarioAdjustment(
            label=f"Verified {rule.category.replace('_', ' ')} event",
            rationale=f"{rule.rationale} {direction_note.capitalize()}.",
            rule_applied=(
                f"{rule.category}: {direction} {abs(delta) * 100:.0f} probability points "
                "(declared assumption, not a fitted effect size)"
            ),
            baseline_probability=forecast.probability,
            scenario_probability=round(scenario_probability, 4),
            evidence_ids=[e.id for e in matches],
            is_hypothetical=True,
        )

    return None
