"""Rule 5 routing — pure logic, no DB or model needed."""
from app.retrieval.search import Chunk
from app.retrieval.supersession import (
    apply_supersession,
    governing_guideline,
    is_outpatient_em_topic,
)


def _c(source: str, rank: float) -> Chunk:
    return Chunk(source=source, source_title=source, page=1, section=None,
                 content="x", rank=rank)


def test_detects_outpatient_code():
    assert is_outpatient_em_topic("is 99214 supported by the documentation?")


def test_detects_topic_with_context():
    assert is_outpatient_em_topic(
        "how is medical decision making used to select an office visit level?")


def test_ignores_unrelated_query():
    # No office/outpatient E/M code and no topic+context combination.
    assert not is_outpatient_em_topic("what are the HAAD radiology coding rules?")


def test_governing_guideline():
    assert governing_guideline("99214 office visit") == "AMA_2021"
    assert governing_guideline("general radiology coding question") is None


def test_ama_reranked_above_cms_on_superseded_topic():
    # CMS has the higher raw FTS rank — supersession must still bury it.
    chunks = [_c("CMS_1997", 0.9), _c("AMA_2021", 0.1), _c("HAAD_MANUAL", 0.5)]
    ranked = apply_supersession("for 99214, is a stable chronic illness enough?", chunks)
    assert ranked[0].source == "AMA_2021"
    assert ranked[-1].source == "CMS_1997"


def test_fts_order_preserved_when_not_superseded():
    chunks = [_c("CMS_1997", 0.9), _c("AMA_2021", 0.1)]
    ranked = apply_supersession("HAAD coding manual rules for radiology", chunks)
    assert ranked[0].source == "CMS_1997"  # higher rank wins; no reweighting
