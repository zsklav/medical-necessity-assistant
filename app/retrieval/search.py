"""Lexical retrieval over the guideline corpus using Postgres-native full-text
search (tsvector + GIN + ts_rank_cd).

Why lexical, not embeddings? This domain turns on *exact* tokens — code numbers
like "99214", "MDM", "HPI". Full-text search matches those precisely, needs no
embedding key or vector store to keep in sync, and ships entirely inside the
Postgres we already run. The trade-off (no semantic paraphrase matching) is
acceptable here and called out in the README.
"""
import re
from dataclasses import dataclass
from typing import Optional

from app.config import settings
from app.db import get_conn


@dataclass
class Chunk:
    source: str          # machine key, e.g. AMA_2021
    source_title: str    # human title, used verbatim in citations (Rule 2)
    page: Optional[int]
    section: Optional[str]
    content: str
    rank: float          # raw ts_rank_cd score from full-text search
    score: float = 0.0   # final score after supersession re-ranking


# Query strategy: OR the query's terms, then rank by ts_rank_cd.
#
# websearch_to_tsquery ANDs every word, so a full-sentence question
# ("for 99214 is a stable chronic illness enough ...") demands ALL tokens in one
# chunk and matches nothing. ORing the terms recalls every chunk sharing any
# term; ts_rank_cd then floats the chunks that match the MOST terms, most
# densely, to the top. Recall from OR, precision from the ranker. We over-fetch
# (candidate_k) and let the supersession layer re-rank before trimming.
#
# English stopwords are stripped by to_tsquery's 'english' config automatically.
_TOKEN_RE = re.compile(r"[a-z0-9]+")

_SQL = """
    SELECT source, source_title, page, section, content,
           ts_rank_cd(tsv, q) AS rank
    FROM guideline_chunks, to_tsquery('english', %s) AS q
    WHERE tsv @@ q
    ORDER BY rank DESC
    LIMIT %s
"""


def _or_tsquery(query: str) -> str:
    """Turn free text into an OR tsquery: 'is 99214 stable?' -> '99214 | stable'.

    Keep alphanumeric tokens of length >= 3 (covers CPT codes like '99214' and
    meaningful words; drops noise like 'is'/'a'/'of'). Deduplicate, preserve order.
    """
    seen: dict[str, None] = {}
    for tok in _TOKEN_RE.findall(query.lower()):
        if len(tok) >= 3:
            seen.setdefault(tok, None)
    return " | ".join(seen)


def fts_candidates(query: str, limit: Optional[int] = None) -> list[Chunk]:
    """Return up to `limit` chunks matching `query`, best full-text rank first."""
    limit = limit or settings.retrieval_candidate_k
    tsq = _or_tsquery(query)
    if not tsq:  # query was all stopwords / punctuation
        return []
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute(_SQL, (tsq, limit))
        rows = cur.fetchall()
    return [
        Chunk(
            source=r["source"],
            source_title=r["source_title"],
            page=r["page"],
            section=r["section"],
            content=r["content"],
            rank=float(r["rank"]),
        )
        for r in rows
    ]
