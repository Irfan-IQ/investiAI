"""Forecast integrity: no look-ahead leakage, honest unavailability, labelled scenarios."""

from __future__ import annotations

import numpy as np
import pytest
import pandas as pd

from app.config import Settings
from app.schemas.common import CalibrationStatus, SourceType, VerificationStatus, content_hash
from app.schemas.evidence import Evidence, Provenance
from app.services.forecasting.engine import MIN_LABELLED_ROWS, ForecastService
from app.services.forecasting.features import align, build_dataset, brier_score
from app.services.forecasting.scenario import build_scenario
from tests.conftest import make_price_history


def verified_evidence(passage: str, evidence_id: str = "ev_x") -> Evidence:
    return Evidence(
        id=evidence_id,
        ticker="TCS.NS",
        source_type=SourceType.FEED_ITEM,
        document_title=passage[:60],
        passage=passage,
        content_hash=content_hash(passage),
        verification_status=VerificationStatus.VERIFIED,
        provenance=Provenance(provider="test"),
    )


class TestLabelConstruction:
    def test_labels_use_the_forward_window_and_drop_unknowable_rows(self) -> None:
        stock = make_price_history("A", rows=400, seed=1)
        benchmark = make_price_history("B", rows=400, seed=2)
        frame = align(stock, benchmark)
        dataset = build_dataset(frame, horizon=20)
        # The final 20 sessions have no outcome yet, and 60d features need warm-up.
        assert dataset.size <= len(frame) - 20
        assert dataset.labels.isin([0, 1]).all()

    def test_label_matches_a_hand_computed_outcome(self) -> None:
        index = pd.bdate_range(end=pd.Timestamp("2026-12-09"), periods=200, tz="UTC")
        stock = pd.Series(np.linspace(100, 200, 200), index=index)
        benchmark = pd.Series(np.full(200, 100.0), index=index)
        frame = pd.DataFrame({"stock": stock, "benchmark": benchmark})
        frame.index = pd.to_datetime(frame.index).tz_localize(None).normalize()
        dataset = build_dataset(frame, horizon=20)
        # A monotonically rising stock against a flat benchmark always outperforms.
        assert dataset.base_rate == 1.0

    def test_no_future_row_leaks_into_the_feature_matrix(self) -> None:
        stock = make_price_history("A", rows=500, seed=4)
        benchmark = make_price_history("B", rows=500, seed=5)
        frame = align(stock, benchmark)
        dataset = build_dataset(frame, horizon=20)
        # Every feature is a backward-looking pct_change, so the last labelled row must
        # sit at least `horizon` sessions before the final price date.
        last_labelled = dataset.features.index[-1]
        assert last_labelled <= frame.index[-21]


class TestBrierScore:
    def test_invalid_probabilities_are_rejected(self) -> None:
        with pytest.raises(ValueError):
            brier_score(np.array([float("nan")]), np.array([1]))
        with pytest.raises(ValueError):
            brier_score(np.array([1.2]), np.array([1]))

    def test_perfect_prediction_scores_zero(self) -> None:
        assert brier_score(np.array([1.0, 0.0]), np.array([1, 0])) == 0.0

    def test_coin_flip_scores_quarter(self) -> None:
        assert brier_score(np.array([0.5, 0.5]), np.array([1, 0])) == 0.25


