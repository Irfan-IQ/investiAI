"""Research pipeline orchestration.

Stage order: market data -> news -> verification -> debate -> forecast -> scenario.
Blocking provider calls run in worker threads so the event loop stays free. A failed
stage degrades the run to `partial` with a recorded warning; it never fabricates data.
"""

from __future__ import annotations

import asyncio

import pandas as pd

from app.config import Settings
from app.repositories.base import ResearchRepository
from app.schemas.common import Mode, RunStatus, SourceType, utc_now
from app.schemas.evidence import Evidence
from app.schemas.research import (
    CompanyInfo,
    FeedItem,
    MarketObservation,
    ResearchRun,
    RunDiff,
    StageStatus,
)
from app.services.agents.debate import DebateService
from app.services.evidence.injection import sanitise_for_prompt
from app.services.evidence.verification import VerificationService
from app.services.forecasting.engine import ForecastService
from app.services.forecasting.scenario import build_scenario
from app.services.ingestion.base import RawDocument
from app.services.ingestion.http_fetch import UnsafeUrlError, assert_safe_url
from app.services.ingestion.market_data import MarketDataService, PriceHistory, ProviderError
from app.services.ingestion.news import NewsProviderError, NewsService


class UnknownCompanyError(ValueError):
    """The ticker is not in the configured universe."""


def _stage(name: str, status: str, detail: str | None = None) -> StageStatus:
    now = utc_now()
    return StageStatus(
        name=name, status=status, detail=detail, started_at=now, finished_at=now
    )


def feed_item_to_document(item: FeedItem, settings: Settings) -> tuple[RawDocument, list[str]]:
    """Normalise a judge-submitted item. The declared event_type is never trusted."""
    notes: list[str] = []
    text = sanitise_for_prompt(item.text, max_chars=settings.max_feed_item_chars)
    url = item.source_url
    domain: str | None = None
    if url:
        try:
            assert_safe_url(url)
            from urllib.parse import urlparse

            host = (urlparse(url).hostname or "").lower()
            domain = host[4:] if host.startswith("www.") else host or None
        except UnsafeUrlError as exc:
            notes.append(f"source_url rejected ({exc}); treated as an unsourced item.")
            url = None
    if item.event_type:
        notes.append(
            f"Submitted event_type '{item.event_type}' is recorded as an untrusted hint "
            "and was not used for verification or routing."
        )
    first_line = text.split(". ")[0][:120] or "Judge-submitted feed item"
    return (
        RawDocument(
            title=first_line,
            text=text,
            source_type=SourceType.FEED_ITEM,
            provider="judge_feed",
            url=url,
            publisher=domain or "unattributed submission",
            publisher_domain=domain,
            published_at=item.submitted_at,
            mode=Mode.LIVE,
            retrieval_note="Submitted through the Market Shock Lab; content not fetched.",
            extra={"headline_fingerprint": f"feeditem::{item.id}"},
        ),
        notes,
    )


