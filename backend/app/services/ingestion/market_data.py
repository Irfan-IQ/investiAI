"""yfinance market data adapter.

Returns end-of-day adjusted history. We never describe this as a real-time quote.
Provider failures surface as ProviderError, never as silent fixtures.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import timezone

import httpx
import numpy as np
import pandas as pd

from app.config import Settings
from app.schemas.common import Mode, utc_now
from app.schemas.research import CompanyInfo, MarketObservation

TRADING_DAYS_PER_YEAR = 252
_INDIAN_TICKER_RE = re.compile(r"^[A-Z0-9&._-]{1,24}\.(NS|BO)$")
_DYNAMIC_COMPANY_CACHE: dict[str, CompanyInfo] = {}


def search_indian_companies(query: str, limit: int = 20) -> list[CompanyInfo]:
    """Search Yahoo Finance for Indian equities (.NS / .BO) matching query."""
    cleaned = query.strip()
    if len(cleaned) < 2:
        return []
    try:
        response = httpx.get(
            "https://query1.finance.yahoo.com/v1/finance/search",
            params={"q": cleaned, "quotesCount": 25, "newsCount": 0, "enableFuzzyQuery": "true"},
            headers={"User-Agent": "Mozilla/5.0"},
            timeout=4.0,
        )
        response.raise_for_status()
        quotes = response.json().get("quotes") or []
    except Exception:
        return []

    results: list[CompanyInfo] = []
    seen: set[str] = set()
    for quote in quotes:
        symbol = str(quote.get("symbol") or "").upper()
        if not _INDIAN_TICKER_RE.match(symbol):
            continue
        if quote.get("quoteType") not in {None, "EQUITY"}:
            continue
        if symbol in seen:
            continue
        seen.add(symbol)
        name = str(quote.get("shortname") or quote.get("longname") or symbol).strip()
        sector = str(quote.get("sectorDisp") or quote.get("sector") or "Indian Equities").strip()
        info = CompanyInfo(
            ticker=symbol,
            name=name,
            sector=sector,
            news_query=f'"{name}" stock NSE',
            official_domain=None,
        )
        _DYNAMIC_COMPANY_CACHE[symbol] = info
        results.append(info)
        if len(results) >= limit:
            break
    return results


def resolve_indian_company(ticker: str) -> CompanyInfo | None:
    """Resolve any valid .NS/.BO ticker dynamically via cache or yfinance."""
    upper = ticker.strip().upper()
    if not _INDIAN_TICKER_RE.match(upper):
        return None
    if upper in _DYNAMIC_COMPANY_CACHE:
        return _DYNAMIC_COMPANY_CACHE[upper]
    matches = search_indian_companies(upper, limit=10)
    for item in matches:
        if item.ticker.upper() == upper:
            return item
    try:
        import yfinance as yf

        raw_info = yf.Ticker(upper).info or {}
        name = raw_info.get("shortName") or raw_info.get("longName")
        if not name:
            return None
        sector = raw_info.get("sector") or "Indian Equities"
        info = CompanyInfo(
            ticker=upper,
            name=str(name).strip(),
            sector=str(sector).strip(),
            news_query=f'"{name}" stock NSE',
            official_domain=None,
        )
        _DYNAMIC_COMPANY_CACHE[upper] = info
        return info
    except Exception:
        return None


class ProviderError(RuntimeError):
    """A market data provider failed or returned nothing usable."""


@dataclass(frozen=True)
class PriceHistory:
    """Adjusted close series for one instrument, tz-aware and ascending."""

    ticker: str
    close: pd.Series
    volume: pd.Series

    @property
    def rows(self) -> int:
        return int(len(self.close))


def _fetch_history(ticker: str, lookback_trading_days: int) -> PriceHistory:
    import yfinance as yf

    # Calendar days needed to cover the requested trading days, with slack.
    calendar_days = int(lookback_trading_days * 1.6) + 40
    try:
        frame = yf.Ticker(ticker).history(
            period=f"{calendar_days}d", auto_adjust=True, raise_errors=True
        )
    except Exception as exc:  # provider/network failure
        raise ProviderError(f"yfinance history failed for {ticker}: {exc}") from exc

    if frame is None or frame.empty or "Close" not in frame:
        raise ProviderError(f"yfinance returned no rows for {ticker}")

    close = frame["Close"].dropna().astype(float).sort_index()
    close = close.loc[np.isfinite(close) & (close > 0)]
    close = close[~close.index.duplicated(keep="last")]
    volume = (
        frame["Volume"].reindex(close.index).fillna(0.0).astype(float)
        if "Volume" in frame
        else pd.Series(0.0, index=close.index)
    )
    if close.empty:
        raise ProviderError(f"yfinance returned no valid positive closing prices for {ticker}")
    return PriceHistory(ticker=ticker, close=close, volume=volume)


def _pct_return(series: pd.Series, periods: int) -> float | None:
    if len(series) <= periods:
        return None
    start = float(series.iloc[-1 - periods])
    end = float(series.iloc[-1])
    if start <= 0:
        return None
    return (end / start) - 1.0


def _annualised_volatility(series: pd.Series, window: int = 20) -> float | None:
    if len(series) < window + 1:
        return None
    daily = series.pct_change().dropna().iloc[-window:]
    if daily.empty:
        return None
    value = float(daily.std(ddof=1) * math.sqrt(TRADING_DAYS_PER_YEAR))
    return None if not np.isfinite(value) else value


class MarketDataService:
    """Fetches company and benchmark history and derives deterministic features."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def fetch_history(self, ticker: str) -> PriceHistory:
        return _fetch_history(ticker, self._settings.forecast_lookback_trading_days)

    def fetch_benchmark_history(self) -> PriceHistory:
        return _fetch_history(
            self._settings.benchmark_ticker, self._settings.forecast_lookback_trading_days
        )

    def build_observation(
        self, history: PriceHistory, benchmark: PriceHistory
    ) -> MarketObservation:
        close = history.close
        horizon = self._settings.forecast_horizon_trading_days
        stock_20d = _pct_return(close, horizon)
        bench_20d = _pct_return(benchmark.close, horizon)
        relative = (
            stock_20d - bench_20d
            if stock_20d is not None and bench_20d is not None
            else None
        )
        as_of = close.index[-1]
        as_of_utc = (
            as_of.tz_convert(timezone.utc)
            if getattr(as_of, "tzinfo", None)
            else as_of.tz_localize(timezone.utc)
        )
        return MarketObservation(
            ticker=history.ticker,
            as_of=as_of_utc.to_pydatetime(),
            # The trading session is an exchange calendar date, not a UTC instant:
            # an IST midnight timestamp converts back to the previous UTC day.
            session_date=as_of.date().isoformat(),
            last_close=round(float(close.iloc[-1]), 4),
            previous_close=(
                round(float(close.iloc[-2]), 4) if len(close) > 1 else None
            ),
            return_1d=_pct_return(close, 1),
            return_5d=_pct_return(close, 5),
            return_20d=stock_20d,
            return_60d=_pct_return(close, 60),
            volatility_20d_annualised=_annualised_volatility(close),
            relative_return_20d=relative,
            benchmark=self._settings.benchmark_name,
            benchmark_return_20d=bench_20d,
            volume=float(history.volume.iloc[-1]) if history.rows else None,
            sample_rows=history.rows,
            provider="yfinance",
            mode=Mode.LIVE,
            is_delayed=True,
            data_note=(
                "End-of-day adjusted close history from yfinance, retrieved "
                f"{utc_now().isoformat()}. Not a real-time quote."
            ),
        )