class TestForecastService:
    def test_insufficient_history_returns_unavailable_not_a_guess(
        self, settings: Settings
    ) -> None:
        service = ForecastService(settings)
        forecast = service.forecast(
            stock=make_price_history("A", rows=120, seed=1),
            benchmark=make_price_history("B", rows=120, seed=2),
            evidence_ids=["ev_x"],
        )
        assert forecast.available is False
        assert forecast.probability is None
        assert forecast.calibration_status == CalibrationStatus.UNAVAILABLE
        assert str(MIN_LABELLED_ROWS) in forecast.unavailable_reason

    def test_sufficient_history_produces_a_bounded_probability_with_diagnostics(
        self, settings: Settings
    ) -> None:
        service = ForecastService(settings)
        forecast = service.forecast(
            stock=make_price_history("A", rows=900, drift=0.0006, seed=11),
            benchmark=make_price_history("B", rows=900, drift=0.0004, seed=3),
            evidence_ids=["ev_x"],
        )
        assert forecast.available is True
        assert 0.0 <= forecast.probability <= 1.0
        assert forecast.diagnostics.sample_size >= MIN_LABELLED_ROWS
        assert forecast.diagnostics.base_rate is not None
        assert forecast.horizon_trading_days == 20
        assert forecast.limitations

    def test_an_unvalidated_probability_is_never_called_calibrated(
        self, settings: Settings
    ) -> None:
        service = ForecastService(settings)
        forecast = service.forecast(
            stock=make_price_history("A", rows=900, seed=11),
            benchmark=make_price_history("B", rows=900, seed=3),
            evidence_ids=["ev_x"],
        )
        if forecast.calibration_status == CalibrationStatus.BACKTESTED:
            # Only claimed when a held-out Brier score was actually measured.
            assert forecast.diagnostics.brier_score is not None
            assert forecast.diagnostics.purge_trading_days == 20
        else:
            assert forecast.calibration_status == CalibrationStatus.UNVALIDATED

    def test_base_rate_matches_the_labelled_sample(self, settings: Settings) -> None:
        service = ForecastService(settings)
        stock = make_price_history("A", rows=900, drift=0.0006, seed=11)
        benchmark = make_price_history("B", rows=900, drift=0.0004, seed=3)
        forecast = service.forecast(stock=stock, benchmark=benchmark, evidence_ids=[])
        dataset = build_dataset(align(stock, benchmark), horizon=20)
        assert forecast.diagnostics.sample_size == dataset.size
        assert forecast.diagnostics.positive_cases == dataset.positives


class TestScenarioOverlay:
    def _baseline(self, settings: Settings):
        return ForecastService(settings).forecast(
            stock=make_price_history("A", rows=900, drift=0.0006, seed=11),
            benchmark=make_price_history("B", rows=900, drift=0.0004, seed=3),
            evidence_ids=[],
        )

    def test_rate_decision_does_not_move_a_relative_probability(
        self, settings: Settings
    ) -> None:
        forecast = self._baseline(settings)
        scenario = build_scenario(
            forecast=forecast,
            new_evidence=[
                verified_evidence(
                    "The RBI raised the repo rate by 50 basis points at today's MPC meeting."
                )
            ],
        )
        assert scenario is not None
        assert scenario.scenario_probability == forecast.probability
        assert scenario.is_hypothetical
        assert "relative" in scenario.rationale
        # With no magnitude, the directional word-count reading is irrelevant noise.
        assert "markers" not in scenario.rationale

    def test_company_specific_bad_news_shifts_the_scenario_only(
        self, settings: Settings
    ) -> None:
        forecast = self._baseline(settings)
        scenario = build_scenario(
            forecast=forecast,
            new_evidence=[
                verified_evidence(
                    "Quarterly results missed estimates as revenue fell and margins "
                    "declined sharply."
                )
            ],
        )
        assert scenario is not None
        assert scenario.scenario_probability < forecast.probability
        assert scenario.baseline_probability == forecast.probability
        assert "assumption" in scenario.rule_applied
        # The statistical forecast object itself is untouched.
        assert forecast.probability == self._baseline(settings).probability

    def test_contract_win_shifts_the_scenario_upwards(self, settings: Settings) -> None:
        forecast = self._baseline(settings)
        scenario = build_scenario(
            forecast=forecast,
            new_evidence=[
                verified_evidence(
                    "The company won a large multi-year order from a European client."
                )
            ],
        )
        assert scenario is not None
        assert scenario.scenario_probability > forecast.probability

    def test_unmatched_event_produces_no_scenario_at_all(
        self, settings: Settings
    ) -> None:
        forecast = self._baseline(settings)
        scenario = build_scenario(
            forecast=forecast,
            new_evidence=[verified_evidence("The company opened a new office in Pune.")],
        )
        assert scenario is None

    def test_no_scenario_without_new_evidence(self, settings: Settings) -> None:
        assert build_scenario(forecast=self._baseline(settings), new_evidence=[]) is None
