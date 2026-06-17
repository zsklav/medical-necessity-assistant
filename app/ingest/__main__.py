"""Ingest pipeline: load each source doc -> chunk -> insert into Postgres.

Run with:  python -m app.ingest
Idempotent: truncates and rebuilds the table each run.
"""
from pathlib import Path

from app.db import get_conn
from app.ingest.chunker import iter_chunks
from app.ingest.loaders import load_doc_pages, load_pdf_pages
from app.ingest.sources import SOURCES

RAW_DIR = Path(__file__).resolve().parents[2] / "data" / "raw"


def main():
    with get_conn() as conn, conn.cursor() as cur:
        cur.execute("TRUNCATE guideline_chunks RESTART IDENTITY")
        total = 0
        for src in SOURCES:
            path = RAW_DIR / src.filename
            if not path.exists():
                print(f"SKIP {src.key}: {path} not found")
                continue
            pages = load_pdf_pages(path) if src.kind == "pdf" else load_doc_pages(path)
            n = 0
            for i, ch in enumerate(iter_chunks(pages)):
                cur.execute(
                    "INSERT INTO guideline_chunks "
                    "(source, source_title, page, section, chunk_index, content) "
                    "VALUES (%s, %s, %s, %s, %s, %s)",
                    (src.key, src.title, ch["page"], ch["section"], i, ch["content"]),
                )
                n += 1
            print(f"{src.key:22} {n:4} chunks")
            total += n
        conn.commit()
        print(f"{'TOTAL':22} {total:4} chunks")


if __name__ == "__main__":
    main()
