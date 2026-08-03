from app.services.hallucination import HallucinationDetector
from app.services.query_intelligence import QueryIntelligenceService


def test_hallucination_detector_flags_empty_chunks() -> None:
    detector = HallucinationDetector()
    report = detector.check_answer("What is security policy?", "Security policy mandates MFA.", [])
    assert report.is_hallucination is True
    assert report.severity == "high"


def test_hallucination_detector_verifies_grounded_answer() -> None:
    detector = HallucinationDetector()
    chunks = [
        {"content": "Security policy mandates multi-factor authentication (MFA) for all users."}
    ]
    citations = [{"chunk_id": "chunk-1"}]
    report = detector.check_answer(
        "What is security policy?",
        "Security policy mandates multi-factor authentication (MFA) for all users.",
        chunks,
        citations,
    )
    assert report.is_hallucination is False
    assert report.severity == "none"


def test_query_intelligence_expands_and_rewrites() -> None:
    service = QueryIntelligenceService()
    res = service.process("What is the security policy?")
    assert res.original_query == "What is the security policy?"
    assert res.intent == "informational"
    assert "guidelines" in res.expanded_terms
