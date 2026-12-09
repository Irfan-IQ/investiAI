"""Research run and shock-injection routes."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_pipeline, get_repository
from app.config import get_settings
from app.schemas.research import FeedItem, ResearchRun, RunDiff
from app.services.research.pipeline import UnknownCompanyError

router = APIRouter()


class CreateRunRequest(BaseModel):
    ticker: str = Field(min_length=1, max_length=24)


class ShockRequest(BaseModel):
    """Arbitrary judge-submitted content. event_type is an untrusted hint."""

    text: str = Field(min_length=1)
    source_url: str | None = Field(default=None, max_length=2048)
    event_type: str | None = Field(default=None, max_length=64)


class ShockResponse(BaseModel):
    run: ResearchRun
    diff: RunDiff
    previous_run: ResearchRun
    # The item just submitted, so the client can show how *this* item was handled
    # rather than every item carried forward from earlier reruns.
    item: FeedItem


@router.post("/research/runs", response_model=ResearchRun)
async def create_run(payload: CreateRunRequest) -> ResearchRun:
    try:
        return await get_pipeline().run(payload.ticker)
    except UnknownCompanyError as exc:
        raise HTTPException(
            status_code=400,
            detail={"code": "unknown_company", "message": str(exc)},
        ) from exc


@router.get("/research/runs", response_model=list[ResearchRun])
def list_runs(limit: int = 25) -> list[ResearchRun]:
    return get_repository().list_runs(limit=min(max(limit, 1), 100))


@router.get("/research/runs/{run_id}", response_model=ResearchRun)
def get_run(run_id: str) -> ResearchRun:
    run = get_repository().get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "run_not_found", "message": f"No research run '{run_id}'."},
        )
    return run


@router.post("/research/runs/{run_id}/shock", response_model=ShockResponse)
async def inject_shock(run_id: str, payload: ShockRequest) -> ShockResponse:
    settings = get_settings()
    repository = get_repository()
    previous = repository.get_run(run_id)
    if previous is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "run_not_found", "message": f"No research run '{run_id}'."},
        )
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
    run, diff = await get_pipeline().rerun_with_feed_item(previous, item)
    return ShockResponse(run=run, diff=diff, previous_run=previous, item=item)
