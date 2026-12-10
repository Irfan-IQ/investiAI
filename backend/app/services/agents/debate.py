"""Debate orchestration: three analysts in parallel, one rebuttal round, then the Judge.

Every model output is parsed into our schema and every claim is validated against the
run's evidence before it is published. If a role's model call fails we substitute a
labelled fixture report for that role and record a warning, rather than dropping the
analyst or inventing content.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

from app.config import Settings
from app.schemas.agents import AgentReport, Rebuttal, Thesis
from app.schemas.common import AgentRole, ClaimKind, Mode, ValidationStatus
from app.schemas.evidence import Claim, Evidence
from app.schemas.research import MarketObservation
from app.services.agents import fixtures, prompts
from app.services.agents.llm import LLMClient
from app.services.agents.llm import LLMError
from app.services.limits import LLMRequestBudget
from app.services.evidence.validation import ClaimValidator

ANALYST_ROLES: tuple[AgentRole, ...] = (AgentRole.BULL, AgentRole.BEAR, AgentRole.QUANT)
_REBUTTAL_PAIRS: tuple[tuple[AgentRole, AgentRole], ...] = (
    (AgentRole.BULL, AgentRole.BEAR),
    (AgentRole.BEAR, AgentRole.BULL),
    (AgentRole.QUANT, AgentRole.BULL),
)
_MAX_CLAIMS = 6
_MAX_LIST = 5


@dataclass
class DebateOutcome:
    reports: list[AgentReport] = field(default_factory=list)
    rebuttals: list[Rebuttal] = field(default_factory=list)
    thesis: Thesis | None = None
    warnings: list[str] = field(default_factory=list)
    mode: Mode = Mode.LIVE
    llm_requests: int = 0
    estimated_tokens: int = 0


def _as_str(value: Any, limit: int = 2000) -> str:
    return str(value).strip()[:limit] if value is not None else ""


def _as_str_list(value: Any, limit: int = _MAX_LIST) -> list[str]:
    if not isinstance(value, list):
        return []
    return [_as_str(v, 600) for v in value if _as_str(v, 600)][:limit]


def _parse_claims(value: Any) -> list[Claim]:
    if not isinstance(value, list):
        return []
    claims: list[Claim] = []
    for raw in value[:_MAX_CLAIMS]:
        if not isinstance(raw, dict):
            continue
        text = _as_str(raw.get("text"), 600)
        if not text:
            continue
        ids = raw.get("evidence_ids")
        evidence_ids = (
            [_as_str(i, 64) for i in ids if _as_str(i, 64)][:5]
            if isinstance(ids, list)
            else []
        )
        kind = (
            ClaimKind.INFERENCE
            if _as_str(raw.get("kind")).lower() == "inference"
            else ClaimKind.FACT
        )
        claims.append(Claim(text=text, evidence_ids=evidence_ids, kind=kind))
    return claims


class DebateService:
    """Runs the analyst debate, live if a credential exists, otherwise with fixtures."""

    def __init__(self, settings: Settings, llm: LLMClient | None, budget: LLMRequestBudget | None = None) -> None:
        self._settings = settings
        self._llm = llm
        self._budget = budget
        self._request_count = 0
        self._estimated_tokens = 0

    async def _complete_json(self, system: str, user: str) -> dict[str, Any]:
        assert self._llm is not None
        if self._request_count >= self._settings.llm_max_requests_per_run:
            raise LLMError("per-run model request budget exhausted")
        if self._budget is not None and not self._budget.reserve():
            raise LLMError("hourly model request budget exhausted")
        self._request_count += 1
        self._estimated_tokens += (len(system) + len(user) + 3) // 4
        result = await self._llm.complete_json(system, user)
        self._estimated_tokens += (len(json.dumps(result, ensure_ascii=False)) + 3) // 4
        return result

    @property
    def mode(self) -> Mode:
        return Mode.LIVE if self._llm else Mode.FIXTURE

    @property
    def model_name(self) -> str | None:
        return self._llm.name if self._llm else None

    async def run(
        self,
        *,
        company_name: str,
        ticker: str,
        observation: MarketObservation | None,
        evidence: list[Evidence],
        quarantined_count: int,
    ) -> DebateOutcome:
        self._request_count = 0
        self._estimated_tokens = 0
        outcome = DebateOutcome(mode=self.mode)
        evidence = [item for item in evidence if item.is_trusted]
        validator = ClaimValidator(evidence)
        evidence_block = prompts.render_evidence(
            evidence, max_chars=self._settings.max_passage_chars
        )
        horizon = self._settings.forecast_horizon_trading_days
        benchmark = self._settings.benchmark_name

        if self._llm is None:
            outcome.warnings.append(
                "No LLM credential configured: analyst reports are deterministic fixtures, "
                "not model output."
            )
            reports = [
                fixtures.build_fixture_report(
                    role,
                    company_name=company_name,
                    observation=observation,
                    evidence=evidence,
                )
                for role in ANALYST_ROLES
            ]
        else:
            results = await asyncio.gather(
                *(
                    self._analyst(
                        role,
                        company_name=company_name,
                        ticker=ticker,
                        benchmark=benchmark,
                        horizon=horizon,
                        evidence_block=evidence_block,
                    )
                    for role in ANALYST_ROLES
                ),
                return_exceptions=True,
            )
            reports = []
            for role, result in zip(ANALYST_ROLES, results, strict=True):
                if isinstance(result, AgentReport):
                    reports.append(result)
                    continue
                outcome.warnings.append(
                    f"{role.value} analyst model call failed; substituted a "
                    "labelled fixture report."
                )
                reports.append(
                    fixtures.build_fixture_report(
                        role,
                        company_name=company_name,
                        observation=observation,
                        evidence=evidence,
                    )
                )

        allowed_nums = {float(horizon)}
        masked = (benchmark, company_name, ticker)

        for report in reports:
            validated = validator.validate_all(report.claims)
            rejected = len(validated) - sum(
                claim.validation_status == ValidationStatus.SUPPORTED for claim in validated
            )
            if rejected:
                outcome.warnings.append(
                    f"{report.role.value} analyst: {rejected} unsupported claim(s) omitted."
                )
            report.claims = [
                claim for claim in validated
                if claim.validation_status == ValidationStatus.SUPPORTED
            ]
            kept_args, arg_reasons = validator.validate_text_items(
                report.arguments, allowed_numbers=allowed_nums, masked_tokens=masked
            )
            if arg_reasons:
                outcome.warnings.append(
                    f"{report.role.value} analyst: {len(arg_reasons)} argument(s) omitted "
                    f"({arg_reasons[0]})."
                )
                report.arguments = kept_args
            kept_counter, counter_reasons = validator.validate_text_items(
                report.counterarguments, allowed_numbers=allowed_nums, masked_tokens=masked
            )
            if counter_reasons:
                outcome.warnings.append(
                    f"{report.role.value} analyst: {len(counter_reasons)} counterargument(s) omitted "
                    f"({counter_reasons[0]})."
                )
                report.counterarguments = kept_counter
            outlook_reason = validator.validate_text(
                report.proposed_outlook, allowed_numbers=allowed_nums, masked_tokens=masked
            )
            if outlook_reason:
                outcome.warnings.append(
                    f"{report.role.value} analyst outlook omitted ({outlook_reason})."
                )
                report.proposed_outlook = (
                    "Withheld: proposed outlook contained unverified numerical claims or contradictions."
                )
        outcome.reports = reports

        by_role = {r.role: r for r in reports}
        if self._llm is None:
            outcome.rebuttals = [
                fixtures.build_fixture_rebuttal(role, opponent)
                for role, opponent in _REBUTTAL_PAIRS
            ]
        else:
            pairs = [
                (role, opponent)
                for role, opponent in _REBUTTAL_PAIRS
                if opponent in by_role
            ]
            rebuttal_results = await asyncio.gather(
                *(
                    self._rebuttal(role, by_role[opponent], evidence_block)
                    for role, opponent in pairs
                ),
                return_exceptions=True,
            )
            for (role, opponent), result in zip(pairs, rebuttal_results, strict=True):
                if isinstance(result, Rebuttal):
                    outcome.rebuttals.append(result)
                else:
                    outcome.warnings.append(
                        f"{role.value} rebuttal model call failed; substituted "
                        "a labelled fixture rebuttal."
                    )
                    outcome.rebuttals.append(
                        fixtures.build_fixture_rebuttal(role, opponent)
                    )

        for rebuttal in outcome.rebuttals:
            kept_points, pt_reasons = validator.validate_text_items(
                rebuttal.points, allowed_numbers=allowed_nums, masked_tokens=masked
            )
            if pt_reasons:
                outcome.warnings.append(
                    f"{rebuttal.role.value} rebuttal: {len(pt_reasons)} point(s) omitted ({pt_reasons[0]})."
                )
                rebuttal.points = kept_points
            kept_concessions, con_reasons = validator.validate_text_items(
                rebuttal.concessions, allowed_numbers=allowed_nums, masked_tokens=masked
            )
            if con_reasons:
                outcome.warnings.append(
                    f"{rebuttal.role.value} rebuttal: {len(con_reasons)} concession(s) omitted ({con_reasons[0]})."
                )
                rebuttal.concessions = kept_concessions

        quarantine_note = (
            f"{quarantined_count} input(s) were quarantined as unverified, duplicated or "
            "malicious and are deliberately absent from the evidence above."
            if quarantined_count
            else "No inputs were quarantined in this run."
        )
        thesis: Thesis | None = None
        if self._llm is not None:
            try:
                thesis = await self._judge(
                    company_name=company_name,
                    ticker=ticker,
                    benchmark=benchmark,
                    horizon=horizon,
                    reports=reports,
                    rebuttals=outcome.rebuttals,
                    evidence_block=evidence_block,
                    quarantine_note=quarantine_note,
                )
            except Exception:
                outcome.warnings.append(
                    "Judge model call failed; substituted a labelled fixture thesis."
                )
        if thesis is None:
            thesis = fixtures.build_fixture_thesis(
                company_name=company_name,
                ticker=ticker,
                benchmark=benchmark,
                horizon=horizon,
                reports=reports,
                evidence=evidence,
                quarantined_count=quarantined_count,
            )
        validated = validator.validate_all(thesis.supporting_claims)
        rejected = len(validated) - sum(
            claim.validation_status == ValidationStatus.SUPPORTED for claim in validated
        )
        if rejected:
            outcome.warnings.append(f"Judge: {rejected} unsupported claim(s) omitted.")
        thesis.supporting_claims = [
            claim for claim in validated
            if claim.validation_status == ValidationStatus.SUPPORTED
        ]
        kept_disagreements, dis_reasons = validator.validate_text_items(
            thesis.key_disagreements, allowed_numbers=allowed_nums, masked_tokens=masked
        )
        if dis_reasons:
            outcome.warnings.append(
                f"Judge: {len(dis_reasons)} disagreement(s) omitted ({dis_reasons[0]})."
            )
            thesis.key_disagreements = kept_disagreements
        for field_name, fallback in (
            (
                "summary",
                "Summary withheld because the draft contained unverified numerical claims or contradictions; "
                "refer to the verified supporting claims below.",
            ),
            (
                "beginner_explanation",
                "Explanation withheld because the draft contained unverified numerical claims or contradictions; "
                "refer to the verified supporting claims and statistical forecast instead.",
            ),
            (
                "outlook",
                "Withheld: judge outlook contained unverified numerical claims or contradictions.",
            ),
        ):
            field_reason = validator.validate_text(
                getattr(thesis, field_name), allowed_numbers=allowed_nums, masked_tokens=masked
            )
            if field_reason:
                outcome.warnings.append(
                    f"Judge {field_name} sanitised ({field_reason})."
                )
                setattr(thesis, field_name, fallback)
        if any(report.mode == Mode.FIXTURE for report in reports) or any(
            rebuttal.mode == Mode.FIXTURE for rebuttal in outcome.rebuttals
        ) or thesis.mode == Mode.FIXTURE:
            outcome.mode = Mode.FIXTURE
        outcome.thesis = thesis
        outcome.llm_requests = self._request_count
        outcome.estimated_tokens = self._estimated_tokens
        return outcome

    async def _analyst(
        self,
        role: AgentRole,
        *,
        company_name: str,
        ticker: str,
        benchmark: str,
        horizon: int,
        evidence_block: str,
    ) -> AgentReport:
        assert self._llm is not None
        payload = await asyncio.wait_for(self._complete_json(
            prompts.analyst_system_prompt(role),
            prompts.analyst_user_prompt(
                company_name=company_name,
                ticker=ticker,
                benchmark=benchmark,
                horizon=horizon,
                evidence_block=evidence_block,
            ),
        ), timeout=self._settings.llm_timeout_seconds)
        return AgentReport(
            role=role,
            claims=_parse_claims(payload.get("claims")),
            arguments=_as_str_list(payload.get("arguments")),
            counterarguments=_as_str_list(payload.get("counterarguments"), 4),
            uncertainty=_as_str(payload.get("uncertainty"), 1200) or "not stated",
            proposed_outlook=_as_str(payload.get("proposed_outlook"), 600) or "not stated",
            mode=Mode.LIVE,
            model_name=self._llm.name,
        )

    async def _rebuttal(
        self, role: AgentRole, opponent_report: AgentReport, evidence_block: str
    ) -> Rebuttal:
        assert self._llm is not None
        payload = await asyncio.wait_for(self._complete_json(
            prompts.rebuttal_system_prompt(role),
            prompts.rebuttal_user_prompt(
                opponent=opponent_report.role,
                opponent_report=opponent_report,
                evidence_block=evidence_block,
            ),
        ), timeout=self._settings.llm_timeout_seconds)
        return Rebuttal(
            role=role,
            responds_to=opponent_report.role,
            points=_as_str_list(payload.get("points"), 4),
            concessions=_as_str_list(payload.get("concessions"), 3),
            mode=Mode.LIVE,
        )

    async def _judge(
        self,
        *,
        company_name: str,
        ticker: str,
        benchmark: str,
        horizon: int,
        reports: list[AgentReport],
        rebuttals: list[Rebuttal],
        evidence_block: str,
        quarantine_note: str,
    ) -> Thesis:
        assert self._llm is not None
        rebuttal_lines = [
            f"{r.role.value} to {r.responds_to.value}: {point}"
            for r in rebuttals
            for point in r.points
        ]
        payload = await asyncio.wait_for(self._complete_json(
            prompts.JUDGE_SYSTEM_PROMPT,
            prompts.judge_user_prompt(
                company_name=company_name,
                ticker=ticker,
                benchmark=benchmark,
                horizon=horizon,
                reports=reports,
                rebuttal_lines=rebuttal_lines,
                evidence_block=evidence_block,
                quarantine_note=quarantine_note,
            ),
        ), timeout=self._settings.llm_timeout_seconds)
        return Thesis(
            summary=_as_str(payload.get("summary"), 2000) or "not stated",
            beginner_explanation=_as_str(payload.get("beginner_explanation"), 1500)
            or "not stated",
            key_disagreements=_as_str_list(payload.get("key_disagreements")),
            uncertainty=_as_str(payload.get("uncertainty"), 1200) or "not stated",
            supporting_claims=_parse_claims(payload.get("supporting_claims")),
            outlook=_as_str(payload.get("outlook"), 600) or "not stated",
            mode=Mode.LIVE,
            model_name=self._llm.name,
        )
