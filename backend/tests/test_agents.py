"""Deterministic debate tests with a model stub and no network access."""

import asyncio

import pytest

from app.schemas.common import AgentRole, Mode, ValidationStatus
from app.services.agents.debate import DebateService
from app.services.agents.llm import LLMError, _extract_json
from tests.conftest import trusted_news_document
from app.services.evidence.verification import VerificationService


class StubLLM:
    name = "stub-model"

    def __init__(self, evidence_id):
        self.evidence_id = evidence_id
        self.calls = []

    async def complete_json(self, system, user):
        self.calls.append((system, user))
        if "Judge" in system:
            return {
                "summary": "The verified record is limited.",
                "beginner_explanation": "The evidence has uncertainty.",
                "uncertainty": "More source data is needed.",
                "outlook": "Uncertain.",
                "supporting_claims": [
                    {"text": "TCS reported 99% profit growth.", "evidence_ids": [self.evidence_id]},
                ],
            }
        if "cross-examination" in system:
            return {"points": ["The opposing case is uncertain."], "concessions": []}
        return {
            "claims": [
                {"text": "TCS secured a cloud modernisation contract.", "evidence_ids": [self.evidence_id]},
                {"text": "TCS reported 99% profit growth.", "evidence_ids": [self.evidence_id]},
                {"text": "TCS won a contract.", "evidence_ids": ["ev_fabricated"]},
            ],
            "arguments": ["The event could matter."],
            "counterarguments": ["The impact is unmeasured."],
            "uncertainty": "Financial impact unknown.",
            "proposed_outlook": "Uncertain.",
        }


@pytest.mark.asyncio
async def test_independent_roles_rebuttals_and_judge_publish_supported_claims(settings):
    verified = VerificationService(settings).verify_documents("TCS.NS", [trusted_news_document()]).evidence[0]
    llm = StubLLM(verified.id)
    outcome = await DebateService(settings, llm).run(
        company_name="TCS", ticker="TCS.NS", observation=None,
        evidence=[verified], quarantined_count=0,
    )
    assert {report.role for report in outcome.reports} == {AgentRole.BULL, AgentRole.BEAR, AgentRole.QUANT}
    assert len(outcome.rebuttals) == 3
    assert len(llm.calls) == 7
    assert outcome.mode == Mode.LIVE
    assert all(len(report.claims) == 1 for report in outcome.reports)
    assert all(report.claims[0].validation_status == ValidationStatus.SUPPORTED for report in outcome.reports)
    assert outcome.thesis.supporting_claims == []
    assert any("unsupported claim" in warning for warning in outcome.warnings)


@pytest.mark.asyncio
async def test_unverified_evidence_never_reaches_model(settings):
    item = VerificationService(settings).verify_documents("TCS.NS", [trusted_news_document()]).evidence[0]
    item.verification_status = "unverified"
    llm = StubLLM(item.id)
    outcome = await DebateService(settings, llm).run(
        company_name="TCS", ticker="TCS.NS", observation=None,
        evidence=[item], quarantined_count=1,
    )
    assert all(item.id not in user for _, user in llm.calls)
    assert all(not report.claims for report in outcome.reports)


@pytest.mark.asyncio
async def test_timeout_falls_back_to_labelled_fixtures(settings):
    class SlowLLM:
        name = "slow"

        async def complete_json(self, system, user):
            await asyncio.sleep(1)
            return {}

    settings.llm_timeout_seconds = 0.01
    outcome = await DebateService(settings, SlowLLM()).run(
        company_name="TCS", ticker="TCS.NS", observation=None,
        evidence=[], quarantined_count=0,
    )
    assert outcome.mode == Mode.FIXTURE
    assert all(report.mode == Mode.FIXTURE for report in outcome.reports)
    assert outcome.thesis.mode == Mode.FIXTURE


def test_json_extraction_is_bounded_and_handles_multiple_objects():
    assert _extract_json('text {"ok": true} trailing {"other": 1}') == {"ok": True}
    with pytest.raises(LLMError):
        _extract_json("x" * 32_001)
