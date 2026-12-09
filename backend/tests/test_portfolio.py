"""Risk management: constraints hold, infeasible cases degrade to cash, stress is honest."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from app.config import Settings
from app.schemas.portfolio import Holding, PortfolioConstraints, StressShock
from app.services.portfolio.allocation import Candidate, allocate
from app.services.portfolio.engine import PortfolioService
from app.services.portfolio.stress import apply_stress, max_drawdown, simulate_nav

CONSTRAINTS = PortfolioConstraints()


def candidate(ticker: str, sector: str, probability: float | None, price: float = 100.0) -> Candidate:
    return Candidate(
        ticker=ticker, sector=sector, probability=probability, reference_price=price
    )


@pytest.fixture
def service(settings: Settings) -> PortfolioService:
    return PortfolioService(settings)


class TestAllocation:
    def test_invalid_numeric_candidates_and_duplicates_are_excluded(self) -> None:
        weights, notes = allocate(
            [candidate("A.NS", "IT", float("nan")),
             candidate("B.NS", "IT", 0.8, float("inf")),
             candidate("C.NS", "Energy", 0.8),
             candidate("C.NS", "Energy", 0.9)],
            max_position=0.2, max_sector=0.35, min_cash=0.1,
        )
        assert set(weights) == {"C.NS"}
        assert any("duplicate" in note for note in notes)

    def test_position_cap_is_never_exceeded(self) -> None:
        weights, _ = allocate(
            [candidate("A.NS", "IT", 0.90), candidate("B.NS", "Energy", 0.55)],
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
        )
        assert all(w <= 0.20 + 1e-9 for w in weights.values())

    def test_sector_cap_is_never_exceeded(self) -> None:
        weights, notes = allocate(
            [
                candidate("A.NS", "IT", 0.80),
                candidate("B.NS", "IT", 0.78),
                candidate("C.NS", "IT", 0.76),
            ],
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
        )
        assert sum(weights.values()) <= 0.35 + 1e-9
        assert any("sector cap" in n for n in notes)

    def test_minimum_cash_is_preserved(self) -> None:
        weights, _ = allocate(
            [candidate(f"{i}.NS", f"S{i}", 0.95) for i in range(10)],
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
        )
        assert sum(weights.values()) <= 0.90 + 1e-9

    def test_long_only_weights_are_never_negative(self) -> None:
        weights, _ = allocate(
            [candidate("A.NS", "IT", 0.51), candidate("B.NS", "Energy", 0.99)],
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
        )
        assert all(w >= 0 for w in weights.values())

    def test_coin_flip_or_worse_probability_is_excluded_with_a_reason(self) -> None:
        weights, notes = allocate(
            [candidate("A.NS", "IT", 0.50), candidate("B.NS", "Energy", 0.30)],
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
        )
        assert weights == {}
        assert any("inclusion threshold" in n for n in notes)
        assert any("fully in cash" in n for n in notes)

    def test_inclusion_threshold_is_configurable(self) -> None:
        below_coin_flip = [candidate("A.NS", "IT", 0.46)]
        default_weights, _ = allocate(
            below_coin_flip, max_position=0.20, max_sector=0.35, min_cash=0.10
        )
        assert default_weights == {}

        lowered_weights, _ = allocate(
            below_coin_flip,
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
            min_probability=0.40,
        )
        assert lowered_weights["A.NS"] > 0

    def test_lowering_the_threshold_below_a_coin_flip_is_disclosed(
        self, service: PortfolioService
    ) -> None:
        portfolio = service.build(
            [candidate("A.NS", "IT", 0.46, 100.0)],
            constraints=PortfolioConstraints(min_probability=0.40),
        )
        assert portfolio.holdings
        assert any("no modelled edge" in note for note in portfolio.notes)

    def test_missing_probability_is_excluded_not_guessed(self) -> None:
        weights, notes = allocate(
            [candidate("A.NS", "IT", None)],
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
        )
        assert weights == {}
        assert any("no probability was available" in n for n in notes)

    def test_infeasible_allocation_keeps_residual_cash(self) -> None:
        """One eligible name cannot absorb 90% of capital under a 20% position cap."""
        weights, notes = allocate(
            [candidate("A.NS", "IT", 0.70)],
            max_position=0.20,
            max_sector=0.35,
            min_cash=0.10,
        )
        assert weights["A.NS"] <= 0.20 + 1e-9
        assert any("residual cash" in n for n in notes)


class TestPortfolioConstruction:
    def test_nonpositive_capital_is_rejected(self, service: PortfolioService) -> None:
        with pytest.raises(ValueError):
            service.build([candidate("A.NS", "IT", 0.8)], virtual_capital=0)

    def test_observed_drawdown_blocks_new_allocation(self, service: PortfolioService) -> None:
        portfolio = service.build(
            [candidate("A.NS", "IT", 0.8)],
            observed_nav=pd.Series([100_000.0, 120_000.0, 90_000.0]),
        )
        assert portfolio.holdings == []
        assert portfolio.cash == portfolio.virtual_capital
        assert portfolio.risk_metrics.observed_drawdown == pytest.approx(-0.25)
        assert portfolio.risk_metrics.drawdown_breached

    def test_built_portfolio_reports_no_violations(self, service: PortfolioService) -> None:
        portfolio = service.build(
            [
                candidate("A.NS", "IT", 0.70, 250.0),
                candidate("B.NS", "Energy", 0.65, 1400.0),
                candidate("C.NS", "Financials", 0.60, 900.0),
            ],
            virtual_capital=100_000.0,
        )
        assert portfolio.violations == []
        assert portfolio.risk_metrics.largest_position_weight <= CONSTRAINTS.max_position_weight + 1e-9
        assert portfolio.risk_metrics.largest_sector_weight <= CONSTRAINTS.max_sector_weight + 1e-9
        assert portfolio.risk_metrics.cash_weight >= CONSTRAINTS.min_cash_weight - 1e-9

    def test_weights_values_and_shares_are_internally_consistent(
        self, service: PortfolioService
    ) -> None:
        portfolio = service.build(
            [candidate("A.NS", "IT", 0.70, 250.0)], virtual_capital=100_000.0
        )
        holding = portfolio.holdings[0]
        assert holding.value == pytest.approx(100_000.0 * holding.weight, rel=1e-6)
        assert holding.shares == pytest.approx(holding.value / 250.0, rel=1e-4)
        assert portfolio.cash + sum(h.value for h in portfolio.holdings) == pytest.approx(
            100_000.0, rel=1e-6
        )

    def test_cash_and_holdings_never_exceed_capital(self, service: PortfolioService) -> None:
        portfolio = service.build(
            [candidate(f"T{i}.NS", f"S{i}", 0.99, 100.0) for i in range(8)],
            virtual_capital=50_000.0,
        )
        assert portfolio.risk_metrics.gross_exposure <= 1.0 + 1e-9
        assert portfolio.cash >= 0.0

    def test_empty_candidate_set_yields_an_all_cash_portfolio(
        self, service: PortfolioService
    ) -> None:
        portfolio = service.build([], virtual_capital=100_000.0)
        assert portfolio.holdings == []
        assert portfolio.cash == 100_000.0
        assert portfolio.risk_metrics.cash_weight == 1.0

    def test_every_portfolio_carries_a_paper_trading_disclosure(
        self, service: PortfolioService
    ) -> None:
        portfolio = service.build([candidate("A.NS", "IT", 0.70)])
        assert any("Paper portfolio for education only" in n for n in portfolio.notes)

    def test_custom_constraints_are_honoured(self, service: PortfolioService) -> None:
        tight = PortfolioConstraints(
            max_position_weight=0.05, max_sector_weight=0.10, min_cash_weight=0.50
        )
        portfolio = service.build(
            [candidate(f"T{i}.NS", f"S{i}", 0.80, 100.0) for i in range(6)],
            constraints=tight,
        )
        assert portfolio.violations == []
        assert portfolio.risk_metrics.largest_position_weight <= 0.05 + 1e-9
        assert portfolio.risk_metrics.cash_weight >= 0.50 - 1e-9


class TestStressAndDrawdown:
    def test_stress_rejects_loss_exceeding_asset_value(self) -> None:
        with pytest.raises(ValueError):
            apply_stress([], StressShock(label="invalid", market_shock=-1.1), virtual_capital=100)

    def test_stress_loss_is_the_weighted_asset_shock(self) -> None:
        holdings = [
            Holding(
                ticker="A.NS",
                sector="IT",
                weight=0.20,
                value=20_000.0,
                shares=80.0,
                reference_price=250.0,
            ),
            Holding(
                ticker="B.NS",
                sector="Energy",
                weight=0.10,
                value=10_000.0,
                shares=7.0,
                reference_price=1400.0,
            ),
        ]
        result = apply_stress(
            holdings,
            StressShock(label="down 10%", market_shock=-0.10),
            virtual_capital=100_000.0,
        )
        # Cash is untouched: only the invested 30,000 is shocked.
        assert result.hypothetical_loss_value == pytest.approx(-3_000.0)
        assert result.hypothetical_loss_pct == pytest.approx(-0.03)
        assert result.per_holding["A.NS"] == pytest.approx(-2_000.0)

    def test_per_ticker_shock_overrides_the_market_shock(self) -> None:
        holdings = [
            Holding(
                ticker="A.NS",
                sector="IT",
                weight=0.20,
                value=20_000.0,
                shares=80.0,
                reference_price=250.0,
            )
        ]
        result = apply_stress(
            holdings,
            StressShock(
                label="idiosyncratic", market_shock=-0.10, ticker_shocks={"A.NS": -0.50}
            ),
            virtual_capital=100_000.0,
        )
        assert result.hypothetical_loss_value == pytest.approx(-10_000.0)

    def test_stress_result_is_labelled_hypothetical(self) -> None:
        result = apply_stress([], StressShock(label="x", market_shock=-0.1), virtual_capital=1.0)
        assert "Hypothetical" in result.note

    def test_max_drawdown_matches_a_hand_computed_path(self) -> None:
        nav = pd.Series([100.0, 120.0, 90.0, 110.0])
        # Peak 120 -> trough 90 is -25%.
        assert max_drawdown(nav) == pytest.approx(-0.25)

    def test_max_drawdown_of_a_rising_path_is_zero(self) -> None:
        assert max_drawdown(pd.Series([100.0, 110.0, 120.0])) == pytest.approx(0.0)

    def test_max_drawdown_needs_at_least_two_points(self) -> None:
        assert max_drawdown(pd.Series([100.0])) is None

    def test_observed_drawdown_stays_null_without_a_track_record(
        self, service: PortfolioService
    ) -> None:
        portfolio = service.build([candidate("A.NS", "IT", 0.70)])
        assert portfolio.risk_metrics.observed_drawdown is None

    def test_simulated_drawdown_is_reported_separately_and_labelled(
        self, service: PortfolioService
    ) -> None:
        index = pd.bdate_range(end=pd.Timestamp("2026-12-09"), periods=120)
        prices = pd.DataFrame(
            {"A.NS": np.concatenate([np.linspace(100, 160, 60), np.linspace(160, 80, 60)])},
            index=index,
        )
        portfolio = service.build(
            [candidate("A.NS", "IT", 0.70, 100.0)],
            virtual_capital=100_000.0,
            price_history=prices,
        )
        risk = portfolio.risk_metrics
        assert risk.simulated_drawdown is not None
        assert risk.simulated_drawdown < 0
        assert risk.observed_drawdown is None
        assert "not a live track record" in risk.simulated_drawdown_note

    def test_drawdown_breach_is_flagged_as_a_warning_violation(
        self, service: PortfolioService
    ) -> None:
        index = pd.bdate_range(end=pd.Timestamp("2026-12-09"), periods=120)
        prices = pd.DataFrame(
            {"A.NS": np.concatenate([np.linspace(100, 200, 60), np.linspace(200, 40, 60)])},
            index=index,
        )
        portfolio = service.build(
            [candidate("A.NS", "IT", 0.99, 100.0)],
            virtual_capital=100_000.0,
            price_history=prices,
        )
        assert portfolio.risk_metrics.drawdown_breached is True
        assert any(v.constraint == "drawdown_intervention" for v in portfolio.violations)
        assert any("intervention threshold" in n for n in portfolio.notes)

    def test_simulated_nav_respects_cash_weight(self) -> None:
        index = pd.bdate_range(end=pd.Timestamp("2026-12-09"), periods=10)
        prices = pd.DataFrame({"A.NS": np.linspace(100, 200, 10)}, index=index)
        nav = simulate_nav({"A.NS": 0.50}, prices, virtual_capital=100_000.0)
        # 50% invested doubling, 50% cash flat -> NAV 150,000.
        assert nav.iloc[-1] == pytest.approx(150_000.0)
