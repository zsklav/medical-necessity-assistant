# Medical Necessity Assistant

A REST service that decides whether a patient encounter's documentation supports
the **billed CPT code**, grounded strictly in clinical guideline documents, with
an **exact citation** for every claim.

It answers three questions about an encounter:
1. Does the documentation support the billed CPT code?
2. What documentation gaps exist?
3. What is the overall denial risk?

---

## How it works (architecture)

```
            ingest (one-time)                     request time
  PDFs/.doc ──► chunk ──► Postgres            question / encounter
  (4 guides)   + page/    guideline_chunks         │
               section    (tsvector + GIN)         ▼
                                            retrieve()  ── full-text search (OR + ts_rank_cd)
                                                 │       ── supersession re-rank (Rule 5)
                                                 ▼
                                          top-k cited chunks
                                                 │
                                                 ▼
                                       Gemini (response_schema)
                                                 │   validate against Pydantic
                                                 ▼   (retry once, else safe fallback)
                                       AskAnswer / AnalyzeResult  ── JSON with citations
```

**Two design decisions do the heavy lifting:**

- **Lexical retrieval (Postgres full-text search), not embeddings.** This domain
  turns on *exact* tokens — `99214`, `MDM`, `HPI`. Full-text search matches those
  precisely, needs no vector store or embedding key, and runs inside the Postgres
  we already use.
- **Structured output as rule-enforcement.** The model is forced to return JSON
  matching a Pydantic schema. So the answer-quality rules become *structural*: a
  citation cannot be omitted, prose cannot exceed 4 sentences, and "I don't know"
  is an explicit flag rather than a hallucinated guess. If validation fails we
  re-prompt once with the exact error, then fall back to `insufficient_context`.

The six answer-quality rules and where each is enforced:

| Rule | Enforced by |
|---|---|
| 1. Answer only what is asked | system prompt |
| 2. Cite exact source + location | `Citation` model + "citation required" validator |
| 3. Retrieve tightly | small `top_k`, OR-recall + `ts_rank_cd` precision |
| 4. ≤ 4 sentences, structured | sentence-count validator on every prose field |
| 5. AMA 2021 supersedes CMS 1997 | `app/retrieval/supersession.py` + system prompt |
| 6. Say so if docs lack the answer | `insufficient_context` flag; never invent |

---

## 1. Setup & run from scratch

**Prerequisites:** Python 3.11+ · Docker or Podman (for Postgres) · a free Gemini
API key from <https://aistudio.google.com/apikey> (no credit card).

```bash
# 1. Python environment
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 2. Start Postgres and create the schema
docker compose up -d                     # podman-compose works too
docker exec -i mna-postgres \
    psql -U postgres -d medical_necessity < sql/schema.sql

# 3. Add the guideline documents (not committed — see note below)
#    Place these four files in data/raw/ :
#      97 Doc guidelines.pdf            (1997 CMS E/M guidelines)
#      AMA Guidelines.pdf               (AMA 2021 E/M changes)
#      clinical_coding_process_review.pdf
#      CodingManual.doc                 (HAAD coding manual)

# 4. Configure secrets
cp .env.example .env
#    edit .env and set GEMINI_API_KEY=...

# 5. Ingest the documents into Postgres (~506 chunks)
python -m app.ingest

# 6. Run the API
uvicorn app.api.main:app --reload
#    Then open http://localhost:8000/  for a minimal web UI (Ask + Analyze),
#    or http://localhost:8000/docs for the interactive API docs.
```

Check it is alive:

```bash
curl localhost:8000/health
# {"status":"ok","indexed_chunks":506}
```

Run the tests (the suite mocks the model, so no API key is needed):

```bash
pytest -q
```

> **Note on the guideline documents.** The source PDFs/.doc are copyrighted
> (CMS / AMA / JAWDA / HAAD) and are **git-ignored**, never committed. Drop them
> into `data/raw/` as listed above before ingesting.

---

## 2. Sample API request & response

### `POST /ask` — free-form clinical question

