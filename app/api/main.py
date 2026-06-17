"""REST API for the Medical Necessity Assistant.

    GET  /         minimal web UI (app/web/index.html)
    POST /ask      free-form clinical question     -> AskAnswer
    POST /analyze  patient encounter               -> AnalyzeResult
    GET  /health   liveness + corpus size

Run:  uvicorn app.api.main:app --reload
"""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.db import get_conn
from app.reasoning.engine import analyze_encounter, answer_question
from app.reasoning.schemas import AnalyzeResult, AskAnswer, Encounter

app = FastAPI(
    title="Medical Necessity Assistant",
    version="1.0.0",
    description="Determines whether encounter documentation supports a billed CPT "
                "code, grounded in clinical guidelines with exact citations.",
)

_UI_FILE = Path(__file__).resolve().parent.parent / "web" / "index.html"


class AskRequest(BaseModel):
    question: str = Field(..., min_length=1, examples=[
        "For an established patient office visit billed as 99214, is a stable "
        "chronic illness enough to support the level of medical decision making?"
    ])


@app.get("/", response_class=HTMLResponse)
def home() -> str:
    """Serve the web UI (falls back to a hint if the file is missing)."""
    if _UI_FILE.exists():
        return _UI_FILE.read_text(encoding="utf-8")
    return "<h1>Medical Necessity Assistant</h1><p>See <a href='/docs'>/docs</a>.</p>"


@app.get("/health")
def health() -> dict:
    """Liveness check; also reports how many guideline chunks are indexed."""
    try:
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM guideline_chunks")
            n = cur.fetchone()["n"]
        return {"status": "ok", "indexed_chunks": n}
    except Exception as e:  # DB down / not ingested yet
        return {"status": "degraded", "detail": str(e)}


@app.post("/ask", response_model=AskAnswer)
def ask(req: AskRequest) -> AskAnswer:
    try:
        return answer_question(req.question)
    except RuntimeError as e:  # e.g. missing GEMINI_API_KEY
        raise HTTPException(status_code=503, detail=str(e))


@app.post("/analyze", response_model=AnalyzeResult)
def analyze(encounter: Encounter) -> AnalyzeResult:
    try:
        return analyze_encounter(encounter)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
