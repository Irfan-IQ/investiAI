"""Paper portfolio construction, constraint checking and risk reporting.

Paper trading only. Nothing here connects to a broker, and no allocation implies a
guarantee against loss.
"""

from __future__ import annotations

import math
import pandas as pd

from app.config import Settings
from app.schemas.common import utc_now
from app.schemas.portfolio import (
    ConstraintViolation,
    Holding,
    Portfolio,
    PortfolioConstraints,
    RiskMetrics,
    StressResult,
    StressShock,
)
from app.services.portfolio.allocation import Candidate, allocate
from app.services.portfolio.stress import (
    DEFAULT_SHOCKS,
    apply_stress,
    max_drawdown,
    simulate_nav,
)

_TOLERANCE = 1e-6


class PortfolioService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def build(
        self,
        candidates: list[Candidate],
        *,
        virtual_capital: float | None = None,
        constraints: PortfolioConstraints | None = None,
        price_history: pd.DataFrame | None = None,
        observed_nav: pd.Series | None = None,
        shocks: list[StressShock] | None = None,
    ) -> Portfolio:
        capital = self._settings.virtual_capital if virtual_capital is None else virtual_capital
        if not math.isfinite(capital) or capital <= 0:
            raise ValueError("virtual capital must be positive and finite")
        limits = constraints or PortfolioConstraints()

        weights, notes = allocate(
            candidates,
            max_position=limits.max_position_weight,
            max_sector=limits.max_sector_weight,
            min_cash=limits.min_cash_weight,
            min_probability=limits.min_probability,
        )
        observed_drawdown = max_drawdown(observed_nav) if observed_nav is not None else None
        observed_breach = bool(
            observed_drawdown is not None
            and abs(observed_drawdown) > limits.drawdown_intervention
        )
        if observed_breach:
            weights = {}
            notes.append(
                "Observed drawdown breached the intervention threshold; new risk "
                "allocations were blocked and capital remains in cash."
            )
        if limits.min_probability < 0.50:
            notes.append(
                f"Inclusion threshold was lowered to {limits.min_probability:.0%}, below a "
                "coin flip: these holdings have no modelled edge over the benchmark."
            )
        by_ticker = {c.ticker: c for c in candidates}

        holdings: list[Holding] = []
        for ticker, weight in sorted(weights.items(), key=lambda kv: -kv[1]):
            candidate = by_ticker[ticker]
            value = capital * weight
            holdings.append(
                Holding(
                    ticker=ticker,
                    sector=candidate.sector,
                    weight=round(weight, 6),
                    value=round(value, 2),
                    shares=round(value / candidate.reference_price, 4),
                    reference_price=candidate.reference_price,
                    probability=candidate.probability,
                    run_id=candidate.run_id,
                )
            )

        invested = sum(h.weight for h in holdings)
        cash_weight = round(1.0 - invested, 6)
        sector_exposure: dict[str, float] = {}
        for holding in holdings:
            sector_exposure[holding.sector] = round(
                sector_exposure.get(holding.sector, 0.0) + holding.weight, 6
            )

        simulated_drawdown = None
        simulated_note = None
        if price_history is not None and weights:
            nav = simulate_nav(weights, price_history, virtual_capital=capital)
            if nav is not None:
                simulated_drawdown = max_drawdown(nav)
                simulated_note = (
                    f"Peak-to-trough of a {len(nav)}-session back-simulation of today's "
                    "weights. Hindsight on current weights, not a live track record."
                )

        drawdown_breached = observed_breach or bool(
            simulated_drawdown is not None
            and abs(simulated_drawdown) > limits.drawdown_intervention
        )

        risk = RiskMetrics(
            gross_exposure=round(invested, 6),
            cash_weight=cash_weight,
            largest_position_weight=round(max((h.weight for h in holdings), default=0.0), 6),
            largest_sector_weight=round(max(sector_exposure.values(), default=0.0), 6),
            concentration_hhi=round(sum(h.weight**2 for h in holdings), 6),
            observed_drawdown=observed_drawdown,
            simulated_drawdown=simulated_drawdown,
            simulated_drawdown_note=simulated_note,
            drawdown_breached=drawdown_breached,
        )

        violations = self._check(holdings, sector_exposure, cash_weight, limits, risk)
        if simulated_drawdown is not None and abs(simulated_drawdown) > limits.drawdown_intervention:
            notes.append(
                f"Simulated drawdown {simulated_drawdown:.1%} exceeds the "
                f"{limits.drawdown_intervention:.0%} intervention threshold: "
                "risk-increasing allocations are flagged and should be restricted."
            )

        stress_results: list[StressResult] = [
            apply_stress(holdings, shock, virtual_capital=capital)
            for shock in (shocks or list(DEFAULT_SHOCKS))
        ]

        notes.append(
            "Paper portfolio for education only. No broker is connected, no order is "
            "placed, and no constraint here protects against loss."
        )

        return Portfolio(
            virtual_capital=capital,
            holdings=holdings,
            cash=round(capital * cash_weight, 2),
            sector_exposure=sector_exposure,
            constraints=limits,
            risk_metrics=risk,
            violations=violations,
            stress_results=stress_results,
            notes=notes,
            as_of=utc_now(),
        )

    def _check(
        self,
        holdings: list[Holding],
        sector_exposure: dict[str, float],
        cash_weight: float,
        limits: PortfolioConstraints,
        risk: RiskMetrics,
    ) -> list[ConstraintViolation]:
        violations: list[ConstraintViolation] = []
        for holding in holdings:
            if holding.weight > limits.max_position_weight + _TOLERANCE:
                violations.append(
                    ConstraintViolation(
                        constraint="max_position_weight",
                        detail=(
                            f"{holding.ticker} at {holding.weight:.2%} exceeds "
                            f"{limits.max_position_weight:.0%}"
                        ),
                    )
                )
            if limits.long_only and holding.weight < -_TOLERANCE:
                violations.append(
                    ConstraintViolation(
                        constraint="long_only",
                        detail=f"{holding.ticker} has a negative weight",
                    )
                )
        for sector, exposure in sector_exposure.items():
            if exposure > limits.max_sector_weight + _TOLERANCE:
                violations.append(
                    ConstraintViolation(
                        constraint="max_sector_weight",
                        detail=(
                            f"{sector} at {exposure:.2%} exceeds "
                            f"{limits.max_sector_weight:.0%}"
                        ),
                    )
                )
        if cash_weight < limits.min_cash_weight - _TOLERANCE:
            violations.append(
                ConstraintViolation(
                    constraint="min_cash_weight",
                    detail=(
                        f"cash at {cash_weight:.2%} is below "
                        f"{limits.min_cash_weight:.0%}"
                    ),
                )
            )
        if risk.gross_exposure > 1.0 + _TOLERANCE:
            violations.append(
                ConstraintViolation(
                    constraint="gross_exposure",
                    detail=f"gross exposure {risk.gross_exposure:.2%} exceeds 100%",
                )
            )
        if risk.drawdown_breached:
            violations.append(
                ConstraintViolation(
                    constraint="drawdown_intervention",
                    detail=(
                        f"drawdown {risk.observed_drawdown if risk.observed_drawdown is not None else risk.simulated_drawdown:.2%} breaches the "
                        f"{limits.drawdown_intervention:.0%} threshold"
                    ),
                    severity="warning",
                )
            )
        return violations
