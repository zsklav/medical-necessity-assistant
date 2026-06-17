"""Retrieval = full-text search candidates, then Rule-5 supersession re-ranking.

    retrieve("is 99214 supported by ...")  ->  top-k Chunks, best first,
    with AMA_2021 correctly preferred over the superseded CMS_1997.
"""
from typing import Optional

from app.config import settings
from app.retrieval.search import Chunk, fts_candidates
from app.retrieval.supersession import (
    apply_supersession,
    governing_guideline,
    is_outpatient_em_topic,
)

__all__ = [
    "Chunk",
    "retrieve",
    "governing_guideline",
    "is_outpatient_em_topic",
]


def retrieve(query: str, top_k: Optional[int] = None) -> list[Chunk]:
    """Return the top_k most relevant guideline chunks for `query`.

    Over-fetch from full-text search, re-rank for supersession, then trim — so
    the final, tight set handed to the model (Rule 3) already reflects Rule 5.
    """
    top_k = top_k or settings.retrieval_top_k
    candidates = fts_candidates(query, settings.retrieval_candidate_k)
    ranked = apply_supersession(query, candidates)
    return ranked[:top_k]
