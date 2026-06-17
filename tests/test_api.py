"""API contract — endpoints wired correctly, with the engine mocked."""
import app.api.main as api
from app.reasoning.schemas import AnalyzeResult, AskAnswer, Citation
from fastapi.testclient import TestClient

client = TestClient(api.app)


def _cit() -> Citation:
    return Citation(source_title="AMA 2021 E/M Office/Outpatient Code Changes",
                    page=5, section="MDM", supporting_quote="stable chronic illness")


def test_health_responds():
    r = client.get("/health")
    assert r.status_code == 200
    assert "status" in r.json()


def test_ask_endpoint(monkeypatch):
    canned = AskAnswer(answer="Yes.", citations=[_cit()],
                       insufficient_context=False, governing_guideline="AMA_2021")
    monkeypatch.setattr(api, "answer_question", lambda q: canned)
    r = client.post("/ask", json={"question": "is 99214 supported?"})
    assert r.status_code == 200
    body = r.json()
    assert body["citations"][0]["page"] == 5
    assert body["governing_guideline"] == "AMA_2021"


def test_analyze_endpoint(monkeypatch):
    canned = AnalyzeResult(supports_code=True, denial_risk="low",
                           documentation_gaps=[], rationale="Supported.",
                           citations=[_cit()], insufficient_context=False)
    monkeypatch.setattr(api, "analyze_encounter", lambda e: canned)
    body = {
        "visit_type": "office, established patient",
        "chief_complaint": "hypertension follow-up",
        "diagnoses": ["I10"], "procedures": [],
        "documentation": {"HPI": "x", "exam": "y", "assessment": "z"},
        "billed_code": "99214",
    }
    r = client.post("/analyze", json=body)
    assert r.status_code == 200
    assert r.json()["supports_code"] is True


def test_analyze_rejects_malformed_body():
    r = client.post("/analyze", json={"billed_code": "99214"})  # missing required fields
    assert r.status_code == 422
