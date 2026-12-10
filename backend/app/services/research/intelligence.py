"""Deterministic lineage and sufficiency diagnostics over persisted research snapshots."""

from __future__ import annotations

import hashlib
import json
from datetime import timedelta, timezone

from app.schemas.common import AgentRole, SourceType, utc_now
from app.schemas.evidence import Evidence
from app.schemas.intelligence import (
    ClaimDependency, ConfidenceDiagnostics, DependencyGraph, EvidenceImpact, SourcePassage,
    ShockCounterfactual, ShockPath,
)
from app.schemas.portfolio import Portfolio, PortfolioReassessment
from app.schemas.research import FeedItem, ResearchRun
from app.schemas.agents import AgentReport, Rebuttal, Thesis


def debate_fingerprint(run: ResearchRun) -> str:
    """Fingerprint only validated debate inputs; retrieval clocks do not change content."""
    sources = sorted(((
        e.content_hash, e.source_url, e.passage, e.published_at.isoformat() if e.published_at else None,
        e.provenance.publisher_domain, e.verification_status.value,
    ) for e in run.evidence if e.is_trusted and e.source_type not in {SourceType.FEED_ITEM, SourceType.MARKET_OBSERVATION}), key=repr)
    observation = run.observation.model_dump(mode="json") if run.observation else None
    if observation:
        observation.pop("as_of", None)  # retrieval time alone is not a research change
        observation.pop("data_note", None)  # contains the retrieval clock
    raw = json.dumps({"sources": sources, "observation": observation}, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def remap_cached_debate(
    previous: ResearchRun, current: ResearchRun,
) -> tuple[list[AgentReport], list[Rebuttal], Thesis] | None:
    """Rebind cited claims to current verified IDs, or decline the cache hit."""
    if previous.thesis is None:
        return None
    def key(e: Evidence) -> tuple:
        return (e.content_hash, e.source_url, e.passage, e.source_type)
    current_ids = {key(e): e.id for e in current.evidence if e.is_trusted}
    remap = {e.id: current_ids[key(e)] for e in previous.evidence if e.is_trusted and key(e) in current_ids}
    reports = [report.model_copy(deep=True) for report in previous.agent_reports]
    rebuttals = [rebuttal.model_copy(deep=True) for rebuttal in previous.rebuttals]
    thesis = previous.thesis.model_copy(deep=True)
    for claim in [claim for report in reports for claim in report.claims] + thesis.supporting_claims:
        if any(evidence_id not in remap for evidence_id in claim.evidence_ids):
            return None
        claim.evidence_ids = [remap[evidence_id] for evidence_id in claim.evidence_ids]
    return reports, rebuttals, thesis


def build_dependency_graph(run: ResearchRun) -> DependencyGraph:
    by_id = {e.id: e for e in run.evidence if e.is_trusted}
    nodes: list[ClaimDependency] = []
    reports = [(report.role, report.id, report.claims) for report in run.agent_reports]
    if run.thesis:
        reports.append((AgentRole.JUDGE, run.thesis.id, run.thesis.supporting_claims))
    for role, owner_id, claims in reports:
        for claim in claims:
            sources = [SourcePassage(
                evidence_id=e.id, source_url=e.source_url,
                document_title=e.document_title, passage=e.passage,
                locator=e.locator, content_hash=e.content_hash,
                verification_status=e.verification_status,
            ) for evidence_id in claim.evidence_ids if (e := by_id.get(evidence_id))]
            nodes.append(ClaimDependency(
                claim_id=claim.id, claim_text=claim.text, originating_agent=role,
                sources=sources,
                downstream_ids=[owner_id, *([run.thesis.id] if run.thesis and owner_id != run.thesis.id else [])],
            ))
    return DependencyGraph(
        claims=nodes,
        forecast_evidence_ids=list(run.forecast.evidence_ids) if run.forecast else [],
        scenario_evidence_ids=list(run.scenario.evidence_ids) if run.scenario else [],
    )


def assess_confidence(run: ResearchRun) -> ConfidenceDiagnostics:
    """Conservative, nonnumeric evidence sufficiency assessment."""
    # Accepted feed items copy a provider passage; count the provider once.
    documents = [e for e in run.evidence if e.is_trusted and e.source_type not in {
        SourceType.MARKET_OBSERVATION, SourceType.FEED_ITEM,
    }]
    publishers = {e.provenance.publisher_domain for e in documents if e.provenance.publisher_domain}
    cutoff = utc_now() - timedelta(days=30)
    stale = sum(
        e.published_at is None or (
            e.published_at if e.published_at.tzinfo else e.published_at.replace(tzinfo=timezone.utc)
        ) < cutoff for e in documents
    )
    outlooks = " ".join(r.proposed_outlook.lower() for r in run.agent_reports)
    opposing = any(w in outlooks for w in ("bullish", "positive", "upside", "buy")) and any(
        w in outlooks for w in ("bearish", "negative", "downside", "sell")
    )
    sentiment = run.sentiment.items if run.sentiment else []
    positive = {item.evidence_id for item in sentiment if item.label == "positive"}
    negative = {item.evidence_id for item in sentiment if item.label == "negative"}
    conflicting = sorted(positive | negative) if positive and negative else []
    reasons: list[str] = []
    if not documents:
        reasons.append("No independently verified non-market document supports a directional thesis.")
    if run.forecast is None or not run.forecast.available:
        reasons.append("Benchmark-relative forecast is unavailable.")
    if stale:
        reasons.append(f"{stale} verified document(s) are undated or older than 30 days.")
    if opposing:
        reasons.append("Analyst outlooks contain opposing directional language.")
    if conflicting:
        reasons.append("Verified documents carry opposing sentiment signals; this is not proof of factual contradiction.")
    if run.quarantined_items:
        reasons.append(f"{len(run.quarantined_items)} submitted or retrieved item(s) were quarantined and excluded.")
    if run.forecast and run.forecast.calibration_status.value != "backtested":
        reasons.append("Forecast has not passed a conditional out-of-sample calibration test.")
    abstain = not documents or run.forecast is None or not run.forecast.available or (opposing and len(publishers) < 2)
    assessment = "insufficient" if abstain else "limited" if (
        len(publishers) < 2 or stale or opposing or not run.forecast
        or run.forecast.calibration_status.value != "backtested"
    ) else "supported"
    return ConfidenceDiagnostics(
        assessment=assessment, abstain=abstain,
        verified_documents=len(documents), quarantined_items=len(run.quarantined_items),
        independent_publishers=len(publishers),
        stale_or_undated_documents=stale, opposing_outlooks=opposing,
        calibration_status=run.forecast.calibration_status.value if run.forecast else None,
        conflicting_evidence_ids=conflicting, reasons=reasons,
    )


def trace_impact(run: ResearchRun, evidence_id: str, portfolio: Portfolio | None = None) -> EvidenceImpact:
    graph = run.dependency_graph or build_dependency_graph(run)
    claim_ids = [node.claim_id for node in graph.claims if any(s.evidence_id == evidence_id for s in node.sources)]
    forecast_depends = evidence_id in graph.forecast_evidence_ids
    scenario_depends = evidence_id in graph.scenario_evidence_ids
    portfolio_ids = [portfolio.id] if portfolio and forecast_depends and run.id in portfolio.run_ids else []
    return EvidenceImpact(
        run_id=run.id, evidence_id=evidence_id, claim_ids=claim_ids,
        thesis_may_depend=bool(claim_ids and run.thesis),
        forecast_depends=forecast_depends, scenario_depends=scenario_depends,
        portfolio_ids=portfolio_ids,
    )


def build_shock_counterfactual(
    previous: ResearchRun, current: ResearchRun, item: FeedItem,
    reassessment: PortfolioReassessment | None,
) -> ShockCounterfactual:
    """Compare actual handling with an explicitly limited alternate handling path."""
    submitted = [e for e in current.evidence if e.origin_id == f"feeditem::{item.id}" and e.is_trusted]
    accepted = [e.id for e in submitted]
    supporting_hashes = {e.content_hash for e in submitted}
    support_ids = [
        e.id for e in current.evidence if e.is_trusted and e.source_type != SourceType.FEED_ITEM
        and e.content_hash in supporting_hashes
    ]
    before = reassessment.previous if reassessment else None
    after = reassessment.current if reassessment else None
    affected_tickers = []
    if before and after and before.id != after.id:
        old = {h.ticker: h.weight for h in before.holdings}
        new = {h.ticker: h.weight for h in after.holdings}
        affected_tickers = sorted(t for t in old.keys() | new.keys() if old.get(t, 0) != new.get(t, 0))
    if accepted:
        return ShockCounterfactual(
            accepted_path=ShockPath(
                label="Actual verified path", research_run_id=current.id,
                statistical_probability=current.forecast.probability if current.forecast else None,
                hypothetical_scenario_probability=current.scenario.scenario_probability if current.scenario else None,
                portfolio_id=after.id if after else None,
            ),
            rejected_path=ShockPath(
                label="Hypothetical rejection: preserve previous trusted conclusion",
                research_run_id=previous.id,
                statistical_probability=previous.forecast.probability if previous.forecast else None,
                portfolio_id=before.id if before else None,
            ),
            affected_evidence_ids=[*accepted, *support_ids], affected_position_tickers=affected_tickers,
            limitations=["The rejection path holds the previous snapshot fixed; market data may have changed between runs. It is not a fitted event-effect estimate."],
        )
    return ShockCounterfactual(
        rejected_path=ShockPath(
            label="Actual quarantined path", research_run_id=current.id,
            statistical_probability=current.forecast.probability if current.forecast else None,
            portfolio_id=after.id if after else None,
        ),
        limitations=["An accepted-event outcome is unavailable because the submitted claim was not verified. No hypothetical price or probability was invented."],
    )
