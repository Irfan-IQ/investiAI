"""Persistence interface. Implemented in-memory today; a MongoDB implementation drops in
behind the same protocol without touching services or routes."""

from __future__ import annotations

from typing import Protocol

from app.schemas.portfolio import Portfolio
from app.schemas.research import ResearchRun


class ResearchRepository(Protocol):
    backend_name: str
    is_durable: bool

    def save_run(self, run: ResearchRun) -> ResearchRun: ...
    def get_run(self, run_id: str) -> ResearchRun | None: ...
    def list_runs(self, limit: int = 50) -> list[ResearchRun]: ...
    def save_portfolio(self, portfolio: Portfolio) -> Portfolio: ...
    def get_portfolio(self, portfolio_id: str) -> Portfolio | None: ...
