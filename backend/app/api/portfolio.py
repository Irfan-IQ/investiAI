"""Paper portfolio routes. Construction and stress testing are deterministic."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_pipeline, get_portfolio_service, get_repository
from app.config import get_settings
from app.schemas.portfolio import Portfolio, PortfolioConstraints, StressShock
from app.services.portfolio.allocation import Candidate

router = APIRouter()


class BuildPortfolioRequest(BaseModel):
    run_ids: list[str] = Field(min_length=1, max_length=20)
    virtual_capital: float | None = Field(default=None, gt=0, le=1e9)
    constraints: PortfolioConstraints | None = None


class StressRequest(BaseModel):
    portfolio_id: str
    shocks: list[StressShock] = Field(min_length=1, max_length=10)


@router.post("", response_model=Portfolio)
async def build_portfolio(payload: BuildPortfolioRequest) -> Portfolio:
    repository = get_repository()
    settings = get_settings()

    candidates: list[Candidate] = []
    missing: list[str] = []
    for run_id in payload.run_ids:
        run = repository.get_run(run_id)
        if run is None:
            missing.append(run_id)
            continue
        if run.observation is None:
            continue
        company = settings.company(run.ticker)
        candidates.append(
            Candidate(
                ticker=run.ticker,
                sector=company.sector if company else (run.sector or "Unclassified"),
                probability=run.forecast.probability if run.forecast else None,
                reference_price=run.observation.last_close,
                run_id=run.id,
            )
        )

    if missing:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "run_not_found",
                "message": "Some research runs were not found.",
                "detail": ", ".join(missing),
            },
        )
    if not candidates:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "no_usable_runs",
                "message": (
                    "None of the supplied runs carry a market observation, so no "
                    "portfolio can be constructed."
                ),
            },
        )

    price_frame = await get_pipeline().price_frame([c.ticker for c in candidates])
    portfolio = get_portfolio_service().build(
        candidates,
        virtual_capital=payload.virtual_capital,
        constraints=payload.constraints,
        price_history=price_frame if not price_frame.empty else None,
    )
    return repository.save_portfolio(portfolio)


@router.post("/stress", response_model=Portfolio)
def stress_portfolio(payload: StressRequest) -> Portfolio:
    repository = get_repository()
    portfolio = repository.get_portfolio(payload.portfolio_id)
    if portfolio is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "portfolio_not_found",
                "message": f"No portfolio '{payload.portfolio_id}'.",
            },
        )

    from app.services.portfolio.stress import apply_stress

    results = [
        apply_stress(
            portfolio.holdings, shock, virtual_capital=portfolio.virtual_capital
        )
        for shock in payload.shocks
    ]
    updated = portfolio.model_copy(update={"stress_results": results})
    return repository.save_portfolio(updated)


@router.get("/{portfolio_id}", response_model=Portfolio)
def get_portfolio(portfolio_id: str) -> Portfolio:
    portfolio = get_repository().get_portfolio(portfolio_id)
    if portfolio is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "portfolio_not_found",
                "message": f"No portfolio '{portfolio_id}'.",
            },
        )
    return portfolio
