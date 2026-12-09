"""Deterministic fixture analysts, used when no LLM credential is configured.

These are NOT language models and are never presented as such: every report they produce
carries mode="fixture" and the frontend labels it. They exist so the pipeline, citation
validation and shock flow can be exercised and tested without a paid credential. They
read the same verified evidence and cite real evidence IDs, and they never invent numbers:
every figure is formatted from the market observation the evidence passage already states.
"""

from __future__ import annotations

from app.schemas.agents import AgentReport, Rebuttal, Thesis
from app.schemas.common import AgentRole, ClaimKind, Mode, SourceType
from app.schemas.evidence import Claim, Evidence
from app.schemas.research import MarketObservation

FIXTURE_MODEL_NAME = "deterministic-fixture (no LLM credential configured)"


def _pct(value: float | None) -> str:
    return "unavailable" if value is None else f"{value * 100:.2f}%"


def _market_evidence(evidence: list[Evidence]) -> Evidence | None:
    return next(
        (e for e in evidence if e.source_type == SourceType.MARKET_OBSERVATION), None
    )


def _news_evidence(evidence: list[Evidence]) -> list[Evidence]:
    return [e for e in evidence if e.source_type != SourceType.MARKET_OBSERVATION]


def _claim(text: str, ids: list[str], kind: ClaimKind = ClaimKind.FACT) -> Claim:
    return Claim(text=text, evidence_ids=ids, kind=kind)


def build_fixture_report(
    role: AgentRole,
    *,
    company_name: str,
    observation: MarketObservation | None,
    evidence: list[Evidence],
) -> AgentReport:
    market = _market_evidence(evidence)
    news = _news_evidence(evidence)
    market_ids = [market.id] if market else []
    claims: list[Claim] = []
    arguments: list[str] = []
    counterarguments: list[str] = []

    rel = observation.relative_return_20d if observation else None
    vol = observation.volatility_20d_annualised if observation else None

    if role == AgentRole.BULL:
        if market and rel is not None:
            claims.append(
                _claim(
                    f"{observation.ticker} 20-session relative return against "
                    f"{observation.benchmark} is {_pct(rel)}.",
                    market_ids,
                )
            )
            arguments.append(
                "Recent relative performance against the benchmark is the starting point "
                "for a continuation case."
                if rel > 0
                else "Recent underperformance leaves room for mean reversion, though that "
                "is not evidenced here."
            )
        for item in news[:2]:
            claims.append(
                _claim(
                    f"{item.provenance.publisher or 'A trusted publisher'} reported: "
                    f"{item.document_title}",
                    [item.id],
                )
            )
            arguments.append(f"Verified news flow: {item.document_title}")
        counterarguments.append(
            "Headline flow is not a quantified earnings or margin change."
        )
        outlook = (
            f"Constructive on {company_name} over 20 sessions, contingent on the verified "
            "evidence above holding."
        )
        uncertainty = (
            "Fixture analyst: no filings, order-book or valuation data were available, so "
            "this case rests on price history and headlines only."
        )

    elif role == AgentRole.BEAR:
        if market and vol is not None:
            claims.append(
                _claim(
                    f"Annualised 20-session volatility is {_pct(vol)}.",
                    market_ids,
                )
            )
            arguments.append(
                "Realised volatility sets how wide the 20-session outcome distribution is."
            )
        if market and rel is not None and rel < 0:
            claims.append(
                _claim(
                    f"The stock has lagged {observation.benchmark} by {_pct(rel)} over 20 sessions.",
                    market_ids,
                )
            )
            arguments.append("Relative weakness has persisted over the measured window.")
        for item in news[:1]:
            claims.append(
                _claim(
                    f"Coverage to weigh against the bull case: {item.document_title}",
                    [item.id],
                    ClaimKind.INFERENCE,
                )
            )
        arguments.append(
            "Absence of verified negative news is not evidence that none exists; "
            "uncorroborated allegations were quarantined."
        )
        counterarguments.append(
            "None of the quarantined negative items were corroborated, so they cannot "
            "support a bear case either."
        )
        outlook = (
            f"Cautious on {company_name} over 20 sessions given volatility and the thin "
            "verified fundamental record."
        )
        uncertainty = (
            "Fixture analyst: no filings or guidance data were available; downside case is "
            "not quantified."
        )

    else:  # QUANT
        if market and observation:
            claims.append(
                _claim(
                    f"Adjusted close {observation.last_close} {observation.currency} as of "
                    f"session {observation.session_date}.",
                    market_ids,
                )
            )
            claims.append(
                _claim(
                    f"20-session return {_pct(observation.return_20d)} against "
                    f"{observation.benchmark} {_pct(observation.benchmark_return_20d)}.",
                    market_ids,
                )
            )
            claims.append(
                _claim(
                    f"Features derived from {observation.sample_rows} end-of-day rows.",
                    market_ids,
                )
            )
            arguments.append(
                "The measurable question is the historical frequency of 20-session "
                "benchmark outperformance; the forecast engine computes that base rate."
            )
            arguments.append(
                "End-of-day adjusted closes only. These are not real-time quotes."
            )
        counterarguments.append(
            "A single-name historical base rate is a weak prior and ignores regime change."
        )
        outlook = (
            "Defer to the measured base rate; narrative evidence does not change a "
            "quantitative estimate on its own."
        )
        uncertainty = (
            "Fixture analyst: sample size and look-ahead controls are reported by the "
            "forecast engine, not estimated here."
        )

    if not claims:
        uncertainty = "No verified evidence was available, so no claims were made."
        outlook = "No view: insufficient verified evidence."

    return AgentReport(
        role=role,
        claims=claims,
        arguments=arguments,
        counterarguments=counterarguments,
        uncertainty=uncertainty,
        proposed_outlook=outlook,
        mode=Mode.FIXTURE,
        model_name=FIXTURE_MODEL_NAME,
    )


