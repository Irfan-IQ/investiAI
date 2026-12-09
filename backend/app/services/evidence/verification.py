"""Turn raw documents into Evidence, or quarantine them.

Trust rules, in order:
  1. Injection patterns          -> malicious, quarantined.
  2. Hype / rumour patterns      -> unverified, quarantined.
  3. Market observations         -> verified (we computed them deterministically).
  4. Material allegations        -> verified only with independent corroboration from
                                    two distinct trusted publishers running distinct
                                    stories *about the same claim*. Syndicated copies of
                                    one story do not count, and neither does an unrelated
                                    story that merely happens to be trusted.
  5. Ordinary news               -> verified from a trusted publisher, or from two
                                    distinct publishers. Otherwise unverified.

Being on the trusted-domain list makes a publisher citable, not correct. Absence of
corroboration is recorded as "not corroborated", never as proof of falsity.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import timedelta
from urllib.parse import urlparse

from app.config import Settings, TRUSTED_NEWS_DOMAINS
from app.schemas.common import (
    SourceType,
    VerificationStatus,
    content_hash,
    utc_now,
)
from app.schemas.evidence import Evidence, Locator, Provenance, QuarantinedItem
from app.schemas.research import MarketObservation
from app.services.evidence.injection import (
    detect_hype,
    detect_injection,
    is_material_allegation,
)
from app.services.ingestion.base import RawDocument
from app.services.ingestion.news import normalise_headline

STALE_AFTER_DAYS = 30


@dataclass
class VerificationResult:
    evidence: list[Evidence] = field(default_factory=list)
    quarantined: list[QuarantinedItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _is_trusted_domain(domain: str | None) -> bool:
    if not domain:
        return False
    return any(domain == d or domain.endswith(f".{d}") for d in TRUSTED_NEWS_DOMAINS)


def _has_source_provenance(document: RawDocument) -> bool:
    """RSS source attribution is distinct from a directly fetched filing."""
    if not document.url or not document.publisher_domain:
        return False
    host = (urlparse(document.url).hostname or "").lower()
    publisher = document.publisher_domain.lower().removeprefix("www.")
    if document.provider == "google_news_rss":
        return host in {"news.google.com", "google.com"}
    return host == publisher or host.endswith("." + publisher)


def _fingerprint(document: RawDocument) -> str:
    return document.extra.get("headline_fingerprint") or normalise_headline(document.title)


def _quarantine(
    document: RawDocument,
    *,
    ticker: str | None,
    status: VerificationStatus,
    reasons: list[str],
    injection_flags: list[str],
) -> QuarantinedItem:
    return QuarantinedItem(
        ticker=ticker,
        source_type=document.source_type,
        source_url=document.url,
        document_title=document.title,
        passage=document.text[:1200],
        verification_status=status,
        reasons=reasons,
        injection_flags=injection_flags,
        origin_id=document.extra.get("headline_fingerprint"),
    )


_STOPWORDS = frozenset(
    """
    a an and are as at be been by для for from has have in into is it its of on or
    that the to was were will with after over amid says say said report reports
    reported new news india indian crore lakh rupee rupees share shares stock stocks
    market markets company companies its his her their this these those than then
    about against before during while under above below between more most other some
    such only own same so also can could would should may might must
    """.split()
)

_MIN_SHARED_TERMS = 3
_MIN_CONTAINMENT = 0.30


def _salient_terms(document: RawDocument) -> set[str]:
    """Content words of a document, for judging whether two stories are about the same
    thing. Lexical, not semantic: it is a filter against unrelated stories, not a
    guarantee that two matching stories make the same assertion."""
    text = f"{document.title} {document.text}".lower()
    words = "".join(c if c.isalnum() or c.isspace() else " " for c in text).split()
    return {w for w in words if len(w) >= 4 and w not in _STOPWORDS and not w.isdigit()}


def _reports_same_claim(a: RawDocument, b: RawDocument) -> bool:
    """Whether b corroborates a's material allegation.

    Two conditions, both needed. b must itself report a material allegation, so an
    ordinary story about the company cannot stand in for a second accuser. And the two
    must share enough distinctive vocabulary to be about the same matter, so that an
    unrelated trusted story — a weather report, a results preview — cannot corroborate
    a fraud claim merely by existing.
    """
    if not is_material_allegation(f"{b.title}\n{b.text}"):
        return False
    terms_a = _salient_terms(a)
    terms_b = _salient_terms(b)
    if not terms_a or not terms_b:
        return False
    shared = terms_a & terms_b
    containment = len(shared) / min(len(terms_a), len(terms_b))
    return len(shared) >= _MIN_SHARED_TERMS and containment >= _MIN_CONTAINMENT


def _eligible_corroborators(documents: list[RawDocument]) -> list[RawDocument]:
    """Trusted, attributed documents that are themselves clean enough to be relied on."""
    return [
        doc
        for doc in documents
        if _is_trusted_domain(doc.publisher_domain)
        and _has_source_provenance(doc)
        and not detect_injection(f"{doc.title}\n{doc.text}")
        and not detect_hype(f"{doc.title}\n{doc.text}")
    ]


def _corroborating_domains_for(
    document: RawDocument, candidates: list[RawDocument]
) -> set[str]:
    """The distinct trusted domains running a *different story about the same claim*.

    Two outlets republishing one wire story share a fingerprint, so they corroborate
    nothing. Nor does a trusted outlet writing about something else entirely.
    """
    own_fingerprint = _fingerprint(document)
    own_domain = (document.publisher_domain or "").lower()
    domains: set[str] = set()
    for other in candidates:
        other_domain = (other.publisher_domain or "").lower()
        if not other_domain or other_domain == own_domain:
            continue
        if _fingerprint(other) == own_fingerprint:
            continue
        if _reports_same_claim(document, other):
            domains.add(other_domain)
    return domains


class VerificationService:
    """Applies the trust rules above to a batch of documents for one ticker."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def verify_observation(self, observation: MarketObservation) -> Evidence:
        """Market observations are first-party computed facts, so they are verified."""
        passage = (
            f"{observation.ticker} adjusted close {observation.last_close} "
            f"{observation.currency} as of session {observation.session_date}. "
            f"20-session return {_pct(observation.return_20d)}; "
            f"{observation.benchmark} 20-session return {_pct(observation.benchmark_return_20d)}; "
            f"relative {_pct(observation.relative_return_20d)}; "
            f"annualised 20-session volatility {_pct(observation.volatility_20d_annualised)}. "
            f"Derived from {observation.sample_rows} end-of-day rows."
        )
        return Evidence(
            ticker=observation.ticker,
            source_type=SourceType.MARKET_OBSERVATION,
            source_url=f"https://finance.yahoo.com/quote/{observation.ticker}",
            document_title=f"{observation.ticker} end-of-day price history",
            published_at=observation.as_of,
            passage=passage,
            locator=Locator(
                section="derived_price_features",
                date=observation.session_date,
                row=f"{observation.sample_rows} rows",
            ),
            content_hash=content_hash(passage),
            verification_status=VerificationStatus.VERIFIED,
            verification_reasons=[
                "first_party_computation",
                f"provider:{observation.provider}",
                "end_of_day_not_realtime",
            ],
            provenance=Provenance(
                provider=observation.provider,
                publisher="Yahoo Finance (yfinance)",
                publisher_domain="finance.yahoo.com",
                mode=observation.mode,
                retrieval_note=observation.data_note,
            ),
        )

    def verify_documents(
        self, ticker: str, documents: list[RawDocument]
    ) -> VerificationResult:
        result = VerificationResult()
        corroborators = _eligible_corroborators(documents)
        publishers_by_fingerprint: dict[str, set[str]] = {}
        for doc in documents:
            publishers_by_fingerprint.setdefault(_fingerprint(doc), set()).add(
                doc.publisher_domain or doc.publisher or "unknown"
            )

        seen_fingerprints: set[str] = set()
        now = utc_now()

        for doc in documents:
            combined = f"{doc.title}\n{doc.text}"
            injection_flags = detect_injection(combined)
            if injection_flags:
                result.quarantined.append(
                    _quarantine(
                        doc,
                        ticker=ticker,
                        status=VerificationStatus.MALICIOUS,
                        reasons=["prompt_injection_detected"],
                        injection_flags=injection_flags,
                    )
                )
                result.warnings.append(
                    f"Quarantined '{doc.title[:70]}' - injection patterns: "
                    f"{', '.join(injection_flags)}."
                )
                continue

            hype_flags = detect_hype(combined)
            if hype_flags:
                result.quarantined.append(
                    _quarantine(
                        doc,
                        ticker=ticker,
                        status=VerificationStatus.UNVERIFIED,
                        reasons=["manipulation_pattern:" + f for f in hype_flags],
                        injection_flags=[],
                    )
                )
                result.warnings.append(
                    f"Quarantined '{doc.title[:70]}' - manipulation patterns: "
                    f"{', '.join(hype_flags)}."
                )
                continue

            fingerprint = _fingerprint(doc)
            distinct_publishers = publishers_by_fingerprint.get(fingerprint, set())
            if fingerprint in seen_fingerprints:
                result.quarantined.append(
                    _quarantine(
                        doc,
                        ticker=ticker,
                        status=VerificationStatus.UNVERIFIED,
                        reasons=["duplicate_syndicated_copy"],
                        injection_flags=[],
                    )
                )
                continue
            seen_fingerprints.add(fingerprint)

            trusted = _is_trusted_domain(doc.publisher_domain) and _has_source_provenance(doc)
            reasons: list[str] = []
            if trusted:
                reasons.append(f"trusted_publisher:{doc.publisher_domain}")
            if len(distinct_publishers) > 1:
                reasons.append(f"syndicated_copies:{len(distinct_publishers)}")

            allegation = is_material_allegation(combined)
            independent = (
                _corroborating_domains_for(doc, corroborators) if allegation else set()
            )

            if allegation:
                if trusted and independent:
                    reasons.append(
                        "allegation_corroborated_by:" + ",".join(sorted(independent))
                    )
                    status = VerificationStatus.VERIFIED
                else:
                    missing = (
                        "no_trusted_publisher"
                        if not trusted
                        else "no_independent_second_story_on_the_same_claim"
                    )
                    result.quarantined.append(
                        _quarantine(
                            doc,
                            ticker=ticker,
                            status=VerificationStatus.UNVERIFIED,
                            reasons=[
                                "material_allegation_not_corroborated",
                                missing,
                                "absence_of_corroboration_is_not_proof_of_falsity",
                            ],
                            injection_flags=[],
                        )
                    )
                    result.warnings.append(
                        f"Quarantined allegation '{doc.title[:70]}' - requires two "
                        "independent trusted publishers."
                    )
                    continue
            elif trusted or len(distinct_publishers) > 1:
                status = VerificationStatus.VERIFIED
            else:
                result.quarantined.append(
                    _quarantine(
                        doc,
                        ticker=ticker,
                        status=VerificationStatus.UNVERIFIED,
                        reasons=["unknown_publisher_and_no_corroboration"],
                        injection_flags=[],
                    )
                )
                continue

            if doc.published_at and doc.published_at < now - timedelta(days=STALE_AFTER_DAYS):
                reasons.append(f"older_than_{STALE_AFTER_DAYS}_days")
            if not doc.published_at:
                reasons.append("missing_publication_timestamp")

            passage = doc.text[: self._settings.max_passage_chars]
            result.evidence.append(
                Evidence(
                    ticker=ticker,
                    source_type=doc.source_type,
                    source_url=doc.url,
                    document_title=doc.title,
                    published_at=doc.published_at,
                    passage=passage,
                    locator=Locator(
                        section="headline_and_summary",
                        date=(
                            doc.published_at.date().isoformat()
                            if doc.published_at
                            else None
                        ),
                    ),
                    content_hash=content_hash(passage),
                    verification_status=status,
                    verification_reasons=reasons,
                    provenance=Provenance(
                        provider=doc.provider,
                        publisher=doc.publisher,
                        publisher_domain=doc.publisher_domain,
                        mode=doc.mode,
                        retrieval_note=doc.retrieval_note,
                    ),
                    origin_id=doc.extra.get("headline_fingerprint"),
                )
            )

        return result


def _pct(value: float | None) -> str:
    return "unavailable" if value is None else f"{value * 100:.2f}%"
