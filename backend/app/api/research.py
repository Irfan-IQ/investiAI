"""Research run and shock-injection routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request
from asyncio import to_thread
from app.repositories.base import ResearchRepository
from app.services.research.pipeline import ResearchPipeline

from app.api.deps import get_pipeline, get_repository, get_portfolio_service, make_pipeline
from app.config import Settings, get_settings
from app.schemas.research import CreateRunRequest, FeedItem, ResearchRun, ShockRequest, ShockResponse
from app.services.research.pipeline import UnknownCompanyError
from app.services.agents.llm import GeminiClient
from app.services.portfolio.engine import PortfolioService
from app.services.portfolio.allocation import Candidate
from app.schemas.portfolio import PortfolioReassessment
from app.schemas.intelligence import AuditEvent, DependencyGraph, EvidenceImpact
from app.services.research.intelligence import build_dependency_graph, build_shock_counterfactual, trace_impact

router = APIRouter()


@router.post("/research/runs", response_model=ResearchRun)
async def create_run(payload: CreateRunRequest,
                     request: Request,
                     pipeline: ResearchPipeline = Depends(get_pipeline),
                     repository: ResearchRepository = Depends(get_repository),
                     settings: Settings = Depends(get_settings)) -> ResearchRun:
    key = f"research:{payload.ticker.upper()}"
    refusal = request.app.state.research_limits.enter(key)
    if refusal:
        raise HTTPException(409 if refusal == "duplicate_research" else 429,
                            detail={"code": refusal, "message": "Research request is already in progress or at capacity."})
    try:
        if payload.gemini_api_key:
            pipeline = make_pipeline(settings, repository, GeminiClient(settings, payload.gemini_api_key.get_secret_value()))
        return await pipeline.run(payload.ticker, filing_urls=payload.filing_urls)
    except UnknownCompanyError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "unknown_company", "message": str(exc)},
        ) from exc
    finally:
        request.app.state.research_limits.leave(key)


@router.get("/research/runs", response_model=list[ResearchRun])
def list_runs(limit: int = 25, repository: ResearchRepository = Depends(get_repository)) -> list[ResearchRun]:
    return repository.list_runs(limit=min(max(limit, 1), 100))


@router.get("/research/runs/{run_id}", response_model=ResearchRun)
def get_run(run_id: str, repository: ResearchRepository = Depends(get_repository)) -> ResearchRun:
    run = repository.get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "run_not_found", "message": f"No research run '{run_id}'."},
        )
    return run


@router.get("/research/runs/{run_id}/graph", response_model=DependencyGraph)
def get_dependency_graph(run_id: str, repository: ResearchRepository = Depends(get_repository)) -> DependencyGraph:
    run = get_run(run_id, repository)
    return run.dependency_graph or build_dependency_graph(run)


@router.get("/research/runs/{run_id}/impact/{evidence_id}", response_model=EvidenceImpact)
def get_evidence_impact(
    run_id: str, evidence_id: str, portfolio_id: str | None = None,
    repository: ResearchRepository = Depends(get_repository),
) -> EvidenceImpact:
    run = get_run(run_id, repository)
    if evidence_id not in {e.id for e in run.evidence}:
        raise HTTPException(404, detail={"code": "evidence_not_found", "message": "Evidence not found in this run."})
    portfolio = repository.get_portfolio(portfolio_id) if portfolio_id else None
    if portfolio_id and portfolio is None:
        raise HTTPException(404, detail={"code": "portfolio_not_found", "message": "Portfolio not found."})
    return trace_impact(run, evidence_id, portfolio)


@router.get("/research/runs/{run_id}/audit", response_model=list[AuditEvent])
def get_research_audit(run_id: str, repository: ResearchRepository = Depends(get_repository)) -> list[AuditEvent]:
    run = get_run(run_id, repository)
    events: list[AuditEvent] = []
    seen: set[str] = set()
    for _ in range(25):
        if run.id in seen:
            break
        seen.add(run.id)
        events.extend(run.audit_events)
        if not run.previous_run_id:
            break
        prior = repository.get_run(run.previous_run_id)
        if prior is None:
            break
        run = prior
    return sorted(events, key=lambda event: event.at)


@router.post("/research/runs/{run_id}/shock", response_model=ShockResponse)
async def inject_shock(run_id: str, payload: ShockRequest,
                       request: Request,
                       repository: ResearchRepository = Depends(get_repository),
                       pipeline: ResearchPipeline = Depends(get_pipeline),
                       settings: Settings = Depends(get_settings),
                       portfolio_service: PortfolioService = Depends(get_portfolio_service)) -> ShockResponse:
    previous = await to_thread(repository.get_run, run_id)
    if previous is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "run_not_found", "message": f"No research run '{run_id}'."},
        )
    if previous.status.value in {"running", "pending"}:
        raise HTTPException(409, detail={"code": "run_in_progress", "message": "Wait for the parent run to finish."})
    prior_portfolio = None
    if payload.portfolio_id:
        prior_portfolio = await to_thread(repository.get_portfolio, payload.portfolio_id)
        if prior_portfolio is None:
            raise HTTPException(404, detail={"code": "portfolio_not_found", "message": "Portfolio not found."})
        linked_ids = prior_portfolio.run_ids or [h.run_id for h in prior_portfolio.holdings if h.run_id]
        if previous.id not in linked_ids:
            raise HTTPException(422, detail={"code": "portfolio_run_mismatch", "message": "Portfolio is not linked to the parent research run."})
    if len(payload.text) > settings.max_feed_item_chars:
        raise HTTPException(
            status_code=413,
            detail={
                "code": "feed_item_too_large",
                "message": (
                    f"Feed item exceeds {settings.max_feed_item_chars} characters."
                ),
            },
        )

    item = FeedItem(
        ticker=previous.ticker,
        text=payload.text,
        source_url=payload.source_url,
        event_type=payload.event_type,
    )
    key = f"shock:{run_id}"
    refusal = request.app.state.research_limits.enter(key)
    if refusal:
        raise HTTPException(409 if refusal == "duplicate_research" else 429,
                            detail={"code": refusal, "message": "Research request is already in progress or at capacity."})
    try:
        if payload.gemini_api_key:
            pipeline = make_pipeline(settings, repository, GeminiClient(settings, payload.gemini_api_key.get_secret_value()))
        run, diff = await pipeline.rerun_with_feed_item(previous, item)
    finally:
        request.app.state.research_limits.leave(key)
    reassessment = None
    if prior_portfolio is not None:
        origin = f"feeditem::{item.id}"
        accepted = any(e.origin_id == origin and e.is_trusted for e in run.evidence)
        if not accepted or run.observation is None or run.forecast is None:
            reassessment = PortfolioReassessment(
                event_accepted=False, previous=prior_portfolio, current=prior_portfolio,
                explanation=["Submitted item was not verified into a complete research run; portfolio allocation and risk results were preserved."],
            )
        else:
            linked_ids = prior_portfolio.run_ids or [h.run_id for h in prior_portfolio.holdings if h.run_id]
            candidates: list[Candidate] = []
            for linked_id in linked_ids:
                source = run if linked_id == previous.id else await to_thread(repository.get_run, linked_id)
                if source is None or source.observation is None:
                    raise HTTPException(409, detail={"code": "portfolio_source_missing", "message": "A linked research run is unavailable for reassessment."})
                company = settings.company(source.ticker)
                candidates.append(Candidate(
                    ticker=source.ticker,
                    sector=company.sector if company else (source.sector or "Unclassified"),
                    probability=source.forecast.probability if source.forecast and source.forecast.available else None,
                    reference_price=source.observation.last_close,
                    run_id=source.id,
                ))
            frame = await pipeline.price_frame([c.ticker for c in candidates])
            updated = await to_thread(
                portfolio_service.reassess, prior_portfolio, candidates,
                price_history=frame if not frame.empty else None,
            )
            updated = await to_thread(repository.save_portfolio, updated)
            reassessment = PortfolioReassessment(
                event_accepted=True, previous=prior_portfolio, current=updated,
                explanation=[
                    "Verified event triggered a fresh constrained paper allocation using statistical forecasts only.",
                    "The separately labelled hypothetical scenario probability was not used for allocation.",
                    "Before and after portfolios include exposure, delayed-close drawdown measures and identical stress assumptions.",
                ],
            )
            run.audit_events.append(AuditEvent(
                run_id=run.id, stage="portfolio", decision="reassessed",
                detail=f"Paper portfolio {prior_portfolio.id} reassessed as {updated.id}; constraints and stress recomputed.",
                evidence_ids=[e.id for e in run.evidence if e.origin_id == origin and e.is_trusted],
            ))
            await to_thread(repository.save_run, run)
    counterfactual = build_shock_counterfactual(previous, run, item, reassessment)
    return ShockResponse(run=run, diff=diff, previous_run=previous, item=item,
                         portfolio_reassessment=reassessment, counterfactual=counterfactual)
