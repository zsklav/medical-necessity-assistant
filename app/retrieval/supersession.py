"""Rule 5 — deterministic supersession routing.

    "AMA 2021 guidelines SUPERSEDE the 1997 guidelines for office/outpatient
     E/M codes 99202-99215."

We saw this fail live: a raw full-text search for "is hypertension a stable
chronic illness" ranked the *superseded* 1997 Table-of-Risk chunk ABOVE the AMA
2021 definition. Leaving the choice to retrieval score is wrong — so we make it a
deterministic rule, not a hope:

  1. Detect whether the query concerns office/outpatient E/M leveling
     (a 99202-99215 code, or MDM / time-based code selection in that context).
  2. If so, push AMA_2021 chunks to the top and bury CMS_1997 chunks.

This runs in code (testable, explainable) and is ALSO restated in the system
prompt — defense in depth. Documents unrelated to the 1997-vs-2021 conflict
(JAWDA, HAAD) are never reweighted.

INTERVIEW NOTE: supersession is intentionally *narrow*. The 1997 guidelines still
govern plenty (exam documentation, non-office E/M categories), so we only demote
CMS_1997 when the topic is specifically office/outpatient code leveling — not
whenever 1997 happens to appear.
"""
import re

from app.retrieval.search import Chunk

# Office/outpatient E/M codes the AMA 2021 ruleset governs.
_CODE_RE = re.compile(r"\b(9920[2-9]|9921[0-5])\b")

# Topics AMA 2021 specifically redefined for office/outpatient visits.
_TOPIC_TERMS = (
    "medical decision making", "mdm",
    "time-based", "time based", "total time",
    "level of service", "code selection", "leveling",
)
# Context that confirms we're talking about office/outpatient E/M.
_CONTEXT_TERMS = (
    "office", "outpatient", "e/m", "e&m", "evaluation and management",
    "established patient", "new patient",
)

_SUPERSEDED = "CMS_1997"
_GOVERNING = "AMA_2021"
# ts_rank_cd scores are small (typically < 1), so +/-10 cleanly forces ordering.
_BOOST = 10.0
_PENALTY = 10.0


def is_outpatient_em_topic(query: str) -> bool:
    """True when the query is about office/outpatient E/M code leveling (Rule 5)."""
    q = query.lower()
    if _CODE_RE.search(q):
        return True
    has_topic = any(t in q for t in _TOPIC_TERMS)
    has_context = any(c in q for c in _CONTEXT_TERMS)
    return has_topic and has_context


def governing_guideline(query: str) -> str | None:
    """The guideline that governs this query, when supersession applies."""
    return _GOVERNING if is_outpatient_em_topic(query) else None


def apply_supersession(query: str, chunks: list[Chunk]) -> list[Chunk]:
    """Re-rank `chunks` so AMA_2021 wins over CMS_1997 on superseded topics.

    Returns the same chunks, sorted by final score (descending). Each chunk's
    `.score` is set so the decision is inspectable.
    """
    superseded_topic = is_outpatient_em_topic(query)
    for c in chunks:
        c.score = c.rank
        if superseded_topic:
            if c.source == _GOVERNING:
                c.score += _BOOST
            elif c.source == _SUPERSEDED:
                c.score -= _PENALTY
    return sorted(chunks, key=lambda c: c.score, reverse=True)
