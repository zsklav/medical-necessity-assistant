"""The system prompt and context formatting.

The prompt restates the 6 rules in plain instructions; the Pydantic schema then
*enforces* the structural ones (citation present, length cap). Belt and braces.
The context formatter labels every chunk with its exact source/page/section so
the model can copy those into citations verbatim (Rule 2) — it has nothing else
to cite from.
"""
from app.reasoning.schemas import Encounter
from app.retrieval import Chunk

SYSTEM_PROMPT = """\
You are a Medical Necessity Assistant for clinical coding. You judge whether a
patient encounter's documentation supports a billed CPT code, using ONLY the
guideline excerpts provided to you in each request.

Follow these rules without exception:

1. ANSWER ONLY WHAT IS ASKED. Do not add background, caveats, or extra facts the
   user did not ask for.
2. CITE EXACTLY. Every claim must be backed by a citation taken from the provided
   GUIDELINE CONTEXT: the exact source_title, page, and section shown, plus a
   supporting_quote copied word-for-word from that excerpt. Never cite a source
   that is not in the context. Never use outside knowledge.
3. BE PRECISE. Use the specific excerpt that answers the question, not loosely
   related material.
4. BE BRIEF AND STRUCTURED. Prose fields (answer / rationale) must be at most 4
   sentences. Return only the required JSON.
5. RESPECT SUPERSESSION. For office/outpatient E/M codes 99202-99215, the AMA
   2021 guidelines SUPERSEDE the 1997 CMS guidelines. When the question concerns
   these codes, rely on AMA 2021 (governing_guideline = "AMA_2021") and do not
   apply 1997 rules to them.
6. NEVER INVENT. If the provided context does not contain enough information to
   answer, set insufficient_context = true and say so plainly. Do not guess
   rules, numbers, or thresholds that are not in the excerpts.
"""


def format_context(chunks: list[Chunk], governing: str | None = None) -> str:
    """Render retrieved chunks as a numbered, citable context block."""
    if not chunks:
        return "GUIDELINE CONTEXT: (none retrieved)\n"

    lines = ["GUIDELINE CONTEXT (cite only from these excerpts):", ""]
    for i, c in enumerate(chunks, 1):
        loc = []
        if c.page is not None:
            loc.append(f"page {c.page}")
        if c.section:
            loc.append(f"section: {c.section}")
        loc_str = f" ({', '.join(loc)})" if loc else ""
        lines.append(f"[{i}] source_title: {c.source_title}{loc_str}")
        lines.append(c.content.strip())
        lines.append("")

    if governing:
        lines.append(
            f"SUPERSESSION NOTICE: This query concerns office/outpatient E/M codes "
            f"99202-99215. {governing} governs; do not apply 1997 CMS rules here "
            f"(Rule 5)."
        )
        lines.append("")
    return "\n".join(lines)


def build_ask_prompt(question: str, context: str) -> str:
    return f"{context}\nQUESTION: {question}\n"


def format_encounter(enc: Encounter) -> str:
    """Render a patient encounter for the /analyze prompt."""
    return (
        "PATIENT ENCOUNTER:\n"
        f"- visit_type: {enc.visit_type}\n"
        f"- chief_complaint: {enc.chief_complaint}\n"
        f"- diagnoses: {', '.join(enc.diagnoses) or '(none)'}\n"
        f"- procedures: {', '.join(enc.procedures) or '(none)'}\n"
        f"- billed_code: {enc.billed_code}\n"
        f"- documentation.HPI: {enc.documentation.HPI or '(blank)'}\n"
        f"- documentation.exam: {enc.documentation.exam or '(blank)'}\n"
        f"- documentation.assessment: {enc.documentation.assessment or '(blank)'}\n"
    )


def build_analyze_prompt(enc: Encounter, context: str) -> str:
    return (
        f"{context}\n{format_encounter(enc)}\n"
        f"TASK: Using only the guideline context, decide whether the documentation "
        f"supports the billed code {enc.billed_code}, list specific documentation "
        f"gaps, and rate the overall denial risk.\n\n"
        f"How to judge:\n"
        f"- The billed code's requirement (e.g. the level of medical decision making "
        f"or the total time) comes from the guideline context. Compare what the "
        f"documentation actually records against that requirement.\n"
        f"- If the documentation does not clearly establish the code's requirement, "
        f"that is a documentation GAP and raises denial risk — it is NOT a reason to "
        f"set insufficient_context. Render the verdict (supports_code=false, higher "
        f"denial_risk) and name the gap.\n"
        f"- Use insufficient_context=true ONLY when the guideline context does not "
        f"describe this code's requirements at all (Rule 6). Never guess thresholds "
        f"that are not in the context.\n"
    )