class ResearchPipeline:
    def __init__(
        self,
        *,
        settings: Settings,
        repository: ResearchRepository,
        market: MarketDataService,
        news: NewsService,
        verifier: VerificationService,
        debate: DebateService,
        forecaster: ForecastService,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._market = market
        self._news = news
        self._verifier = verifier
        self._debate = debate
        self._forecaster = forecaster

    async def run(
        self,
        ticker: str,
        *,
        injected_items: list[FeedItem] | None = None,
        previous_run_id: str | None = None,
    ) -> ResearchRun:
        company = self._settings.company(ticker)
        if company is None:
            raise UnknownCompanyError(
                f"'{ticker}' is not in the configured universe: "
                + ", ".join(c.ticker for c in self._settings.companies)
            )

        run = ResearchRun(
            ticker=company.ticker,
            company_name=company.name,
            sector=company.sector,
            status=RunStatus.RUNNING,
            mode=self._debate.mode,
            injected_items=list(injected_items or []),
            previous_run_id=previous_run_id,
        )

        histories = await self._fetch_market(run)
        if histories is None:
            run.status = RunStatus.FAILED
            run.updated_at = utc_now()
            return self._repository.save_run(run)
        stock_history, benchmark_history, observation = histories
        run.observation = observation

        market_evidence = self._verifier.verify_observation(observation)
        run.evidence.append(market_evidence)

        documents = await self._fetch_news(run, company)
        for item in injected_items or []:
            document, notes = feed_item_to_document(item, self._settings)
            documents.append(document)
            run.warnings.extend(notes)

        verification = self._verifier.verify_documents(company.ticker, documents)
        run.evidence.extend(verification.evidence)
        run.quarantined_items.extend(verification.quarantined)
        run.warnings.extend(verification.warnings)
        run.stages.append(
            _stage(
                "verification",
                "complete",
                f"{len(verification.evidence)} verified, "
                f"{len(verification.quarantined)} quarantined",
            )
        )

        trusted = [e for e in run.evidence if e.is_trusted]
        outcome = await self._debate.run(
            company_name=company.name,
            ticker=company.ticker,
            observation=observation,
            evidence=trusted,
            quarantined_count=len(run.quarantined_items),
        )
        run.agent_reports = outcome.reports
        run.rebuttals = outcome.rebuttals
        run.thesis = outcome.thesis
        run.warnings.extend(outcome.warnings)
        run.mode = outcome.mode
        run.stages.append(
            _stage(
                "debate",
                "complete",
                f"{len(outcome.reports)} analyst reports, "
                f"{len(outcome.rebuttals)} rebuttals, mode={outcome.mode.value}",
            )
        )

        try:
            run.forecast = await asyncio.to_thread(
                self._forecaster.forecast,
                stock=stock_history,
                benchmark=benchmark_history,
                evidence_ids=[market_evidence.id],
            )
            run.stages.append(
                _stage(
                    "forecast",
                    "complete",
                    f"method={run.forecast.method}",
                )
            )
        except Exception as exc:
            run.warnings.append(f"Forecast engine failed: {exc}")
            run.stages.append(_stage("forecast", "failed", str(exc)))

        injected_ids = {
            d.extra.get("headline_fingerprint")
            for d in documents
            if d.source_type == SourceType.FEED_ITEM
        }
        verified_injected = [
            e for e in verification.evidence if e.source_type == SourceType.FEED_ITEM
        ]
        if run.forecast and verified_injected:
            run.scenario = build_scenario(
                forecast=run.forecast, new_evidence=verified_injected
            )
            if run.scenario is None:
                run.warnings.append(
                    "The verified injected event matched no documented scenario rule, so "
                    "the probability was deliberately left unchanged."
                )
        elif run.forecast and injected_ids and not verified_injected:
            run.warnings.append(
                "Every injected item was quarantined, so the trusted forecast is unchanged "
                "by them, by design."
            )

        run.status = (
            RunStatus.PARTIAL
            if any(s.status == "failed" for s in run.stages)
            else RunStatus.COMPLETE
        )
        run.updated_at = utc_now()
        return self._repository.save_run(run)

    async def rerun_with_feed_item(
        self, previous_run: ResearchRun, item: FeedItem
    ) -> tuple[ResearchRun, RunDiff]:
        """Re-run research including the new item, preserving the previous run."""
        carried = list(previous_run.injected_items) + [item]
        new_run = await self.run(
            previous_run.ticker,
            injected_items=carried,
            previous_run_id=previous_run.id,
        )
        return new_run, build_run_diff(previous_run, new_run, item)

    async def price_frame(self, tickers: list[str]) -> pd.DataFrame:
        """Aligned close prices for portfolio simulation."""
        series: dict[str, pd.Series] = {}
        for ticker in tickers:
            try:
                history: PriceHistory = await asyncio.to_thread(
                    self._market.fetch_history, ticker
                )
            except ProviderError:
                continue
            close = history.close.copy()
            close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
            series[ticker] = close
        if not series:
            return pd.DataFrame()
        return pd.DataFrame(series).dropna().sort_index()

    async def _fetch_market(
        self, run: ResearchRun
    ) -> tuple[PriceHistory, PriceHistory, MarketObservation] | None:
        try:
            stock, benchmark = await asyncio.gather(
                asyncio.to_thread(self._market.fetch_history, run.ticker),
                asyncio.to_thread(self._market.fetch_benchmark_history),
            )
            observation = self._market.build_observation(stock, benchmark)
        except ProviderError as exc:
            run.warnings.append(
                f"Market data provider failed: {exc}. No prices were substituted."
            )
            run.stages.append(_stage("market_data", "failed", str(exc)))
            return None
        run.stages.append(
            _stage(
                "market_data",
                "complete",
                f"{stock.rows} stock rows, {benchmark.rows} benchmark rows, "
                f"session {observation.session_date}",
            )
        )
        return stock, benchmark, observation

    async def _fetch_news(
        self, run: ResearchRun, company: CompanyInfo
    ) -> list[RawDocument]:
        try:
            documents = await asyncio.to_thread(self._news.fetch, company.news_query)
        except NewsProviderError as exc:
            run.warnings.append(
                f"News provider failed: {exc}. The run continues on market data only; "
                "no placeholder articles were inserted."
            )
            run.stages.append(_stage("news", "failed", str(exc)))
            return []
        run.stages.append(
            _stage("news", "complete", f"{len(documents)} candidate documents")
        )
        return documents


def build_run_diff(
    previous: ResearchRun, current: ResearchRun, item: FeedItem
) -> RunDiff:
    """Explain what changed between two runs, and what deliberately did not."""
    previous_hashes = {e.content_hash for e in previous.evidence}
    current_hashes = {e.content_hash for e in current.evidence}
    added = len(current_hashes - previous_hashes)
    removed = len(previous_hashes - current_hashes)

    previous_probability = (
        previous.forecast.probability if previous.forecast else None
    )
    new_probability = current.forecast.probability if current.forecast else None
    delta = (
        round(new_probability - previous_probability, 4)
        if previous_probability is not None and new_probability is not None
        else None
    )

    origin = f"feeditem::{item.id}"
    quarantined_match = [q for q in current.quarantined_items if q.origin_id == origin]
    accepted_match = [e for e in current.evidence if e.origin_id == origin]

    explanation: list[str] = []
    if quarantined_match:
        reasons = sorted({r for q in quarantined_match for r in q.reasons})
        flags = sorted({f for q in quarantined_match for f in q.injection_flags})
        detail = ", ".join(reasons + ([f"injection:{f}" for f in flags] if flags else []))
        explanation.append(
            f"The injected item was quarantined ({detail}), so it never entered analyst "
            "context, the thesis or the forecast."
        )
    elif accepted_match:
        explanation.append(
            "The injected item passed verification and was added to the evidence set."
        )
    else:
        explanation.append(
            "The injected item did not appear in either the evidence set or the "
            "quarantine list, which indicates a pipeline fault worth investigating."
        )

    if delta is None:
        explanation.append("No probability comparison is available for these two runs.")
    elif abs(delta) < 1e-9:
        explanation.append(
            "The statistical probability is unchanged: it is computed from price history "
            "against the benchmark, which this item does not alter."
        )
    else:
        explanation.append(
            f"The statistical probability moved from {previous_probability:.1%} to "
            f"{new_probability:.1%} because the underlying price history advanced."
        )

    if current.scenario:
        explanation.append(
            f"A labelled scenario overlay was published: {current.scenario.rule_applied}."
        )

    return RunDiff(
        previous_run_id=previous.id,
        new_run_id=current.id,
        evidence_added=added,
        evidence_removed=removed,
        items_quarantined=len(current.quarantined_items),
        previous_probability=previous_probability,
        new_probability=new_probability,
        probability_delta=delta,
        probability_changed=bool(delta is not None and abs(delta) > 1e-9),
        explanation=explanation,
    )
