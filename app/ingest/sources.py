"""Registry of source documents.

`key`   -> stable machine identifier stored on every chunk (used by the
           supersession layer to know which document a chunk came from).
`title` -> human-readable name, copied verbatim into citations (Rule 2).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Source:
    key: str
    title: str
    filename: str
    kind: str  # "pdf" | "doc"


SOURCES = [
    Source("CMS_1997", "1997 CMS E/M Documentation Guidelines",
           "97 Doc guidelines.pdf", "pdf"),
    Source("AMA_2021", "AMA 2021 E/M Office/Outpatient Code Changes",
           "AMA Guidelines.pdf", "pdf"),
    Source("JAWDA_CODING_REVIEW", "Clinical Coding Process Review (JAWDA)",
           "clinical_coding_process_review.pdf", "pdf"),
    Source("HAAD_MANUAL", "HAAD Coding Manual (Abu Dhabi)",
           "CodingManual.doc", "doc"),
    # NOTE: "JAWDA Data Certification 2026 Part IX" is named in the assignment
    # but was not provided. Add it here once available and re-run ingest.
]
