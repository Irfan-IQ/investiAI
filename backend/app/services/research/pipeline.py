"""Research pipeline orchestration.

Stage order: market data -> news -> verification -> debate -> forecast -> scenario.
Blocking provider calls run in worker threads so the event loop stays free. A failed
stage degrades the run to `partial` with a recorded warning; it never fabricates data.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime

import pandas as pd

from app.config import Settings
from app.repositories.base import ResearchRepository
from app.schemas.common import Mode, RunStatus, SourceType, new_id, utc_now
from app.schemas.common import VerificationStatus
from app.schemas.evidence import QuarantinedItem
from app.schemas.intelligence import AuditEvent
from app.schemas.research import (
    CompanyInfo,
    FeedItem,
    MarketObservation,
    ResearchRun,
    RunDiff,
    StageStatus,
)
from app.services.research.interfaces import Debate, Filings, Forecasting, MarketData, News, Verifier
from app.services.evidence.injection import detect_hype, detect_injection, sanitise_for_prompt
from app.services.evidence.sentiment import analyze_evidence_sentiment
from app.services.forecasting.scenario import build_scenario
from app.services.research.intelligence import assess_confidence, build_dependency_graph, debate_fingerprint, remap_cached_debate
from app.services.ingestion.base import RawDocument
from app.services.ingestion.filings import FilingProviderError
from app.services.ingestion.http_fetch import UnsafeUrlError, assert_safe_url
from app.services.ingestion.market_data import MarketDataService, PriceHistory, ProviderError, resolve_indian_company
from app.services.ingestion.news import NewsProviderError


class UnknownCompanyError(ValueError):
    """The ticker is not in the configured universe."""


def _stage(
    name: str, status: str, detail: str | None = None, *, started_at: datetime | None = None
) -> StageStatus:
    now = utc_now()
    return StageStatus(
        name=name, status=status, detail=detail, started_at=started_at, finished_at=now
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
        market: MarketData,
        news: News,
        verifier: Verifier,
        debate: Debate,
        forecaster: Forecasting,
        filings: Filings | None = None,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._market = market
        self._news = news
        self._filings = filings
        self._verifier = verifier
        self._debate = debate
        self._forecaster = forecaster

    async def run(
        self,
        ticker: str,
        *,
        injected_items: list[FeedItem] | None = None,
        previous_run_id: str | None = None,
        filing_urls: list[str] | None = None,
    ) -> ResearchRun:
        started = time.monotonic()
        company = self._settings.company(ticker)
        if company is None and isinstance(self._market, MarketDataService):
            company = resolve_indian_company(ticker)
        if company is None:
            raise UnknownCompanyError(
                f"'{ticker}' is not a recognised NSE/BSE equity or in the configured universe."
            )

        run = ResearchRun(
            ticker=company.ticker,
            company_name=company.name,
            sector=company.sector,
            status=RunStatus.RUNNING,
            mode=self._debate.mode,
            injected_items=list(injected_items or []),
            previous_run_id=previous_run_id,
            filing_urls=list(filing_urls or []),
        )

        await self._checkpoint(run)
        try:
            await self._execute(run, company, filing_urls=filing_urls)
        except asyncio.CancelledError:
            run.status = RunStatus.FAILED
            run.warnings.append("Research was cancelled.")
            self._quarantine_pending(run)
            await self._checkpoint(run)
            raise
        except Exception:
            run.status = RunStatus.FAILED
            run.stages.append(_stage("research", "failed", "Research stage interrupted."))
            run.warnings.append("Research stopped before all stages completed.")
        self._quarantine_pending(run)
        run.dependency_graph = build_dependency_graph(run)
        run.confidence = assess_confidence(run)
        if run.confidence.abstain and run.thesis:
            run.thesis.outlook = "Abstain: evidence is insufficient for a supported directional thesis."
        run.execution_metrics.elapsed_ms = round((time.monotonic() - started) * 1000)
        for quarantined in run.quarantined_items:
            run.audit_events.append(AuditEvent(
                run_id=run.id, stage="verification", decision="quarantined",
                detail=f"{quarantined.id}: {quarantined.verification_status.value}; "
                + "; ".join(quarantined.reasons[:3]),
            ))
        run.audit_events.append(AuditEvent(
            run_id=run.id,
            stage="research", decision=run.status.value,
            detail="Research snapshot persisted with verified evidence and explicit limitations.",
            evidence_ids=[e.id for e in run.evidence if e.is_trusted],
        ))
        await self._checkpoint(run)
        return run

    async def _checkpoint(self, run: ResearchRun) -> None:
        run.updated_at = utc_now()
        await asyncio.to_thread(self._repository.save_run, run)

    @staticmethod
    def _quarantine_pending(run: ResearchRun) -> None:
        handled = {entry.origin_id for entry in [*run.evidence, *run.quarantined_items]}
        for item in run.injected_items:
            origin = f"feeditem::{item.id}"
            if origin not in handled:
                run.quarantined_items.append(QuarantinedItem(
                    ticker=run.ticker, source_type=SourceType.FEED_ITEM,
                    document_title="Judge-submitted feed item", passage=item.text,
                    verification_status=VerificationStatus.UNVERIFIED,
                    origin_id=origin, reasons=["Verification did not complete."],
                ))

    async def _execute(
        self, run: ResearchRun, company: CompanyInfo, *, filing_urls: list[str] | None = None
    ) -> None:
        histories = await self._fetch_market(run)
        if histories is None:
            run.status = RunStatus.FAILED
            run.updated_at = utc_now()
            return
        stock_history, benchmark_history, observation = histories
        run.observation = observation

        await self._checkpoint(run)
        market_evidence = self._verifier.verify_observation(observation)
        run.evidence.append(market_evidence)

        documents = await self._fetch_news(run, company)
        urls = [*company.filing_urls, *(filing_urls or [])]
        if not urls and self._filings is not None and self._settings.filing_discovery_enabled:
            try:
                urls = await asyncio.to_thread(self._filings.discover, company.ticker)
            except FilingProviderError as exc:
                run.warnings.append(f"Official filing discovery unavailable: {exc}")
            if not urls:
                run.warnings.append("No inspectable official filing was discovered; no filing citation was created.")
                run.stages.append(_stage("filings", "failed", "no official filing discovered"))
        if urls:
            documents.extend(await self._fetch_filings(run, company, urls))
        verification_started = utc_now()
        verification = self._verifier.verify_documents(company.ticker, documents)
        run.evidence.extend(verification.evidence)
        run.quarantined_items.extend(verification.quarantined)
        run.warnings.extend(verification.warnings)
        for item in run.injected_items:
            document, notes = await asyncio.to_thread(feed_item_to_document, item, self._settings)
            run.warnings.extend(notes)
            origin = f"feeditem::{item.id}"

            if detect_injection(document.text) or detect_hype(document.text):
                # Never corroborate or look up poisoned/hype items; quarantine immediately.
                document.publisher_domain = None
                document.publisher = "unattributed submission"
                checked = self._verifier.verify_documents(company.ticker, [document])
                run.quarantined_items.extend(checked.quarantined)
                run.warnings.extend(checked.warnings)
                continue

            support, corrob_reasons = self._verifier.corroborate_feed_item(
                document.text,
                source_url=document.url,
                candidates=verification.evidence,
            )
            if support is None:
                extra_docs = await self._fetch_shock_corroboration(run, company, document)
                if extra_docs:
                    extra_checked = self._verifier.verify_documents(company.ticker, extra_docs)
                    existing_hashes = {e.content_hash for e in run.evidence}
                    for ev in extra_checked.evidence:
                        if ev.content_hash not in existing_hashes:
                            run.evidence.append(ev)
                            verification.evidence.append(ev)
                            existing_hashes.add(ev.content_hash)
                    run.quarantined_items.extend(extra_checked.quarantined)
                    run.warnings.extend(extra_checked.warnings)
                    support, corrob_reasons = self._verifier.corroborate_feed_item(
                        document.text,
                        source_url=document.url,
                        candidates=verification.evidence,
                    )

            if support is not None:
                merged_reasons = list(dict.fromkeys([*support.verification_reasons, *corrob_reasons]))
                run.evidence.append(
                    support.model_copy(
                        update={
                            "id": new_id("ev"),
                            "source_type": SourceType.FEED_ITEM,
                            "origin_id": origin,
                            "verification_reasons": merged_reasons,
                        }
                    )
                )
            else:
                # A supplied URL is a claim of provenance, never an authenticated publisher.
                document.publisher_domain = None
                document.publisher = "unattributed submission"
                checked = self._verifier.verify_documents(company.ticker, [document])
                for q in checked.quarantined:
                    for reason in corrob_reasons:
                        if reason not in q.reasons:
                            q.reasons.append(reason)
                run.quarantined_items.extend(checked.quarantined)
                run.warnings.extend(checked.warnings)
        run.stages.append(
            _stage(
                "verification",
                "complete",
                f"{len(run.evidence)} verified, "
                f"{len(run.quarantined_items)} quarantined",
                started_at=verification_started,
            )
        )

        run.audit_events.append(AuditEvent(
            run_id=run.id,
            stage="verification", decision="completed",
            detail=f"{len(run.evidence)} evidence accepted; {len(run.quarantined_items)} items quarantined.",
            evidence_ids=[e.id for e in run.evidence if e.is_trusted],
        ))

        await self._checkpoint(run)
        # Accepted submissions refer back to provider evidence already in the debate.
        trusted = [e for e in run.evidence if e.is_trusted and e.source_type != SourceType.FEED_ITEM]
        run.sentiment = analyze_evidence_sentiment(run.evidence)
        debate_started = utc_now()
        run.debate_fingerprint = debate_fingerprint(run)
        previous = await asyncio.to_thread(self._repository.get_run, run.previous_run_id) if run.previous_run_id else None
        newest_origin = f"feeditem::{run.injected_items[-1].id}" if run.injected_items else None
        newest_accepted = any(e.origin_id == newest_origin and e.is_trusted for e in run.evidence)
        can_reuse = bool(
            previous and newest_origin and not newest_accepted
            and previous.debate_fingerprint == run.debate_fingerprint
            and previous.mode == self._debate.mode
            and (self._debate.mode == Mode.FIXTURE or all(
                report.model_name == getattr(self._debate, "model_name", None)
                for report in previous.agent_reports
            ))
            and previous.agent_reports and previous.thesis
        )
        cached = remap_cached_debate(previous, run) if can_reuse and previous else None
        reuse = cached is not None
        if reuse:
            run.agent_reports, run.rebuttals, run.thesis = cached
            run.mode = previous.mode
            run.execution_metrics.debate_cache_hit = True
            run.warnings.append("Verified debate inputs were unchanged; prior validated analyst and Judge conclusions were reused. New quarantine decisions remain visible separately.")
        else:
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
            run.execution_metrics.llm_requests = getattr(outcome, "llm_requests", 0)
            run.execution_metrics.estimated_tokens = getattr(outcome, "estimated_tokens", 0)
        run.audit_events.append(AuditEvent(
            run_id=run.id,
            stage="debate", decision="reused" if reuse else "recomputed",
            detail="Prior validated debate reused after unchanged trusted inputs." if reuse else "Analyst debate and Judge completed on trusted evidence.",
            evidence_ids=[e.id for e in trusted],
        ))
        run.stages.append(
            _stage(
                "debate",
                "complete",
                f"{len(run.agent_reports)} analyst reports, "
                f"{len(run.rebuttals)} rebuttals, mode={run.mode.value}, "
                f"cache_hit={run.execution_metrics.debate_cache_hit}",
                started_at=debate_started,
            )
        )

        await self._checkpoint(run)
        forecast_started = utc_now()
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
                    started_at=forecast_started,
                )
            )
            run.audit_events.append(AuditEvent(
                run_id=run.id,
                stage="forecast", decision="computed",
                detail=f"{run.forecast.method}; probability={run.forecast.probability}.",
                evidence_ids=run.forecast.evidence_ids,
            ))
        except Exception as exc:
            run.warnings.append(f"Forecast engine failed: {exc}")
            run.stages.append(_stage("forecast", "failed", str(exc), started_at=forecast_started))

        verified_injected = [
            e for e in run.evidence if e.is_trusted and e.source_type == SourceType.FEED_ITEM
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
            run.audit_events.append(AuditEvent(
                run_id=run.id,
                stage="shock", decision="verified",
                detail="Verified submission assessed separately from the statistical forecast.",
                evidence_ids=[e.id for e in verified_injected],
            ))
        elif run.forecast and run.injected_items and not verified_injected:
            run.warnings.append(
                "Every injected item was quarantined, so the trusted forecast is unchanged "
                "by them, by design."
            )
            run.audit_events.append(AuditEvent(
                run_id=run.id,
                stage="shock", decision="quarantined",
                detail="No submitted item entered trusted forecast or scenario inputs.",
            ))

        run.status = (
            RunStatus.PARTIAL
            if any(s.status == "failed" for s in run.stages)
            else RunStatus.COMPLETE
        )

    async def rerun_with_feed_item(
        self, previous_run: ResearchRun, item: FeedItem
    ) -> tuple[ResearchRun, RunDiff]:
        """Re-run research including the new item, preserving the previous run."""
        carried = list(previous_run.injected_items) + [item]
        new_run = await self.run(
            previous_run.ticker,
            injected_items=carried,
            previous_run_id=previous_run.id,
            filing_urls=previous_run.filing_urls,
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
        started = utc_now()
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
            run.stages.append(_stage("market_data", "failed", str(exc), started_at=started))
            return None
        run.stages.append(
            _stage(
                "market_data",
                "complete",
                f"{stock.rows} stock rows, {benchmark.rows} benchmark rows, "
                f"session {observation.session_date}",
                started_at=started,
            )
        )
        return stock, benchmark, observation

    async def _fetch_news(
        self, run: ResearchRun, company: CompanyInfo
    ) -> list[RawDocument]:
        started = utc_now()
        try:
            documents = await asyncio.to_thread(self._news.fetch, company.news_query)
        except NewsProviderError as exc:
            run.warnings.append(
                f"News provider failed: {exc}. The run continues on market data only; "
                "no placeholder articles were inserted."
            )
            run.stages.append(_stage("news", "failed", str(exc), started_at=started))
            return []
        run.stages.append(
            _stage("news", "complete", f"{len(documents)} candidate documents", started_at=started)
        )
        return documents

    async def _fetch_filings(
        self, run: ResearchRun, company: CompanyInfo, urls: list[str]
    ) -> list[RawDocument]:
        started = utc_now()
        if self._filings is None:
            run.warnings.append("Filing service not configured; filing URLs were skipped.")
            run.stages.append(_stage("filings", "failed", "filing service unavailable", started_at=started))
            return []
        documents: list[RawDocument] = []
        failures = 0
        for url in urls:
            try:
                doc = await asyncio.to_thread(self._filings.fetch, url, company.ticker)
                documents.append(doc)
            except FilingProviderError as exc:
                failures += 1
                run.warnings.append(f"Filing unavailable at {url}: {exc}")
        status = "failed" if failures == len(urls) else "complete"
        run.stages.append(
            _stage(
                "filings",
                status,
                f"{len(documents)} filing(s) retrieved, {failures} failed",
                started_at=started,
            )
        )
        return documents

    async def _fetch_shock_corroboration(
        self, run: ResearchRun, company: CompanyInfo, document: RawDocument
    ) -> list[RawDocument]:
        """Independently retrieve candidate news/filings to check a paraphrased shock."""
        from app.services.evidence.verification import _salient_terms_from_text

        terms = sorted(_salient_terms_from_text(document.text))[:6]
        extra_docs: list[RawDocument] = []
        if terms:
            query = " ".join(terms)
            try:
                extra_docs.extend(await asyncio.to_thread(self._news.fetch, query))
            except NewsProviderError as exc:
                run.warnings.append(
                    f"Shock corroboration lookup failed ({exc}); uncorroborated items remain quarantined."
                )
        if document.url and self._filings is not None:
            try:
                extra_docs.append(
                    await asyncio.to_thread(self._filings.fetch, document.url, company.ticker)
                )
            except FilingProviderError:
                pass
        return extra_docs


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
            f"{new_probability:.1%} on the refreshed market observations."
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
        previous_volatility_20d_annualised=previous.observation.volatility_20d_annualised if previous.observation else None,
        new_volatility_20d_annualised=current.observation.volatility_20d_annualised if current.observation else None,
        previous_probability=previous_probability,
        new_probability=new_probability,
        probability_delta=delta,
        probability_changed=bool(delta is not None and abs(delta) > 1e-9),
        explanation=explanation,
    )
