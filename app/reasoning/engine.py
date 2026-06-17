"""The reasoning engine: retrieve grounded chunks, then make Gemini answer
strictly inside them, returning JSON that satisfies the Pydantic contract.

Flow (same for both endpoints):
    query -> retrieve() -> format context -> Gemini (response_schema=...) ->
    validate against the schema -> on failure, re-prompt once with the error ->
    on repeated failure, safe fallback (insufficient_context).

The single Gemini call lives in `_generate`, which tests monkeypatch so the
suite runs offline with no API key.
"""
from typing import Type, TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.reasoning.prompt import (
    SYSTEM_PROMPT,
    build_analyze_prompt,
    build_ask_prompt,
    format_context,
)
from app.reasoning.schemas import AnalyzeResult, AskAnswer, Encounter
from app.retrieval import governing_guideline, retrieve

T = TypeVar("T", bound=BaseModel)

_client: genai.Client | None = None


def _get_client() -> genai.Client:
    global _client
    if _client is None:
        if not settings.gemini_api_key:
            raise RuntimeError(
                "GEMINI_API_KEY is not set. Get a free key at "
                "https://aistudio.google.com/apikey and add it to .env"
            )
        _client = genai.Client(api_key=settings.gemini_api_key)
    return _client


def _generate(system_instruction: str, user_content: str, schema: Type[BaseModel]) -> str:
    """The one place that calls Gemini. Returns the model's JSON text.

    Tests monkeypatch this function, so nothing below it ever needs a live key.
    """
    resp = _get_client().models.generate_content(
        model=settings.gemini_model,
        contents=user_content,
        config=types.GenerateContentConfig(
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0,
        ),
    )
    return resp.text


def _complete(system: str, user: str, schema: Type[T]) -> T:
    """Generate + validate, with a single corrective retry on a schema violation."""
    text = _generate(system, user, schema)
    try:
        return schema.model_validate_json(text)
    except ValidationError as e:
        retry = (
            f"{user}\n\nYOUR PREVIOUS JSON WAS REJECTED:\n{e}\n"
            f"Return corrected JSON that obeys every rule (<=4 sentences; include a "
            f"citation unless insufficient_context is true)."
        )
        text = _generate(system, retry, schema)
        return schema.model_validate_json(text)  # raises if still invalid -> caller falls back


# --------------------------------------------------------------------------- #
# /ask — free-form clinical question
# --------------------------------------------------------------------------- #
def answer_question(question: str) -> AskAnswer:
    chunks = retrieve(question)
    if not chunks:
        return AskAnswer(
            answer="The provided guidelines do not contain information to answer this "
                   "question.",
            citations=[],
            insufficient_context=True,
        )
    context = format_context(chunks, governing_guideline(question))
    user = build_ask_prompt(question, context)
    try:
        return _complete(SYSTEM_PROMPT, user, AskAnswer)
    except (ValidationError, ValueError):
        return AskAnswer(
            answer="A reliable, grounded answer could not be produced from the "
                   "available guidelines.",
            citations=[],
            insufficient_context=True,
        )


# --------------------------------------------------------------------------- #
# /analyze — does the documentation support the billed code?
# --------------------------------------------------------------------------- #
def _analyze_query(enc: Encounter) -> str:
    """Build a retrieval query targeting the billed code's documentation rules.

    The billed code is included verbatim so supersession (Rule 5) triggers for
    99202-99215.
    """
    parts = [
        enc.billed_code,
        "documentation requirements",
        "medical decision making",
        enc.visit_type,
        enc.chief_complaint,
        " ".join(enc.diagnoses),
    ]
    return " ".join(p for p in parts if p).strip()


def analyze_encounter(enc: Encounter) -> AnalyzeResult:
    query = _analyze_query(enc)
    chunks = retrieve(query)
    if not chunks:
        return AnalyzeResult(
            supports_code=False,
            denial_risk="high",
            documentation_gaps=["No governing guideline content was found for this code."],
            rationale="The provided guidelines do not define documentation requirements "
                      "for the billed code, so support cannot be confirmed.",
            citations=[],
            insufficient_context=True,
        )
    context = format_context(chunks, governing_guideline(query))
    user = build_analyze_prompt(enc, context)
    try:
        return _complete(SYSTEM_PROMPT, user, AnalyzeResult)
    except (ValidationError, ValueError):
        return AnalyzeResult(
            supports_code=False,
            denial_risk="high",
            documentation_gaps=["Analysis could not be validated against the guidelines."],
            rationale="A reliable, grounded verdict could not be produced from the "
                      "available guidelines.",
            citations=[],
            insufficient_context=True,
        )
