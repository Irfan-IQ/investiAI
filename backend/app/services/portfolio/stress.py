"""Stress testing and drawdown measurement.

A stress loss is a hypothetical: "if these shocks happened, the book would lose X".
A drawdown is a peak-to-trough path measurement. They are different numbers and are
reported under different names.
"""

from __future__ import annotations

import math
import pandas as pd

from app.schemas.portfolio import Holding, StressResult, StressShock

DEFAULT_SHOCKS: tuple[StressShock, ...] = (
    StressShock(label="Broad market down 5%", market_shock=-0.05),
    StressShock(label="Broad market down 10%", market_shock=-0.10),
    StressShock(label="Broad market down 20% (severe)", market_shock=-0.20),
)


def apply_stress(
    holdings: list[Holding], shock: StressShock, *, virtual_capital: float
) -> StressResult:
    """Weighted asset shock. Cash is unaffected; long-only book, so losses are linear."""
    if not math.isfinite(virtual_capital) or virtual_capital <= 0:
        raise ValueError("virtual capital must be positive and finite")
    for move in [shock.market_shock, *shock.ticker_shocks.values()]:
        if move is not None and (not math.isfinite(move) or move < -1):
            raise ValueError("asset shock must be finite and at least -100%")
    per_holding: dict[str, float] = {}
    total_loss = 0.0
    for holding in holdings:
        move = shock.ticker_shocks.get(holding.ticker)
        if move is None:
            move = shock.market_shock if shock.market_shock is not None else 0.0
        loss = holding.value * move
        per_holding[holding.ticker] = round(loss, 2)
        total_loss += loss
    return StressResult(
        label=shock.label,
        hypothetical_loss_value=round(total_loss, 2),
        hypothetical_loss_pct=round(total_loss / virtual_capital, 6)
        if virtual_capital
        else 0.0,
        per_holding=per_holding,
    )


def max_drawdown(nav_series: pd.Series) -> float | None:
    """Peak-to-trough drawdown of a NAV path, as a negative-or-zero fraction."""
    if nav_series is None or len(nav_series) < 2:
        return None
    numeric = pd.to_numeric(nav_series, errors="coerce")
    if not numeric.notna().all() or not numeric.map(math.isfinite).all() or (numeric <= 0).any():
        raise ValueError("NAV history must contain positive finite values")
    running_peak = nav_series.cummax()
    drawdowns = nav_series / running_peak - 1.0
    value = float(drawdowns.min())
    return round(value, 6)


def simulate_nav(
    weights: dict[str, float], price_frame: pd.DataFrame, *, virtual_capital: float
) -> pd.Series | None:
    """NAV path the current weights *would* have produced over the given price history.

    This is hindsight on today's weights, not a live track record, and the caller must
    label it as simulated.
    """
    usable = list(weights)
    if not usable or not set(usable).issubset(price_frame.columns) or len(price_frame) < 2:
        return None
    prices = price_frame[usable].dropna()
    prices = prices.replace([float("inf"), float("-inf")], float("nan")).dropna()
    prices = prices[(prices > 0).all(axis=1)]
    if len(prices) < 2:
        return None
    normalised = prices / prices.iloc[0]
    invested = sum(weights[t] for t in usable)
    cash_weight = max(0.0, 1.0 - invested)
    weighted = sum(normalised[t] * weights[t] for t in usable) + cash_weight
    return weighted * virtual_capital
