"""Forecast engine: probability that a stock outperforms the benchmark over N sessions.

Two methods, both transparent:
  * empirical_base_rate - the historical frequency of outperformance. Always computable
    from enough history, and reported as unvalidated because a constant prediction has
    no discriminating power to validate.
  * logistic_regression - lagged relative-return and volatility features, trained on a
    chronological split with a horizon-sized purge, and used only when it beats the
    base rate on the held-out tail by Brier score.

If history is too short we return an explicit unavailable forecast. We never invent a
probability, and we never call an unvalidated number calibrated.
"""

from __future__ import annotations

import numpy as np

from app.config import Settings
from app.schemas.common import CalibrationStatus
from app.schemas.forecast import Forecast, ForecastDiagnostics
from app.services.forecasting.features import (
    FEATURE_COLUMNS,
    align,
    brier_score,
    build_dataset,
    latest_feature_row,
)
from app.services.ingestion.market_data import PriceHistory

MIN_LABELLED_ROWS = 250
MIN_VALIDATION_ROWS = 60
VALIDATION_FRACTION = 0.25


class ForecastService:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def forecast(
        self,
        *,
        stock: PriceHistory,
        benchmark: PriceHistory,
        evidence_ids: list[str],
    ) -> Forecast:
        horizon = self._settings.forecast_horizon_trading_days
        event = (
            f"{stock.ticker} total return exceeds {self._settings.benchmark_name} "
            f"over the next {horizon} trading sessions"
        )
        frame = align(stock, benchmark)
        dataset = build_dataset(frame, horizon)
        returns = {}
        if len(frame) >= 2:
            stock_return = float(frame["stock"].iloc[-1] / frame["stock"].iloc[0] - 1)
            benchmark_return = float(frame["benchmark"].iloc[-1] / frame["benchmark"].iloc[0] - 1)
            returns = {
                "stock_lookback_return": round(stock_return, 4),
                "benchmark_lookback_return": round(benchmark_return, 4),
                "relative_lookback_return": round(stock_return - benchmark_return, 4),
            }

        if dataset.size < MIN_LABELLED_ROWS:
            return Forecast(
                event=event,
                benchmark=self._settings.benchmark_name,
                horizon_trading_days=horizon,
                probability=None,
                direction="unavailable",
                method="unavailable",
                calibration_status=CalibrationStatus.UNAVAILABLE,
                evidence_ids=evidence_ids,
                available=False,
                unavailable_reason=(
                    f"Only {dataset.size} labelled {horizon}-session windows are available; "
                    f"at least {MIN_LABELLED_ROWS} are required. No probability is reported."
                ),
                limitations=["Insufficient aligned price history for this ticker."],
                diagnostics=ForecastDiagnostics(
                    sample_size=dataset.size,
                    positive_cases=dataset.positives,
                    lookback_trading_days=len(frame),
                    uncertainty_note="Insufficient history; no probability or calibration assessment is available.",
                    **returns,
                ),
            )

        base_rate = dataset.base_rate
        assert base_rate is not None

        split = max(
            MIN_VALIDATION_ROWS, int(dataset.size * VALIDATION_FRACTION)
        )
        train_end = dataset.size - split - horizon  # purge the horizon between the sets
        validation = None
        if train_end > MIN_VALIDATION_ROWS:
            validation = self._validate(
                dataset, train_end, horizon, latest_feature_row(frame, horizon)
            )

        limitations = [
            "Single-ticker historical frequency; it assumes the past window is "
            "representative of the next one.",
            f"Overlapping {horizon}-session windows make effective sample size smaller "
            "than the row count suggests.",
            "End-of-day adjusted closes only. Corporate actions are handled by the data "
            "provider and not independently audited.",
            "News and filings do not enter this probability. Verified events are reported "
            "separately as a labelled scenario.",
            "The model is selected on one chronological holdout; its reported score is not "
            "an independent post-selection calibration test.",
        ]

        if validation and validation["use_model"]:
            probability = validation["live_probability"]
            method = (
                "logistic_regression on lagged relative returns and volatility "
                "(chronological split, horizon-purged)"
            )
            calibration = CalibrationStatus.BACKTESTED
            diagnostics = ForecastDiagnostics(
                sample_size=dataset.size,
                positive_cases=dataset.positives,
                lookback_trading_days=len(frame),
                base_rate=round(base_rate, 4),
                brier_score=round(validation["model_brier"], 4),
                baseline_brier_score=round(validation["baseline_brier"], 4),
                model_brier_score=round(validation["model_brier"], 4),
                training_rows=train_end,
                validation_rows=validation["validation_rows"],
                training_positive_rate=round(validation["training_rate"], 4),
                validation_positive_rate=round(validation["validation_rate"], 4),
                validation_mean_probability=round(validation["model_prediction_mean"], 4),
                validation_calibration_gap=round(abs(
                    validation["model_prediction_mean"] - validation["validation_rate"]
                ), 4),
                uncertainty_note="Overlapping outcomes and one holdout limit calibration evidence; backtested does not mean calibrated.",
                **returns,
                validation_scheme=(
                    f"chronological holdout: {train_end} train rows, "
                    f"{validation['validation_rows']} validation rows"
                ),
                purge_trading_days=horizon,
            )
        else:
            probability = base_rate
            method = f"empirical_base_rate over {dataset.size} historical {horizon}-session windows"
            calibration = CalibrationStatus.UNVALIDATED
            diagnostics = ForecastDiagnostics(
                sample_size=dataset.size,
                positive_cases=dataset.positives,
                lookback_trading_days=len(frame),
                base_rate=round(base_rate, 4),
                brier_score=(
                    round(validation["baseline_brier"], 4) if validation else None
                ),
                baseline_brier_score=(
                    round(validation["baseline_brier"], 4) if validation else None
                ),
                model_brier_score=(
                    round(validation["model_brier"], 4)
                    if validation and validation["model_brier"] is not None else None
                ),
                training_rows=train_end if validation else None,
                validation_rows=validation["validation_rows"] if validation else None,
                training_positive_rate=round(validation["training_rate"], 4) if validation else None,
                validation_positive_rate=round(validation["validation_rate"], 4) if validation else None,
                validation_mean_probability=round(validation["training_rate"], 4) if validation else None,
                validation_calibration_gap=round(abs(
                    validation["training_rate"] - validation["validation_rate"]
                ), 4) if validation else None,
                uncertainty_note="Historical base rate is a constant estimate, not a calibrated conditional prediction; overlapping windows reduce effective sample size.",
                **returns,
                validation_scheme=(
                    "chronological holdout with horizon purge; model unavailable or did "
                    "not beat the training-only base rate, so the full-sample base rate "
                    "is reported"
                    if validation
                    else "no holdout evaluated: history too short to split safely"
                ),
                purge_trading_days=horizon if validation else None,
            )
            limitations.append(
                "This is a constant base rate, not a conditional forecast: it does not "
                "discriminate between market states, so it is reported as unvalidated."
            )

        reported_probability = round(float(probability), 4)
        return Forecast(
            event=event,
            benchmark=self._settings.benchmark_name,
            horizon_trading_days=horizon,
            probability=reported_probability,
            direction=("outperform" if reported_probability > 0.5 else "underperform" if reported_probability < 0.5 else "undetermined"),
            method=method,
            calibration_status=calibration,
            evidence_ids=evidence_ids,
            limitations=limitations,
            diagnostics=diagnostics,
            available=True,
        )

    def _validate(
        self, dataset, train_end: int, horizon: int, latest_row
    ) -> dict | None:
        """Chronological holdout with a horizon-sized purge. Returns metrics or None."""
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        x_train = dataset.features.iloc[:train_end]
        y_train = dataset.labels.iloc[:train_end]
        x_validation = dataset.features.iloc[train_end + horizon :]
        y_validation = dataset.labels.iloc[train_end + horizon :]

        if len(y_validation) < MIN_VALIDATION_ROWS:
            return None

        train_base_rate = float(y_train.mean())
        baseline_brier = brier_score(
            np.full(len(y_validation), train_base_rate), y_validation.to_numpy()
        )

        result = {
            "use_model": False,
            "live_probability": None,
            "model_brier": None,
            "baseline_brier": baseline_brier,
            "validation_rows": int(len(y_validation)),
            "training_rate": train_base_rate,
            "validation_rate": float(y_validation.mean()),
            "model_prediction_mean": None,
        }
        if y_train.nunique() < 2:
            return result

        model = make_pipeline(
            StandardScaler(),
            LogisticRegression(max_iter=1000, C=0.5),
        )
        try:
            model.fit(x_train, y_train)
            predicted = model.predict_proba(x_validation)[:, 1]
        except Exception:
            return result
        model_brier = brier_score(predicted, y_validation.to_numpy())
        result["model_prediction_mean"] = float(np.mean(predicted))

        live_probability: float | None = None
        use_model = model_brier < baseline_brier and latest_row is not None
        if use_model:
            # Refit on everything labelled, then score today's feature row, whose
            # outcome is not yet knowable.
            try:
                model.fit(dataset.features, dataset.labels)
                live_probability = float(
                    model.predict_proba(latest_row[list(FEATURE_COLUMNS)])[0, 1]
                )
            except Exception:
                use_model = False

        return {
            **result,
            "use_model": use_model and live_probability is not None,
            "live_probability": live_probability,
            "model_brier": model_brier,
        }
