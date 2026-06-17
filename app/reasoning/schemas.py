"""Structured contracts — where the 6 answer-quality rules become STRUCTURE.

The reasoning layer forces Gemini to return JSON matching these models
(`response_schema=...`). So an answer physically cannot omit its citation or run
past the length cap without failing validation — and on failure we re-prompt the
model with the exact error. That's the design: don't *hope* the model obeys the
rules — make the output shape enforce them.

Rule map (these are the assignment's 6 non-negotiables):
  R2  cite exact source + location ........ Citation model + "citations required" validator
  R4  <= 4 sentences, structured .......... _cap_sentences validator on every prose field
  R6  say so when docs lack the answer .... insufficient_context flag (and only then may
                                            citations be empty)
  R5  AMA-2021 supersedes CMS-1997 ........ governing_guideline field makes the choice visible
                                            (the *decision* is made in app/retrieval/supersession.py)
"""
import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

MAX_SENTENCES = 4  # Rule 4

# Machine keys for the four guideline documents (must match app/ingest/sources.py).
GuidelineKey = Literal["AMA_2021", "CMS_1997", "JAWDA_CODING_REVIEW", "HAAD_MANUAL"]


def _count_sentences(text: str) -> int:
    """Count sentences by splitting on terminal punctuation followed by space/end."""
    parts = [s for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]
    return len(parts)


def _cap_sentences(value: str) -> str:
    """Reusable Rule-4 guard: reject prose longer than MAX_SENTENCES sentences."""
    n = _count_sentences(value)
    if n > MAX_SENTENCES:
        raise ValueError(f"text has {n} sentences; max {MAX_SENTENCES} (Rule 4)")
    return value


# --------------------------------------------------------------------------- #
# Citation — Rule 2: every claim must point back to an exact source + location.
# --------------------------------------------------------------------------- #
class Citation(BaseModel):
    source_title: str = Field(
        ..., description="Exact document title, copied verbatim, e.g. "
                         "'AMA 2021 E/M Office/Outpatient Code Changes'."
    )
    page: Optional[int] = Field(
        None, description="Page number within the source. Null if the source is "
                          "not paginated (e.g. the legacy HAAD .doc)."
    )
    section: Optional[str] = Field(
        None, description="Nearest section heading, if known."
    )
    supporting_quote: str = Field(
        ..., description="The exact sentence(s) from the retrieved guideline text "
                         "that justify the claim. Must be copied, not paraphrased."
    )


# --------------------------------------------------------------------------- #
# AskAnswer — response for the free-form /ask endpoint.
# --------------------------------------------------------------------------- #
class AskAnswer(BaseModel):
    answer: str = Field(
        ..., description="Direct answer to the question, <= 4 sentences. Answer ONLY "
                         "what was asked (Rule 1). If the guidelines don't contain it, "
                         "set insufficient_context=true and say so here (Rule 6)."
    )
    citations: list[Citation] = Field(
        default_factory=list,
        description="Sources backing the answer. Required (>=1) whenever the question "
                    "was actually answered; may be empty only when insufficient_context."
    )
    insufficient_context: bool = Field(
        False, description="True when the retrieved guidelines do not contain enough "
                           "information to answer. Never invent rules or thresholds (Rule 6)."
    )
    governing_guideline: Optional[GuidelineKey] = Field(
        None, description="Which guideline governs the answer. For office/outpatient "
                          "codes 99202-99215 this MUST be AMA_2021, never CMS_1997 (Rule 5)."
    )

    _cap = field_validator("answer")(_cap_sentences)

    @model_validator(mode="after")
    def _citation_required_when_answered(self) -> "AskAnswer":
        # Rule 2 made structural: if we claim to have answered, a citation must exist.
        if not self.insufficient_context and not self.citations:
            raise ValueError("answered without a citation (Rule 2): provide >=1 citation "
                             "or set insufficient_context=true")
        return self


# --------------------------------------------------------------------------- #
# AnalyzeResult — response for the /analyze endpoint (the core deliverable):
# does the documentation support the billed CPT code, what's missing, and how
# likely is a denial?
# --------------------------------------------------------------------------- #
class AnalyzeResult(BaseModel):
    supports_code: bool = Field(
        ..., description="Does the documentation support the billed CPT code per the "
                         "governing guideline?"
    )
    denial_risk: Literal["low", "medium", "high"] = Field(
        ..., description="Overall risk that this claim is denied for insufficient "
                         "documentation."
    )
    documentation_gaps: list[str] = Field(
        default_factory=list,
        description="Specific missing/insufficient documentation elements. Each item is "
                    "one short, concrete gap. Empty list if none."
    )
    rationale: str = Field(
        ..., description="Why this verdict, grounded in the cited guidelines. <= 4 sentences."
    )
    citations: list[Citation] = Field(
        default_factory=list,
        description="Guideline passages that justify the verdict. Required unless "
                    "insufficient_context."
    )
    insufficient_context: bool = Field(
        False, description="True when the guidelines don't define the requirements for "
                           "this code; do not guess thresholds (Rule 6)."
    )
    governing_guideline: Optional[GuidelineKey] = Field(
        None, description="Governing guideline for the billed code (AMA_2021 for "
                          "99202-99215, per Rule 5)."
    )

    _cap = field_validator("rationale")(_cap_sentences)

    @model_validator(mode="after")
    def _citation_required_when_grounded(self) -> "AnalyzeResult":
        if not self.insufficient_context and not self.citations:
            raise ValueError("verdict without a citation (Rule 2): provide >=1 citation "
                             "or set insufficient_context=true")
        return self


# --------------------------------------------------------------------------- #
# Encounter — the /analyze REQUEST body (input shape from the assignment).
# --------------------------------------------------------------------------- #
class Documentation(BaseModel):
    HPI: str = ""        # history of present illness
    exam: str = ""
    assessment: str = ""


class Encounter(BaseModel):
    visit_type: str = Field(..., description="e.g. 'office visit, established patient'")
    chief_complaint: str
    diagnoses: list[str] = Field(default_factory=list)
    procedures: list[str] = Field(default_factory=list)
    documentation: Documentation
    billed_code: str = Field(..., description="The CPT code billed, e.g. '99214'")
