"""The schema turns Rules 2, 4, 6 into hard validation."""
import pytest
from pydantic import ValidationError

from app.reasoning.schemas import AnalyzeResult, AskAnswer, Citation


def _cit() -> Citation:
    return Citation(source_title="AMA 2021 E/M Office/Outpatient Code Changes",
                    page=5, section="MDM", supporting_quote="stable chronic illness")


def test_rule4_rejects_more_than_four_sentences():
    with pytest.raises(ValidationError):
        AskAnswer(answer="One. Two. Three. Four. Five.", citations=[_cit()])


def test_rule4_allows_four_sentences():
    a = AskAnswer(answer="One. Two. Three. Four.", citations=[_cit()])
    assert a.insufficient_context is False


def test_rule2_citation_required_when_answered():
    with pytest.raises(ValidationError):
        AskAnswer(answer="Yes, it is supported.", citations=[])


def test_rule6_insufficient_context_allows_no_citations():
    a = AskAnswer(answer="The guidelines do not address this.", citations=[],
                  insufficient_context=True)
    assert a.citations == []


def test_analyze_requires_citation_when_grounded():
    with pytest.raises(ValidationError):
        AnalyzeResult(supports_code=True, denial_risk="low",
                      rationale="Documentation supports it.", citations=[])
