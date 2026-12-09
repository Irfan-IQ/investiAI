"""In-memory development repository.

Clearly labelled and NOT durable: everything is lost when the process restarts. The API
reports `storage.durable = false` so the frontend can say so rather than implying a
database is attached.
"""

from __future__ import annotations

from threading import RLock

from app.schemas.portfolio import Portfolio
from app.schemas.research import ResearchRun


class InMemoryResearchRepository:
    backend_name = "in-memory (development; not durable)"
    is_durable = False

    def __init__(self) -> None:
        self._runs: dict[str, ResearchRun] = {}
        self._order: list[str] = []
        self._portfolios: dict[str, Portfolio] = {}
        self._lock = RLock()

    def save_run(self, run: ResearchRun) -> ResearchRun:
        with self._lock:
            if run.id not in self._runs:
                self._order.append(run.id)
            self._runs[run.id] = run.model_copy(deep=True)
            return run

    def get_run(self, run_id: str) -> ResearchRun | None:
        with self._lock:
            run = self._runs.get(run_id)
            return run.model_copy(deep=True) if run else None

    def list_runs(self, limit: int = 50) -> list[ResearchRun]:
        with self._lock:
            ids = list(reversed(self._order))[:limit]
            return [self._runs[i].model_copy(deep=True) for i in ids]

    def save_portfolio(self, portfolio: Portfolio) -> Portfolio:
        with self._lock:
            self._portfolios[portfolio.id] = portfolio.model_copy(deep=True)
            return portfolio

    def get_portfolio(self, portfolio_id: str) -> Portfolio | None:
        with self._lock:
            portfolio = self._portfolios.get(portfolio_id)
            return portfolio.model_copy(deep=True) if portfolio else None
