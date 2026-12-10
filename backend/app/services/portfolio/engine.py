"""Paper portfolio construction, constraint checking and risk reporting.

Paper trading only. Nothing here connects to a broker, and no allocation implies a
guarantee against loss.
"""

from __future__ import annotations

import math
import pandas as pd
from datetime import datetime, timezone

from app.config import Settings
from app.schemas.common import utc_now
from app.schemas.portfolio import (
    ConstraintViolation,
    Holding,
    Portfolio,
    PortfolioConstraints,
    PaperNavMark,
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
        paper_nav_history: list[PaperNavMark] | None = None,
        paper_starting_capital: float | None = None,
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
        history = list(paper_nav_history or [])
        observed_nav = observed_nav if observed_nav is not None else (
            pd.Series([point.value for point in history]) if history else None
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
            observed_drawdown_note=(
                "Peak-to-trough of provider-dated paper NAV marks after creation; "
                "not a live traded portfolio return."
                if observed_drawdown is not None else None
            ),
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

        selected_shocks = list(shocks) if shocks is not None else list(DEFAULT_SHOCKS)
        stress_results: list[StressResult] = [
            apply_stress(holdings, shock, virtual_capital=capital)
            for shock in selected_shocks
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
            stress_shocks=selected_shocks,
            run_ids=list(dict.fromkeys(c.run_id for c in candidates if c.run_id)),
            paper_nav_history=history,
            paper_starting_capital=paper_starting_capital if paper_starting_capital is not None else capital,
            notes=notes,
            as_of=utc_now(),
        )

    def reassess(
        self, previous: Portfolio, candidates: list[Candidate],
        *, price_history: pd.DataFrame | None = None,
    ) -> Portfolio:
        """Propose a new constrained paper allocation using trusted forecast inputs."""
        path = pd.Series([
            previous.paper_starting_capital or previous.virtual_capital,
            *[point.value for point in previous.paper_nav_history],
        ]) if previous.paper_nav_history else None
        capital = previous.paper_nav_history[-1].value if previous.paper_nav_history else previous.virtual_capital
        updated = self.build(
            candidates, virtual_capital=capital, constraints=previous.constraints,
            price_history=price_history, observed_nav=path,
            paper_nav_history=previous.paper_nav_history,
            paper_starting_capital=previous.paper_starting_capital or previous.virtual_capital,
            shocks=previous.stress_shocks or None,
        )
        updated.previous_portfolio_id = previous.id
        updated.notes.append("Proposed paper reassessment only; existing holdings were not traded.")
        return updated

    def record_paper_mark(
        self, portfolio: Portfolio, *, as_of: datetime,
        closing_prices: dict[str, float], provider: str,
    ) -> Portfolio:
        """Mark existing paper holdings at a later close and update observed risk."""
        date = as_of.astimezone(timezone.utc) if as_of.tzinfo else as_of.replace(tzinfo=timezone.utc)
        last_date = portfolio.paper_nav_history[-1].as_of if portfolio.paper_nav_history else portfolio.as_of
        if date.date() <= last_date.date():
            raise ValueError("paper mark requires a later market session")
        value = portfolio.cash
        for holding in portfolio.holdings:
            price = closing_prices.get(holding.ticker)
            if price is None or not math.isfinite(price) or price <= 0:
                raise ValueError(f"missing or invalid closing price for {holding.ticker}")
            value += holding.shares * price
        if not math.isfinite(value) or value <= 0:
            raise ValueError("paper NAV must be positive and finite")
        marks = [*portfolio.paper_nav_history, PaperNavMark(as_of=date, value=round(value, 2), provider=provider)]
        path = pd.Series([portfolio.paper_starting_capital or portfolio.virtual_capital,
                          *[point.value for point in marks]])
        observed = max_drawdown(path)
        risk = portfolio.risk_metrics.model_copy(update={
            "observed_drawdown": observed,
            "observed_drawdown_note": "Peak-to-trough of delayed-close paper marks since creation; no trades were executed.",
            "drawdown_breached": portfolio.risk_metrics.drawdown_breached or bool(
                observed is not None and abs(observed) > portfolio.constraints.drawdown_intervention
            ),
        })
        violations = [v for v in portfolio.violations if v.constraint != "drawdown_intervention"]
        violations.extend(v for v in self._check(
            portfolio.holdings, portfolio.sector_exposure, risk.cash_weight,
            portfolio.constraints, risk,
        ) if v.constraint == "drawdown_intervention")
        return portfolio.model_copy(update={
            "paper_nav_history": marks, "risk_metrics": risk, "violations": violations,
            "notes": [*portfolio.notes, f"Paper NAV marked from {provider} close on {date.date()}; no trade executed."],
        })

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
