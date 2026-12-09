"""Live provider integration tests. Deselected by default.

Run with:  pytest -m live
These hit yfinance and Google News RSS over the network, so they can fail for reasons
unrelated to this code. They exist so "the live requirement works" is something we have
executed, not something we assert.
"""

from __future__ import annotations

import pytest

from app.config import Settings, get_settings
from app.services.forecasting.engine import ForecastService
from app.services.ingestion.market_data import MarketDataService, ProviderError
from app.services.ingestion.news import NewsService

pytestmark = pytest.mark.live


@pytest.fixture(scope="module")
def live_settings() -> Settings:
    return get_settings()


class TestLiveMarketData:
    def test_fetches_timestamped_nse_history(self, live_settings: Settings) -> None:
        service = MarketDataService(live_settings)
        history = service.fetch_history("TCS.NS")
        assert history.rows > 200
        assert history.close.index.tz is not None
        assert float(history.close.iloc[-1]) > 0

    def test_builds_an_observation_against_the_benchmark(
        self, live_settings: Settings
    ) -> None:
        service = MarketDataService(live_settings)
        observation = service.build_observation(
            service.fetch_history("TCS.NS"), service.fetch_benchmark_history()
        )
        assert observation.last_close > 0
        assert observation.benchmark == "NIFTY 50"
        assert observation.session_date
        assert observation.is_delayed is True
        assert "Not a real-time quote" in observation.data_note

    def test_an_invalid_ticker_raises_rather_than_returning_fake_prices(
        self, live_settings: Settings
    ) -> None:
        service = MarketDataService(live_settings)
        with pytest.raises(ProviderError):
            service.fetch_history("THIS.TICKER.DOES.NOT.EXIST.NS")


class TestLiveNews:
    def test_returns_attributed_timestamped_documents(self, live_settings: Settings) -> None:
        documents = NewsService(live_settings).fetch('"Tata Consultancy Services" stock NSE')
        assert documents
        assert all(d.title for d in documents)
        assert any(d.publisher for d in documents)
        assert any(d.published_at for d in documents)
        assert len(documents) <= live_settings.news_max_items


class TestLiveForecast:
    def test_produces_a_probability_with_diagnostics_from_real_history(
        self, live_settings: Settings
    ) -> None:
        market = MarketDataService(live_settings)
        forecast = ForecastService(live_settings).forecast(
            stock=market.fetch_history("TCS.NS"),
            benchmark=market.fetch_benchmark_history(),
            evidence_ids=[],
        )
        assert forecast.available is True
        assert 0.0 <= forecast.probability <= 1.0
        assert forecast.diagnostics.sample_size > 250
        assert forecast.limitations


class TestLiveEndToEnd:
    async def test_full_run_on_live_providers(self) -> None:
        from app.api.deps import get_pipeline

        run = await get_pipeline().run("TCS.NS")
        assert run.status.value in {"complete", "partial"}
        assert run.observation is not None
        assert len(run.agent_reports) == 3
        assert run.thesis is not None
        assert run.forecast is not None
