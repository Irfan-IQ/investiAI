"""Feature and label construction for 20-session benchmark outperformance.

The label for day t uses prices at t+horizon, so every split downstream must purge
`horizon` rows between train and validation or the model sees its own answer.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.services.ingestion.market_data import PriceHistory

FEATURE_COLUMNS: tuple[str, ...] = (
    "rel_return_5d",
    "rel_return_20d",
    "rel_return_60d",
    "volatility_20d",
    "momentum_gap",
)


@dataclass(frozen=True)
class LabelledDataset:
    features: pd.DataFrame
    labels: pd.Series
    horizon: int

    @property
    def size(self) -> int:
        return int(len(self.labels))

    @property
    def positives(self) -> int:
        return int(self.labels.sum())

    @property
    def base_rate(self) -> float | None:
        return float(self.labels.mean()) if self.size else None


def align(stock: PriceHistory, benchmark: PriceHistory) -> pd.DataFrame:
    """Inner-join the two close series on trading dates, normalised to dates."""
    stock_close = stock.close.copy()
    bench_close = benchmark.close.copy()
    stock_close.index = pd.to_datetime(stock_close.index).tz_localize(None).normalize()
    bench_close.index = pd.to_datetime(bench_close.index).tz_localize(None).normalize()
    frame = pd.DataFrame({"stock": stock_close, "benchmark": bench_close}).dropna()
    frame = frame.replace([np.inf, -np.inf], np.nan).dropna()
    frame = frame[(frame["stock"] > 0) & (frame["benchmark"] > 0)]
    return frame[~frame.index.duplicated(keep="last")].sort_index()


def build_dataset(frame: pd.DataFrame, horizon: int) -> LabelledDataset:
    """Build lagged features and the forward outperformance label."""
    if horizon <= 0:
        raise ValueError("forecast horizon must be positive")
    data = frame.copy()
    for window in (5, 20, 60):
        data[f"rel_return_{window}d"] = (
            data["stock"].pct_change(window) - data["benchmark"].pct_change(window)
        )
    data["volatility_20d"] = data["stock"].pct_change().rolling(20).std(ddof=1) * math.sqrt(252)
    data["momentum_gap"] = data["rel_return_5d"] - data["rel_return_20d"]

    forward_stock = data["stock"].shift(-horizon) / data["stock"] - 1.0
    forward_benchmark = data["benchmark"].shift(-horizon) / data["benchmark"] - 1.0
    data["label"] = (forward_stock > forward_benchmark).astype("float")
    # Rows whose outcome has not happened yet carry no label.
    data.loc[forward_stock.isna() | forward_benchmark.isna(), "label"] = np.nan

    usable = data.replace([np.inf, -np.inf], np.nan).dropna(subset=[*FEATURE_COLUMNS, "label"])
    return LabelledDataset(
        features=usable[list(FEATURE_COLUMNS)],
        labels=usable["label"].astype(int),
        horizon=horizon,
    )


def latest_feature_row(frame: pd.DataFrame, horizon: int) -> pd.DataFrame | None:
    """Features for the most recent trading day, whose label is not yet knowable."""
    data = frame.copy()
    for window in (5, 20, 60):
        data[f"rel_return_{window}d"] = (
            data["stock"].pct_change(window) - data["benchmark"].pct_change(window)
        )
    data["volatility_20d"] = data["stock"].pct_change().rolling(20).std(ddof=1) * math.sqrt(252)
    data["momentum_gap"] = data["rel_return_5d"] - data["rel_return_20d"]
    row = data[list(FEATURE_COLUMNS)].replace([np.inf, -np.inf], np.nan).dropna()
    return row.iloc[[-1]] if len(row) else None


def brier_score(probabilities: np.ndarray, outcomes: np.ndarray) -> float:
    if len(probabilities) == 0 or len(probabilities) != len(outcomes):
        raise ValueError("Brier score requires equally sized nonempty arrays")
    if not np.isfinite(probabilities).all() or not np.isfinite(outcomes).all():
        raise ValueError("Brier score requires finite values")
    if ((probabilities < 0) | (probabilities > 1)).any():
        raise ValueError("probabilities must lie between zero and one")
    return float(np.mean((probabilities - outcomes) ** 2))
