"""Citation accuracy: fabricated IDs, mismatched passages and invented numbers."""

from __future__ import annotations

import pytest

from app.schemas.common import ClaimKind, SourceType, ValidationStatus, VerificationStatus, content_hash
from app.schemas.evidence import Claim, Evidence, Provenance
from app.services.evidence.validation import ClaimValidator

PASSAGE = (
    "Tata Consultancy Services reported a 20-session return of 8.79% against the "
    "NIFTY 50 return of 3.67%. Annualised volatility was 36.02%."
)
CONTRACT_PASSAGE = (
    "Tata Consultancy Services secured a multi-year cloud modernisation contract "
    "with a European bank."
)


def evidence(passage: str, evidence_id: str = "ev_known") -> Evidence:
    return Evidence(
        id=evidence_id,
        ticker="TCS.NS",
        source_type=SourceType.MARKET_OBSERVATION,
        document_title="TCS price history",
        passage=passage,
        content_hash=content_hash(passage),
        verification_status=VerificationStatus.VERIFIED,
        provenance=Provenance(provider="test"),
    )


@pytest.fixture
def validator() -> ClaimValidator:
    return ClaimValidator([evidence(PASSAGE), evidence(CONTRACT_PASSAGE, "ev_news")])


class TestEvidenceIdentity:
    def test_fabricated_evidence_id_is_rejected(self, validator: ClaimValidator) -> None:
        claim = validator.validate(
            Claim(text="Volatility was 36.02%.", evidence_ids=["ev_doesnotexist"])
        )
        assert claim.validation_status == ValidationStatus.UNKNOWN_EVIDENCE
        assert "ev_doesnotexist" in claim.validation_reason

    def test_mix_of_real_and_fabricated_ids_is_rejected(
        self, validator: ClaimValidator
    ) -> None:
        claim = validator.validate(
            Claim(
                text="Volatility was 36.02%.",
                evidence_ids=["ev_known", "ev_hallucinated"],
            )
        )
        assert claim.validation_status == ValidationStatus.UNKNOWN_EVIDENCE

    def test_factual_claim_with_no_citation_is_rejected(
        self, validator: ClaimValidator
    ) -> None:
        claim = validator.validate(
            Claim(text="The company will beat the index.", evidence_ids=[])
        )
        assert claim.validation_status == ValidationStatus.UNSUPPORTED
        assert "cites no evidence" in claim.validation_reason

    def test_uncited_inference_is_allowed_but_labelled_as_opinion(
        self, validator: ClaimValidator
    ) -> None:
        claim = validator.validate(
            Claim(
                text="Momentum may continue.",
                evidence_ids=[],
                kind=ClaimKind.INFERENCE,
            )
        )
        assert claim.validation_status == ValidationStatus.SUPPORTED
        assert "opinion" in claim.validation_reason


class TestPassageSupport:
    def test_real_id_with_unrelated_passage_is_rejected(
        self, validator: ClaimValidator
    ) -> None:
        """A valid ID pointing at an irrelevant passage must not pass."""
        claim = validator.validate(
            Claim(
                text=(
                    "The chief executive resigned following a governance dispute with "
                    "the audit committee."
                ),
                evidence_ids=["ev_known"],
            )
        )
        assert claim.validation_status == ValidationStatus.UNSUPPORTED
        assert "does not discuss this claim" in claim.validation_reason

    def test_supported_claim_passes(self, validator: ClaimValidator) -> None:
        claim = validator.validate(
            Claim(
                text="Annualised volatility was 36.02%.",
                evidence_ids=["ev_known"],
            )
        )
        assert claim.validation_status == ValidationStatus.SUPPORTED

    def test_claim_citing_the_right_document_passes(
        self, validator: ClaimValidator
    ) -> None:
        claim = validator.validate(
            Claim(
                text="Tata Consultancy Services secured a cloud modernisation contract.",
                evidence_ids=["ev_news"],
            )
        )
        assert claim.validation_status == ValidationStatus.SUPPORTED


class TestNumericSupport:
    def test_invented_number_is_rejected(self, validator: ClaimValidator) -> None:
        claim = validator.validate(
            Claim(
                text="The 20-session return was 42.5% against the NIFTY 50.",
                evidence_ids=["ev_known"],
            )
        )
        assert claim.validation_status == ValidationStatus.NUMERIC_MISMATCH
        assert "42.5" in claim.validation_reason

    def test_numbers_present_in_the_passage_are_accepted(
        self, validator: ClaimValidator
    ) -> None:
        claim = validator.validate(
            Claim(
                text="The 20-session return was 8.79% against the NIFTY 50 at 3.67%.",
                evidence_ids=["ev_known"],
            )
        )
        assert claim.validation_status == ValidationStatus.SUPPORTED

    def test_percent_and_fraction_forms_are_treated_as_equivalent(self) -> None:
        passage = "The relative return was 0.0512 over the window."
        validator = ClaimValidator([evidence(passage, "ev_frac")])
        claim = validator.validate(
            Claim(
                text="The relative return over the window was 5.12%.",
                evidence_ids=["ev_frac"],
            )
        )
        assert claim.validation_status == ValidationStatus.SUPPORTED

    def test_rounding_within_tolerance_is_accepted(
        self, validator: ClaimValidator
    ) -> None:
        claim = validator.validate(
            Claim(
                text="Annualised volatility was about 36.0%.",
                evidence_ids=["ev_known"],
            )
        )
        assert claim.validation_status == ValidationStatus.SUPPORTED
