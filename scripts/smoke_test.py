"""End-to-end smoke test against the LIVE Gemini API.

Needs GEMINI_API_KEY in .env and the corpus ingested. Run:

    python -m scripts.smoke_test

Prints a real /ask answer and a real /analyze verdict as JSON.
"""
import json

from app.reasoning.engine import analyze_encounter, answer_question
from app.reasoning.schemas import Documentation, Encounter


def _show(title, model):
    print(f"\n{'=' * 70}\n{title}\n{'=' * 70}")
    print(json.dumps(model.model_dump(), indent=2))


def main():
    _show(
        "ASK: is one stable chronic illness enough for 99214?",
        answer_question(
            "For an established patient office visit billed 99214, is one stable "
            "chronic illness enough to support the medical decision making level?"
        ),
    )

    encounter = Encounter(
        visit_type="office visit, established patient",
        chief_complaint="hypertension follow-up",
        diagnoses=["I10 essential hypertension"],
        procedures=[],
        documentation=Documentation(
            HPI="Stable, no new symptoms, BP controlled on current medication.",
            exam="BP 128/80, otherwise unremarkable.",
            assessment="Hypertension, stable. Continue current medication.",
        ),
        billed_code="99214",
    )
    _show("ANALYZE: 99214 for a stable, unchanged hypertension visit", analyze_encounter(encounter))


if __name__ == "__main__":
    main()