def build_fixture_rebuttal(role: AgentRole, opponent: AgentRole) -> Rebuttal:
    return Rebuttal(
        role=role,
        responds_to=opponent,
        points=[
            f"The {opponent.value} case relies on evidence that is also consistent with "
            f"the {role.value} reading; the overlap is not resolved by the available data.",
            "No cited passage quantifies the forward earnings effect either way.",
        ],
        concessions=[
            f"The {opponent.value} analyst is right that the verified record is thin."
        ],
        mode=Mode.FIXTURE,
    )


def build_fixture_thesis(
    *,
    company_name: str,
    ticker: str,
    benchmark: str,
    horizon: int,
    reports: list[AgentReport],
    evidence: list[Evidence],
    quarantined_count: int,
) -> Thesis:
    market = _market_evidence(evidence)
    news_count = len(_news_evidence(evidence))
    supporting = [
        c
        for report in reports
        for c in report.claims
        if c.kind == ClaimKind.FACT
    ][:4]
    quarantine_line = (
        f" {quarantined_count} input(s) were excluded as unverified or malicious and did "
        "not inform this thesis."
        if quarantined_count
        else " No inputs were quarantined in this run."
    )
    return Thesis(
        summary=(
            f"Bull, Bear and Quant analysts reviewed {news_count} verified news item(s) and "
            f"the end-of-day price record for {company_name} ({ticker}). They agree the "
            f"verified fundamental record is thin and disagree mainly on how to read recent "
            f"relative performance and volatility. The forecast below is a statistical base "
            f"rate over {horizon} sessions against {benchmark}, not a view expressed by these "
            f"analysts.{quarantine_line}"
        ),
        beginner_explanation=(
            f"We read the recent price history for {company_name} and the news we could "
            f"check against a named publisher. We threw out anything we could not verify. "
            f"Three analysts argued the case from different angles, then we measured how "
            f"often this stock has beaten the {benchmark} over a {horizon}-day window in the "
            f"past. That measured frequency is the probability shown. It is a historical "
            f"pattern, not a prediction anyone can guarantee, and this is study material "
            f"rather than advice about what to buy."
        ),
        key_disagreements=[
            "Bull reads recent relative performance as continuation; Bear reads realised "
            "volatility as the dominant signal.",
            "Quant declines to let headline flow move a quantitative estimate.",
        ],
        uncertainty=(
            "No filings, guidance or valuation data were ingested in this run. "
            "Headline-level news only. Fixture analysts were used because no LLM "
            "credential is configured."
        ),
        supporting_claims=supporting,
        outlook=(
            f"Balanced: the verified evidence supports neither a strong positive nor a "
            f"strong negative view on {company_name} over {horizon} sessions."
        ),
        mode=Mode.FIXTURE,
        model_name=FIXTURE_MODEL_NAME,
    )