```bash
curl -s localhost:8000/ask -H 'content-type: application/json' -d '{
  "question": "What defines a stable, chronic illness for office/outpatient E/M coding, and which guideline governs codes like 99214?"
}'
```

```json
{
  "answer": "A 'stable, chronic illness' is defined as a problem with an expected duration of at least one year or until the patient's death. For medical decision making, 'stable' means the patient is at their specific treatment goal; if not, the condition is not considered stable, even if unchanged and without immediate threat to life or function. The AMA 2021 E/M Office/Outpatient Code Changes guideline governs codes like 99214.",
  "citations": [
    {
      "source_title": "AMA 2021 E/M Office/Outpatient Code Changes",
      "page": 5,
      "section": null,
      "supporting_quote": "Stable, chronic illness: A problem with an expected duration of at least one year or until the death of the patient. ... \"Stable\" for the purposes of categorizing MDM is defined by the specific treatment goals for an individual patient. A patient who is not at his or her treatment goal is not stable, even if the condition has not changed and there is no short-term threat to life or function."
    }
  ],
  "insufficient_context": false,
  "governing_guideline": "AMA_2021"
}
```

### `POST /analyze` — does the documentation support the billed code?

```bash
curl -s localhost:8000/analyze -H 'content-type: application/json' -d '{
  "visit_type": "office visit, established patient",
  "chief_complaint": "hypertension follow-up",
  "diagnoses": ["I10 essential hypertension"],
  "procedures": [],
  "documentation": {
    "HPI": "Stable, no new symptoms, BP controlled on current medication.",
    "exam": "BP 128/80, otherwise unremarkable.",
    "assessment": "Hypertension, stable. Continue current medication."
  },
  "billed_code": "99214"
}'
```

```json
{
  "supports_code": false,
  "denial_risk": "high",
  "documentation_gaps": [
    "Total time spent on the date of the encounter is not documented.",
    "Documentation does not support a moderate level of medical decision making based on the number and complexity of problems, amount and/or complexity of data, or risk of complications."
  ],
  "rationale": "The billed code 99214 requires either 30-39 minutes of total time or a moderate level of medical decision making. The documentation does not specify the total time spent. The medical decision making, based on a stable, controlled hypertension and continuing current medication, does not meet the criteria for a moderate level of MDM.",
  "citations": [
    {
      "source_title": "AMA 2021 E/M Office/Outpatient Code Changes",
      "page": 16,
      "section": null,
      "supporting_quote": "99214 Office or other outpatient visit for the evaluation and management of an established patient, which requires a medically appropriate history and/or examination and moderate level of medical decision making. When using time for code selection, 30-39 minutes of total time is spent on the date of the encounter."
    },
    {
      "source_title": "AMA 2021 E/M Office/Outpatient Code Changes",
      "page": 8,
      "section": "Instructions for Selecting a Level of Office or Other Outpatient E/M Services",
      "supporting_quote": "Select the appropriate level of E/M services based on the following: 1. The level of the MDM as defined for each service, or 2. The total time for E/M services performed on the date of the encounter"
    }
  ],
  "insufficient_context": false,
  "governing_guideline": "AMA_2021"
}
```

> Both responses above are **real, unedited output** from this service (Gemini
> `gemini-2.5-flash`) against the ingested guidelines. Exact wording varies per
> request as the model reads the retrieved guideline text.

---

## 3. Document processing & retrieval approach

**Processing (one-time ingest).** Each source is parsed page by page — `pypdf`
for PDFs (real page numbers), with an `antiword`/LibreOffice fallback for the
legacy `.doc`. Extracted text is **cleaned** first (repeated copyright footers and
PDF glyph-mapping junk are stripped) so citation quotes come out verbatim but
clean. Text is then split into ~900-character chunks that carry the **page** and
the **nearest section heading**, so every chunk can be cited precisely (Rule 2). Chunks land in a single Postgres table, `guideline_chunks`, with a
`tsvector` column and a GIN index — the system of record *and* the search index,
no second store to keep in sync.

