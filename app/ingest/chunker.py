"""Turn page text into small, citable chunks.

Strategy: walk the text line by line, carrying the most recent heading as the
chunk's `section`. Headings persist across pages until a new one appears. Chunks
are flushed at ~max_chars and at page boundaries, so each chunk keeps an accurate
page number. Small chunks => precise retrieval and precise citations (Rules 2, 3).
"""


def iter_chunks(pages, max_chars: int = 900):
    section = None
    for page_no, text in pages:
        buf: list[str] = []
        size = 0

        def flush():
            nonlocal buf, size
            content = " ".join(buf).strip()
            buf, size = [], 0
            return content

        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            if _is_heading(line):
                content = flush()
                if content:
                    yield {"page": page_no, "section": section, "content": content}
                section = _normalize_heading(line)
                continue
            buf.append(line)
            size += len(line) + 1
            if size >= max_chars:
                content = flush()
                if content:
                    yield {"page": page_no, "section": section, "content": content}

        content = flush()
        if content:
            yield {"page": page_no, "section": section, "content": content}


def _is_heading(line: str) -> bool:
    """Heuristic: short, mostly-uppercase, non-terminal lines are headings."""
    if not (4 <= len(line) <= 80):
        return False
    if line.endswith((".", ",", ";", ":")):
        return False
    if len(line.split()) > 10:
        return False
    letters = [c for c in line if c.isalpha()]
    if not letters:
        return False
    upper_ratio = sum(c.isupper() for c in letters) / len(letters)
    return upper_ratio > 0.7


def _normalize_heading(line: str) -> str:
    return line.title() if line.isupper() else line
