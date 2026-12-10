"""Offline release guards: discovery, quotas and URL boundaries."""

import httpx
import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.services.agents.debate import DebateService
from app.services.agents.llm import LLMError
from app.services.ingestion.filings import DISCOVERY_PAGES, FilingProviderError, FilingService
from app.services.ingestion.http_fetch import UnsafeUrlError, assert_safe_url, fetch_bytes
from app.services.limits import LLMRequestBudget, ResearchLimits


def test_official_discovery_for_all_five_companies(settings, monkeypatch):
    assert len(DISCOVERY_PAGES) == 5
    def fake_fetch(url, **_):
        return url, '<a href="/reports/annual-report-2026.pdf">Annual Report 2026</a>' \
            '<a href="https://attacker.example/annual-report.pdf">Annual Report</a>'
    monkeypatch.setattr("app.services.ingestion.filings.fetch_text", fake_fetch)
    service = FilingService(settings, {"tcs.com", "infosys.com", "ril.com", "hdfc.bank.in", "sunpharma.com"})
    for ticker, page in DISCOVERY_PAGES.items():
        urls = service.discover(ticker)
        assert urls == [page.split("/", 3)[0] + "//" + page.split("/")[2] + "/reports/annual-report-2026.pdf"]


def test_discovery_failure_is_explicit(settings, monkeypatch):
    def unavailable(*_, **__):
        raise httpx.ConnectError("offline")
    monkeypatch.setattr("app.services.ingestion.filings.fetch_text", unavailable)
    with pytest.raises(FilingProviderError, match="unavailable"):
        FilingService(settings).discover("TCS.NS")


def test_filing_rejects_other_company_domain(settings):
    with pytest.raises(FilingProviderError):
        FilingService(settings).fetch("https://infosys.com/annual-report.pdf", "TCS.NS")


def test_rate_and_inflight_limits_are_bounded():
    now = [100.0]
    guard = ResearchLimits(per_minute=2, concurrent=1, clock=lambda: now[0])
    assert guard.allow_request("client")
    assert guard.allow_request("client")
    assert not guard.allow_request("client")
    assert guard.allow_request("other")
    now[0] += 60
    assert guard.allow_request("client")
    assert guard.enter("research:TCS") is None
    assert guard.enter("research:TCS") == "duplicate_research"
    assert guard.enter("research:INFY") == "research_capacity_exceeded"
    guard.leave("research:TCS")
    assert guard.enter("research:INFY") is None


def test_api_rate_limit_uses_standard_error_shape():
    app = create_app()
    app.state.research_limits = ResearchLimits(per_minute=1, concurrent=1)
    client = TestClient(app)
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/companies").status_code == 200
    denied = client.get("/api/companies")
    assert denied.status_code == 429
    assert denied.json()["error"]["code"] == "rate_limited"


@pytest.mark.asyncio
async def test_llm_run_and_hourly_budgets_do_not_call_provider():
    class FakeLLM:
        name = "fake"
        calls = 0
        async def complete_json(self, system, user):
            self.calls += 1
            return {}
    fake = FakeLLM()
    service = DebateService(Settings(_env_file=None, llm_max_requests_per_run=1), fake,
                            LLMRequestBudget(1))
    assert await service._complete_json("system", "user") == {}
    with pytest.raises(LLMError, match="per-run"):
        await service._complete_json("system", "user")
    assert fake.calls == 1
    other = DebateService(Settings(_env_file=None), fake, service._budget)
    with pytest.raises(LLMError, match="hourly"):
        await other._complete_json("system", "user")
    assert fake.calls == 1


def test_url_rejects_credentials_ports_and_cross_domain_redirect(monkeypatch):
    for url in ("https://user:pass@nseindia.com/a", "https://nseindia.com:8080/a"):
        with pytest.raises(UnsafeUrlError):
            assert_safe_url(url)
    monkeypatch.setattr("app.services.ingestion.http_fetch.assert_safe_url", lambda url: url)
    transport = httpx.MockTransport(lambda request: httpx.Response(302, headers={"location": "https://evil.example/a"}))
    original = httpx.Client
    monkeypatch.setattr("app.services.ingestion.http_fetch.httpx.Client",
                        lambda **kwargs: original(transport=transport, **kwargs))
    with pytest.raises(UnsafeUrlError, match="cross-domain"):
        fetch_bytes("https://nseindia.com/a", timeout=1, max_bytes=100)
