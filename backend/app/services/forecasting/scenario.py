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
        magnitude=0.0,
        rationale=(
            "A policy rate change moves the discount rate for every listed company. Its "
            "effect on one stock *relative to the index* is not determined by the event "
            "itself, so the relative-performance probability is left unchanged."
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
        magnitude=0.04,
        rationale=(
            "Company-specific earnings news is the main channel through which a single "
            "stock diverges from the index. A clear company-specific outcome can support "
            "a scenario shift; ambiguous wording leaves it unchanged. The size is a "
            "declared assumption."
        ),
    ),
    ScenarioRule(
        category="regulatory_or_legal",
        pattern=re.compile(
            r"\b(sebi|cci|nclt|tribunal|court|penalt\w+|fine[ds]?|"
            r"regulator\w*\s+(order|action|approval)|ban(ned)?|approval|approved)\b",
            re.IGNORECASE,
        ),
        magnitude=0.04,
        rationale=(
            "A verified regulatory or legal outcome may be company-specific. Approval "
            "and adverse action have opposite implications; the passage determines the "
            "direction and mixed wording leaves it ambiguous."
        ),
    ),
    ScenarioRule(
        category="contract_or_order_event",
        pattern=re.compile(
            r"\b(wins?|won|secures?|secured|bags?|bagged|awarded|lost|cancelled|canceled|terminated|revoked)\b[^.\n]{0,50}"
            r"\b(contract|deal|order|project|mandate|tender)\b",
            re.IGNORECASE,
        ),
        magnitude=0.03,
        rationale=(
            "A verified contract outcome can alter company-specific revenue visibility "
            "relative to the index; a win and a loss have opposite directions."
        ),
    ),
)

_DIRECTION_CUES: dict[str, tuple[re.Pattern[str], re.Pattern[str]]] = {
    "earnings_or_guidance": (
        re.compile(r"\b(beat(s)? estimates|profit (rose|grew|jumped)|revenue (rose|grew)|margin expansion|guidance (raised|upgraded)|raised guidance)\b", re.I),
        re.compile(r"\b(miss(ed)? estimates|profit (fell|declined|dropped)|revenue (fell|declined)|margin contraction|guidance (was )?(cut|lowered|downgraded)|cut guidance|loss widened)\b", re.I),
    ),
    "regulatory_or_legal": (
        re.compile(r"\b(approval (granted|received)|approved by|\bapproved\b|cleared by|ban lifted|penalty overturned|overturned the penalty|case dismissed)\b", re.I),
        re.compile(r"\b(fined?|ban(ned)?|investigation|probe|approval (denied|rejected)|not approved|suspended|adverse order|penalt\w*)\b", re.I),
    ),
    "contract_or_order_event": (
        re.compile(r"\b(won|wins?|secured|awarded|bagged)\b[^.\n]{0,50}\b(contract|deal|order|project|mandate|tender)\b", re.I),
        re.compile(r"\b(lost|cancelled|canceled|terminated|revoked)\b[^.\n]{0,50}\b(contract|deal|order|project|mandate|tender)\b", re.I),
    ),
}


def _resolve_direction(rule: ScenarioRule, text: str) -> tuple[str, str]:
    if rule.category == "monetary_policy":
        return "none", "market-wide policy effects on relative performance are ambiguous"
    positive, negative = _DIRECTION_CUES[rule.category]
    has_positive, has_negative = bool(positive.search(text)), bool(negative.search(text))
    if rule.category == "regulatory_or_legal":
        # These phrases mention a sanction while explicitly reversing it.
        remaining = re.sub(r"\b(penalty overturned|overturned the penalty|ban lifted)\b", "", text, flags=re.I)
        has_negative = bool(negative.search(remaining))
    if has_positive and not has_negative:
        return "up", "verified passage states a positive company-specific outcome"
    if has_negative and not has_positive:
        return "down", "verified passage states an adverse company-specific outcome"
    return "none", "wording is directionally ambiguous or mixed, so no shift is applied"


def build_scenario(
    *, forecast: Forecast, new_evidence: list[Evidence]
) -> ScenarioAdjustment | None:
    """Return a labelled scenario estimate, or None when no documented rule fires."""
    new_evidence = [e for e in new_evidence if e.is_trusted]
    if not new_evidence or not forecast.available or forecast.probability is None:
        return None

    for rule in RULES:
        matches = [
            e for e in new_evidence if rule.pattern.search(f"{e.document_title} {e.passage}")
        ]
        if not matches:
            continue

        text = " ".join(e.passage for e in matches)
        direction, direction_note = _resolve_direction(rule, text)

        if rule.magnitude == 0.0 or direction == "none":
            # With no magnitude the direction reading is irrelevant, so leave it out.
            note = "" if rule.magnitude == 0.0 else f" {direction_note.capitalize()}."
            return ScenarioAdjustment(
                label=f"Verified {rule.category.replace('_', ' ')} event",
                direction="ambiguous",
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
            direction="positive" if direction == "up" else "negative",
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
