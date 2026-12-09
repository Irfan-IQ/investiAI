"""MongoDB snapshot storage using the public Pydantic wire format."""
from pymongo import MongoClient

from app.schemas.research import ResearchRun
from app.schemas.portfolio import Portfolio


class MongoRepository:
    backend_name = "MongoDB"
    is_durable = True

    def __init__(self, uri: str, database: str):
        client = MongoClient(uri, timeoutMS=5000, serverSelectionTimeoutMS=3000)
        try:
            self.db = client[database]
            self.db.runs.create_index([("created_at", -1)])
        except Exception:
            client.close()
            raise

    def save_run(self, run: ResearchRun) -> ResearchRun:
        self.db.runs.replace_one({"_id": run.id}, run.model_dump(mode="json"), upsert=True)
        return run

    def get_run(self, run_id: str) -> ResearchRun | None:
        data = self.db.runs.find_one({"_id": run_id})
        return ResearchRun.model_validate(data) if data else None

    def list_runs(self, limit: int = 50) -> list[ResearchRun]:
        rows = self.db.runs.find().sort("created_at", -1).limit(limit)
        return [ResearchRun.model_validate(row) for row in rows]

    def save_portfolio(self, portfolio: Portfolio) -> Portfolio:
        self.db.portfolios.replace_one({"_id": portfolio.id}, portfolio.model_dump(mode="json"), upsert=True)
        return portfolio

    def get_portfolio(self, portfolio_id: str) -> Portfolio | None:
        data = self.db.portfolios.find_one({"_id": portfolio_id})
        return Portfolio.model_validate(data) if data else None