**Retrieval.** A query's terms are ORed into a `tsquery` and ranked by
`ts_rank_cd`. OR gives recall (a full-sentence question still matches), the
ranker gives precision (chunks matching the most terms, most densely, rise to the
top). We over-fetch a candidate pool, apply supersession re-ranking (below), then
trim to a small `top_k` so only tight, relevant context reaches the model
(Rule 3).

> Why not embeddings? The decisive signals here are exact tokens (`99214`,
> `MDM`). Lexical search nails those, costs nothing, and adds no infra. The
> trade-off — no semantic/paraphrase matching — is acceptable for guideline
> lookup and is the first thing I'd revisit with more time.

---

## 4. How 1997 vs 2021 supersession was handled

> "AMA 2021 supersedes the 1997 guidelines for office/outpatient codes 99202–99215."

This is **not** left to retrieval score. We observed it fail live: a raw search
for *"is hypertension a stable chronic illness"* ranked the **superseded 1997**
Table-of-Risk chunk *above* the AMA 2021 definition. Score alone picks the wrong
guideline.

So supersession is a **deterministic rule** in
[`app/retrieval/supersession.py`](app/retrieval/supersession.py):

1. **Detect** whether the query concerns office/outpatient E/M leveling — a
   `99202`–`99215` code, or MDM / time-based code-selection language in an
   office/outpatient context.
2. **Re-rank** if so: AMA_2021 chunks are boosted to the top, CMS_1997 chunks are
   demoted to the bottom. The chosen guideline is surfaced as
   `governing_guideline` in the response.

The rule is intentionally **narrow** — the 1997 guidelines still govern other
topics (exam documentation, non-office E/M), so CMS_1997 is only demoted when the
topic is specifically office/outpatient leveling. The same rule is restated in
the system prompt (defense in depth), and is covered by both unit tests
(`tests/test_supersession.py`) and an end-to-end test on the real corpus
(`tests/test_retrieval.py::test_supersession_prefers_ama_for_99214`).

---

## 5. What I'd improve with more time

- **Hybrid retrieval.** Add a semantic/embedding lane alongside full-text search
  for paraphrased questions, fused with the current lexical ranking. This is the
  known gap behind one honest `insufficient_context`: the AMA MDM grid table
  shares almost no words with a natural-language question, so pure lexical search
  ranks it low — a semantic lane would surface it.
- **Table-aware chunking.** Header/footer boilerplate is already stripped at
  ingest; the next step is chunking on real section/table structure rather than a
  character budget, so grid rows stay intact and citable.
- **Codify MDM tables.** Encode the AMA 2021 MDM grid (problems / data / risk) as
  structured rules so `/analyze` can deterministically check each axis instead of
  relying on the model to read it from prose.
- **Span-level citations.** Return character offsets so a UI can highlight the
  exact supporting sentence in the source document.
- **Evaluation harness.** A labelled set of encounters with known correct
  verdicts, to measure precision/recall and catch regressions.
- **Add the missing source.** "JAWDA Data Certification 2026 Part IX" is named in
  the brief but was not provided; it slots straight into `app/ingest/sources.py`.

---

## Project layout

```
app/
  config.py            settings (.env)
  db.py                Postgres connection
  ingest/              PDF/.doc -> chunks -> Postgres   (run: python -m app.ingest)
  retrieval/
    search.py          full-text search (OR + ts_rank_cd)
    supersession.py    Rule 5: AMA 2021 over CMS 1997
  reasoning/
    schemas.py         Pydantic contracts (Rules 2/4/6 as structure)
    prompt.py          system prompt + context formatting
    engine.py          retrieve -> Gemini (structured) -> validated answer
  api/main.py          FastAPI: /ask, /analyze, /health
sql/schema.sql         guideline_chunks table + GIN index
tests/                 supersession, schema, engine, api (mocked), retrieval (integration)
```

**Stack:** Python 3.11+ · FastAPI · PostgreSQL (full-text search) · Google Gemini
· Pydantic · pytest.
