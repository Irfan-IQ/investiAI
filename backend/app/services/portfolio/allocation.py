"""Deterministic long-only allocation under position, sector and cash constraints.

No LLM output reaches this module. Weights come from the forecast probability only, and
every constraint is enforced in code. If the constraints make full investment impossible
the remainder stays in cash and that is reported, not silently rebalanced away.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

_EPSILON = 1e-9
_WEIGHT_PRECISION = 1_000_000


def _floor_weight(value: float) -> float:
    """Round weights down, never up: a cap must not be breached by presentation rounding."""
    return math.floor(value * _WEIGHT_PRECISION) / _WEIGHT_PRECISION


@dataclass(frozen=True)
class Candidate:
    ticker: str
    sector: str
    probability: float | None
    reference_price: float
    run_id: str | None = None


def _redistribute(
    weights: dict[str, float],
    *,
    budget: float,
    max_position: float,
    edges: dict[str, float],
) -> dict[str, float]:
    """Scale weights to the budget, honouring the per-position cap, iteratively."""
    capped: dict[str, float] = {}
    active = dict(weights)
    remaining_budget = budget

    while active and remaining_budget > _EPSILON:
        total_edge = sum(edges[t] for t in active)
        if total_edge <= _EPSILON:
            break
        newly_capped = False
        for ticker in list(active):
            proposed = remaining_budget * edges[ticker] / total_edge
            if proposed > max_position + _EPSILON:
                capped[ticker] = max_position
                del active[ticker]
                remaining_budget -= max_position
                newly_capped = True
        if not newly_capped:
            total_edge = sum(edges[t] for t in active)
            for ticker in active:
                capped[ticker] = remaining_budget * edges[ticker] / total_edge
            remaining_budget = 0.0
            break
    return capped


def allocate(
    candidates: list[Candidate],
    *,
    max_position: float,
    max_sector: float,
    min_cash: float,
    min_probability: float = 0.50,
) -> tuple[dict[str, float], list[str]]:
    """Return (weights by ticker, notes). Weights sum to at most 1 - min_cash."""
    if not all(math.isfinite(value) for value in (max_position, max_sector, min_cash, min_probability)):
        raise ValueError("allocation constraints must be finite")
    if not (0 < max_position <= 1 and 0 < max_sector <= 1 and 0 <= min_cash < 1 and 0 <= min_probability < 1):
        raise ValueError("allocation constraints are outside their permitted ranges")
    notes: list[str] = []
    investable = max(0.0, 1.0 - min_cash)

    eligible: list[Candidate] = []
    seen: set[str] = set()
    for candidate in candidates:
        if candidate.ticker in seen:
            notes.append(f"{candidate.ticker}: duplicate candidate excluded.")
            continue
        seen.add(candidate.ticker)
        if candidate.probability is None:
            notes.append(
                f"{candidate.ticker}: excluded, no probability was available for it."
            )
            continue
        if not math.isfinite(candidate.reference_price) or candidate.reference_price <= 0:
            notes.append(f"{candidate.ticker}: excluded, no usable reference price.")
            continue
        if not math.isfinite(candidate.probability) or not 0 <= candidate.probability <= 1:
            notes.append(f"{candidate.ticker}: excluded, probability is outside 0 to 1.")
            continue
        if candidate.probability <= min_probability:
            notes.append(
                f"{candidate.ticker}: excluded, modelled probability "
                f"{candidate.probability:.1%} does not exceed the "
                f"{min_probability:.0%} inclusion threshold for benchmark "
                "outperformance."
            )
            continue
        eligible.append(candidate)

    if not eligible:
        notes.append(
            "No holding met the inclusion rule, so the paper portfolio stays fully in cash."
        )
        return {}, notes

    edges = {c.ticker: c.probability - min_probability for c in eligible}
    weights = _redistribute(
        {c.ticker: 0.0 for c in eligible},
        budget=investable,
        max_position=max_position,
        edges=edges,
    )

    sectors: dict[str, list[str]] = {}
    for candidate in eligible:
        sectors.setdefault(candidate.sector, []).append(candidate.ticker)

    for sector, tickers in sectors.items():
        exposure = sum(weights.get(t, 0.0) for t in tickers)
        if exposure > max_sector + _EPSILON:
            scale = max_sector / exposure
            for ticker in tickers:
                weights[ticker] = weights.get(ticker, 0.0) * scale
            notes.append(
                f"{sector}: exposure trimmed from {exposure:.1%} to {max_sector:.0%} by the "
                "sector cap; the freed weight is held as cash rather than forced into "
                "another name."
            )

    total = sum(weights.values())
    if total > investable + _EPSILON:
        scale = investable / total
        weights = {t: w * scale for t, w in weights.items()}
    if total < investable - 0.01:
        notes.append(
            f"Only {total:.1%} of capital could be deployed within the constraints; "
            f"{1 - total:.1%} is held as residual cash."
        )

    return {t: _floor_weight(w) for t, w in weights.items() if w > _EPSILON}, notes
