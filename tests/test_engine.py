"""Engine behaviour with the Gemini call mocked — runs offline, no API key."""
import app.reasoning.engine as engine
from app.reasoning.schemas import AnalyzeResult, AskAnswer, Documentation, Encounter
from app.retrieval.search import Chunk

_GOOD_ASK = (
    '{"answer":"Yes, a stable chronic illness supports it.",'
    '"citations":[{"source_title":"AMA 2021 E/M Office/Outpatient Code Changes",'
    '"page":5,"section":"MDM","supporting_quote":"stable chronic illness"}],'
    '"insufficient_context":false,"governing_guideline":"AMA_2021"}'
)
_BAD_ASK = '{"answer":"a. b. c. d. e.","citations":[],"insufficient_context":false}'

_GOOD_ANALYZE = (
    '{"supports_code":true,"denial_risk":"low","documentation_gaps":[],'
    '"rationale":"The documentation meets the requirement.",'
    '"citations":[{"source_title":"AMA 2021 E/M Office/Outpatient Code Changes",'
    '"page":5,"section":"MDM","supporting_quote":"stable chronic illness"}],'
    '"insufficient_context":false,"governing_guideline":"AMA_2021"}'
)


def _chunk() -> Chunk:
    return Chunk("AMA_2021", "AMA 2021 E/M Office/Outpatient Code Changes",
                 5, "MDM", "stable chronic illness ...", rank=0.5, score=10.5)


def _enc() -> Encounter:
    return Encounter(visit_type="office, established patient",
                     chief_complaint="hypertension follow-up", diagnoses=["I10"],
                     procedures=[], billed_code="99214",
                     documentation=Documentation(HPI="x", exam="y", assessment="z"))


def test_answer_question_parses(monkeypatch):
    monkeypatch.setattr(engine, "retrieve", lambda q, top_k=None: [_chunk()])
    monkeypatch.setattr(engine, "_generate", lambda s, u, sc: _GOOD_ASK)
    out = engine.answer_question("is 99214 supported by a stable chronic illness?")
    assert isinstance(out, AskAnswer)
    assert out.citations[0].page == 5
    assert out.governing_guideline == "AMA_2021"


def test_invalid_output_falls_back_to_insufficient(monkeypatch):
    monkeypatch.setattr(engine, "retrieve", lambda q, top_k=None: [_chunk()])
    monkeypatch.setattr(engine, "_generate", lambda s, u, sc: _BAD_ASK)  # always invalid
    out = engine.answer_question("is 99214 supported?")
    assert out.insufficient_context is True


def test_empty_retrieval_skips_model(monkeypatch):
    monkeypatch.setattr(engine, "retrieve", lambda q, top_k=None: [])

    def boom(*a, **k):
        raise AssertionError("model must not be called when nothing was retrieved")

    monkeypatch.setattr(engine, "_generate", boom)
    out = engine.answer_question("completely unrelated question")
    assert out.insufficient_context is True


def test_analyze_encounter_parses(monkeypatch):
    monkeypatch.setattr(engine, "retrieve", lambda q, top_k=None: [_chunk()])
    monkeypatch.setattr(engine, "_generate", lambda s, u, sc: _GOOD_ANALYZE)
    out = engine.analyze_encounter(_enc())
    assert isinstance(out, AnalyzeResult)
    assert out.supports_code is True
    assert out.denial_risk == "low"
