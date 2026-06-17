-- guideline_chunks is the system of record for ALL source-document content.
-- Retrieval is powered by Postgres-native full-text search (tsvector + GIN),
-- so there is no separate vector store to run or keep in sync.
--
-- Each row carries the metadata needed to satisfy Rule 2 (cite exact source +
-- location): source key, human-readable title, page, and nearest section heading.

CREATE TABLE IF NOT EXISTS guideline_chunks (
    id            SERIAL PRIMARY KEY,
    source        TEXT NOT NULL,    -- machine key: CMS_1997 | AMA_2021 | JAWDA_CODING_REVIEW | HAAD_MANUAL
    source_title  TEXT NOT NULL,    -- human-readable title, used verbatim in citations
    page          INTEGER,          -- page within the source (NULL when not paginated)
    section       TEXT,             -- nearest heading, used in citations
    chunk_index   INTEGER NOT NULL, -- order of this chunk within its source
    content       TEXT NOT NULL,
    tsv           tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    UNIQUE (source, chunk_index)
);

CREATE INDEX IF NOT EXISTS idx_guideline_chunks_tsv    ON guideline_chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS idx_guideline_chunks_source ON guideline_chunks (source);
