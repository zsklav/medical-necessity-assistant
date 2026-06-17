"""Integration: real Postgres + ingested corpus. Skipped if the DB isn't ready.

This is the end-to-end proof of the supersession fix: on a 99214 / MDM query,
AMA_2021 must outrank the superseded CMS_1997.
"""
import pytest

from app.retrieval import retrieve


def _corpus_ready() -> bool:
    try:
        from app.db import get_conn
        with get_conn() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) AS n FROM guideline_chunks")
            return cur.fetchone()["n"] > 0
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _corpus_ready(), reason="Postgres not ready or corpus not ingested")


def test_retrieve_returns_cited_chunks():
    chunks = retrieve("stable chronic illness")
    assert chunks
    assert all(c.source_title for c in chunks)  # Rule 2: every chunk is citable


def test_supersession_prefers_ama_for_99214():
    chunks = retrieve(
        "for 99214 is a stable chronic illness enough for the MDM level of an "
        "established office visit?")
    sources = [c.source for c in chunks]
    assert "AMA_2021" in sources
    if "CMS_1997" in sources:
        assert sources.index("AMA_2021") < sources.index("CMS_1997")
