"""Research run and shock-injection routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from asyncio import to_thread
from app.repositories.base import ResearchRepository
from app.services.research.pipeline import ResearchPipeline

from app.api.deps import get_pipeline, get_repository, make_pipeline
from app.config import Settings, get_settings
from app.schemas.research import CreateRunRequest, FeedItem, ResearchRun, ShockRequest, ShockResponse
from app.services.research.pipeline import UnknownCompanyError
from app.services.agents.llm import GeminiClient

router = APIRouter()


@router.post("/research/runs", response_model=ResearchRun)
async def create_run(payload: CreateRunRequest,
                     pipeline: ResearchPipeline = Depends(get_pipeline),
                     repository: ResearchRepository = Depends(get_repository),
                     settings: Settings = Depends(get_settings)) -> ResearchRun:
    if payload.gemini_api_key:
        pipeline = make_pipeline(settings, repository, GeminiClient(settings, payload.gemini_api_key.get_secret_value()))
    try:
        return await pipeline.run(payload.ticker, filing_urls=payload.filing_urls)
    except UnknownCompanyError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "unknown_company", "message": str(exc)},
        ) from exc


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


@router.post("/research/runs/{run_id}/shock", response_model=ShockResponse)
async def inject_shock(run_id: str, payload: ShockRequest,
                       repository: ResearchRepository = Depends(get_repository),
                       pipeline: ResearchPipeline = Depends(get_pipeline),
                       settings: Settings = Depends(get_settings)) -> ShockResponse:
    previous = await to_thread(repository.get_run, run_id)
    if previous is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "run_not_found", "message": f"No research run '{run_id}'."},
        )
    if previous.status.value in {"running", "pending"}:
        raise HTTPException(409, detail={"code": "run_in_progress", "message": "Wait for the parent run to finish."})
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
    if payload.gemini_api_key:
        pipeline = make_pipeline(settings, repository, GeminiClient(settings, payload.gemini_api_key.get_secret_value()))
    run, diff = await pipeline.rerun_with_feed_item(previous, item)
    return ShockResponse(run=run, diff=diff, previous_run=previous, item=item)
