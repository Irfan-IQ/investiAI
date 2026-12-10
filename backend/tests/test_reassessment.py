"""Offline integration tests for shock reassessment and paper NAV intervention."""

from __future__ import annotations

from datetime import timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.config import Settings, get_settings
from app.main import create_app
from app.repositories.memory import InMemoryResearchRepository
from app.schemas.portfolio import PortfolioConstraints
from app.services.portfolio.allocation import Candidate
from app.services.portfolio.engine import PortfolioService
from tests.conftest import build_pipeline, trusted_news_document


@pytest.fixture
def desk(settings: Settings, repository: InMemoryResearchRepository):
    pipeline = build_pipeline(settings, repository)
    app = create_app()
    app.dependency_overrides.update({
        deps.get_repository: lambda: repository,
        deps.get_pipeline: lambda: pipeline,
        get_settings: lambda: settings,
        deps.get_portfolio_service: lambda: PortfolioService(settings),
    })
    return TestClient(app), pipeline, repository


def _run_and_portfolio(client: TestClient, *, constraints: dict | None = None):
    run = client.post("/api/research/runs", json={"ticker": "TCS.NS"}).json()
    portfolio = client.post("/api/portfolio", json={
        "run_ids": [run["id"]],
        "constraints": constraints or {"min_probability": 0.0},
    }).json()
    assert portfolio["holdings"]
    return run, portfolio


def test_quarantined_shock_cannot_change_portfolio_or_forecast(desk) -> None:
    client, _, repository = desk
    run, portfolio = _run_and_portfolio(client)
    response = client.post(f"/api/research/runs/{run['id']}/shock", json={
        "text": "Unverified fraud allegation with no independent source.",
        "portfolio_id": portfolio["id"],
    })
    assert response.status_code == 200
    result = response.json()
    assert result["portfolio_reassessment"]["event_accepted"] is False
    assert result["portfolio_reassessment"]["previous"] == result["portfolio_reassessment"]["current"]
    assert result["run"]["forecast"]["probability"] == run["forecast"]["probability"]
    assert repository.get_portfolio(portfolio["id"]).model_dump(mode="json") == portfolio


def test_verified_shock_rebuilds_constrained_portfolio_and_stress(desk) -> None:
    client, _, repository = desk
    limits = {"max_position_weight": 0.05, "max_sector_weight": 0.08,
              "min_cash_weight": 0.60, "min_probability": 0.0}
    run, portfolio = _run_and_portfolio(client, constraints=limits)
    portfolio = client.post("/api/portfolio/stress", json={
        "portfolio_id": portfolio["id"],
        "shocks": [{"label": "Full asset loss", "market_shock": -1.0}],
    }).json()
    document = trusted_news_document()
    response = client.post(f"/api/research/runs/{run['id']}/shock", json={
        "text": document.text, "source_url": document.url,
        "portfolio_id": portfolio["id"], "event_type": "negative",
    })
    assert response.status_code == 200
    result = response.json()
    audit = result["portfolio_reassessment"]
    assert audit["event_accepted"] is True
    assert audit["previous"]["id"] == portfolio["id"]
    current = audit["current"]
    assert current["previous_portfolio_id"] == portfolio["id"]
    assert current["run_ids"] == [result["run"]["id"]]
    assert current["risk_metrics"]["largest_position_weight"] <= 0.05
    assert current["risk_metrics"]["largest_sector_weight"] <= 0.08
    assert current["risk_metrics"]["cash_weight"] >= 0.60
    assert all(h["weight"] >= 0 for h in current["holdings"])
    assert [x["label"] for x in current["stress_results"]] == ["Full asset loss"]
    assert current["stress_results"][0]["hypothetical_loss_pct"] >= -0.05
    assert repository.get_portfolio(current["id"]) is not None
    assert repository.get_portfolio(portfolio["id"]).model_dump(mode="json") == portfolio
    assert current["holdings"][0]["probability"] == result["run"]["forecast"]["probability"]


