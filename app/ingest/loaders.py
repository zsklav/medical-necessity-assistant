"""Extract text from source documents as (page_number, text) units.

PDFs keep real page numbers (pypdf). The legacy HAAD .doc is converted to plain
text, which loses page boundaries, so its chunks get page = None.

Extracted text is cleaned (`_clean_text`) before chunking: repeated copyright
footers and PDF glyph-mapping junk leak into every page and would otherwise show
up inside citation quotes (Rule 2). Removing them keeps the quotes verbatim but
clean.
"""
import re
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader

# Repeated AMA page boilerplate (url + phone + page no + copyright line).
_AMA_FOOTER = re.compile(
    r"ama-assn\.org\s*\(312\)\s*464-5000\s*\d*"
    r"|CPT is a registered trademark of the American Medical Association\.?"
    r"|Copyright\s*\d{4}\s*American Medical Association\.?\s*All rights reserved\.?"
)
# Curly punctuation -> ASCII, so quotes copy cleanly into JSON citations.
_PUNCT = {"“": '"', "”": '"', "‘": "'", "’": "'",
          "–": "-", "—": "-", "§": "•"}


def _clean_text(text: str) -> str:
    text = text.replace("êp", "").replace("ê", "")   # mojibake bullet glyphs (AMA PDF font)
    for bad, good in _PUNCT.items():
        text = text.replace(bad, good)
    text = _AMA_FOOTER.sub("", text)
    text = re.sub(r"[ \t]+", " ", text)
    return text


def load_pdf_pages(path):
    reader = PdfReader(str(path))
    for i, page in enumerate(reader.pages, start=1):
        yield i, _clean_text(page.extract_text() or "")


def load_doc_pages(path):
    yield None, _clean_text(_extract_doc(Path(path)))


def _extract_doc(path: Path) -> str:
    # antiword is fast and stdout-based; fall back to headless LibreOffice.
    try:
        return subprocess.run(
            ["antiword", str(path)],
            check=True, capture_output=True, text=True, timeout=180,
        ).stdout
    except Exception:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(
                ["soffice", "--headless", "--convert-to", "txt:Text",
                 "--outdir", tmp, str(path)],
                check=True, capture_output=True, timeout=300,
            )
            return next(Path(tmp).glob("*.txt")).read_text(errors="ignore")