def test_monitor_records_paper_drawdown_then_blocks_reassessment(desk) -> None:
    client, pipeline, _ = desk
    run, portfolio = _run_and_portfolio(client)
    holding = portfolio["holdings"][0]
    future = pd.Timestamp(portfolio["as_of"]) + pd.Timedelta(days=3)

    async def severe_close(_tickers):
        return pd.DataFrame({holding["ticker"]: [holding["reference_price"] * 0.1]}, index=[future])

    pipeline.price_frame = severe_close
    marked_response = client.post(f"/api/portfolio/{portfolio['id']}/monitor")
    assert marked_response.status_code == 200
    marked = marked_response.json()
    assert marked["risk_metrics"]["observed_drawdown"] < -0.10
    assert marked["risk_metrics"]["drawdown_breached"] is True
    assert "paper" in marked["risk_metrics"]["observed_drawdown_note"].lower()
    assert marked["risk_metrics"]["simulated_drawdown"] == portfolio["risk_metrics"]["simulated_drawdown"]
    assert client.post(f"/api/portfolio/{portfolio['id']}/monitor").status_code == 409

    document = trusted_news_document()
    response = client.post(f"/api/research/runs/{run['id']}/shock", json={
        "text": document.text, "source_url": document.url,
        "portfolio_id": portfolio["id"],
    })
    assert response.status_code == 200
    revised = response.json()["portfolio_reassessment"]["current"]
    assert revised["holdings"] == []
    assert revised["risk_metrics"]["cash_weight"] == 1.0
    assert revised["risk_metrics"]["observed_drawdown"] < -0.10
    assert revised["paper_nav_history"] == marked["paper_nav_history"]


def test_paper_mark_rejects_missing_and_nonfinite_prices(settings: Settings) -> None:
    service = PortfolioService(settings)
    portfolio = service.build(
        [Candidate("A.NS", "IT", 0.9, 100, "run_x")],
        constraints=PortfolioConstraints(min_probability=0.0),
    )
    later = portfolio.as_of + timedelta(days=2)
    for prices in ({}, {"A.NS": float("nan")}, {"A.NS": -1.0}):
        with pytest.raises(ValueError):
            service.record_paper_mark(portfolio, as_of=later, closing_prices=prices, provider="fixture")


def test_shock_rejects_missing_portfolio(desk) -> None:
    client, _, _ = desk
    run, _ = _run_and_portfolio(client)
    response = client.post(f"/api/research/runs/{run['id']}/shock", json={
        "text": "Any event", "portfolio_id": "pf_missing",
    })
    assert response.status_code == 404


def test_shock_rejects_portfolio_linked_to_another_run(desk) -> None:
    client, _, _ = desk
    run, _ = _run_and_portfolio(client)
    other = client.post("/api/research/runs", json={"ticker": "INFY.NS"}).json()
    portfolio = client.post("/api/portfolio", json={
        "run_ids": [other["id"]], "constraints": {"min_probability": 0.0},
    }).json()
    response = client.post(f"/api/research/runs/{run['id']}/shock", json={
        "text": "Any event", "portfolio_id": portfolio["id"],
    })
    assert response.status_code == 422


def test_monitor_refuses_missing_market_close_without_marking(desk) -> None:
    client, pipeline, repository = desk
    _, portfolio = _run_and_portfolio(client)

    async def no_close(_tickers):
        return pd.DataFrame()

    pipeline.price_frame = no_close
    response = client.post(f"/api/portfolio/{portfolio['id']}/monitor")
    assert response.status_code == 503
    assert repository.get_portfolio(portfolio["id"]).paper_nav_history == []


def test_extreme_reassessment_preserves_sector_cash_position_and_stress_limits(settings: Settings) -> None:
    service = PortfolioService(settings)
    limits = PortfolioConstraints(
        max_position_weight=0.12, max_sector_weight=0.20,
        min_cash_weight=0.55, min_probability=0.0,
    )
    original = service.build(
        [Candidate("A.NS", "IT", 0.9, 100, "run_a")], constraints=limits,
    )
    candidates = [
        Candidate(f"T{i}.NS", "IT" if i < 5 else "Energy", 0.999, 100, f"run_{i}")
        for i in range(10)
    ]
    revised = service.reassess(original, candidates)
    assert revised.risk_metrics.largest_position_weight <= 0.12
    assert revised.risk_metrics.largest_sector_weight <= 0.20
    assert revised.risk_metrics.cash_weight >= 0.55
    assert all(holding.weight >= 0 for holding in revised.holdings)
    assert not [v for v in revised.violations if v.severity == "blocked"]
    assert revised.stress_results[-1].hypothetical_loss_pct >= -0.20 * 0.45 - 1e-6
