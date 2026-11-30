"""Prompt construction for atomic claim extraction.

The model is used as a *segmenter*, not as a source of knowledge: every field it
writes must be justified by a verbatim quote from the passage it was given, and
the deterministic verifier rejects anything else.  Keeping the prompt narrow is
what makes the budget (64 requests) affordable.
"""

SYSTEM = (
    "You extract atomic scientific assertions from a paper passage. "
    "You never add knowledge that is not in the passage. "
    "You answer with a single JSON object and nothing else."
)

RELATIONS = {
    "causes": "X makes Y happen (mechanism, intervention, treatment effect)",
    "correlates_with": "X and Y vary together without a claimed direction",
    "increases": "X makes Y larger / higher / more frequent",
    "decreases": "X makes Y smaller / lower / less frequent",
    "is_associated_with": "observational association, no causal claim",
    "enables": "X makes Y possible or feasible",
    "inhibits": "X blocks or suppresses Y",
    "predicts": "X is used to forecast Y",
    "measures": "X is an instrument or procedure that quantifies Y",
    "defines": "X is defined as Y",
    "requires": "X needs Y as a precondition",
    "supports": "evidence X supports claim Y",
    "outperforms": "X performs better than Y on a stated metric",
}

CLAIM_SCHEMA = (
    '{"claims": [{"claim": str, "subject": str, "relation": str, "object": str, '
    '"claim_type": "empirical" | "methodological" | "definitional" | "theoretical", '
    '"qualifiers": {"condition": str, "population": str, "setting": str, '
    '"magnitude": str, "direction": str, "timeframe": str}, '
    '"evidence": {"unit_id": str, "quote": str, "role": "direct" | "indirect"}, '
    '"confidence": number, "confidence_basis": str, "uncertainty": [str]}]}'
)

RULES = (
    "1. One claim = one independently falsifiable statement. If a sentence joins two "
    "findings (and / but / whereas / 而 / 同时 / 并且), split it into separate claims.\n"
    "2. Keep the original hedging and scope: may / suggest / up to / in mice / 可能 / 提示 / "
    "在……条件下 must survive into the claim or its qualifiers. Never upgrade a suggestion "
    "into a proof.\n"
    "3. evidence.quote must be copied VERBATIM from the passage (<= 300 characters) and must "
    "be the smallest span that supports the claim. No paraphrase, no ellipsis in the middle.\n"
    "4. Every number, unit and percentage in the claim must appear inside evidence.quote.\n"
    "5. evidence.unit_id must be the [unit_id] shown at the start of the line the quote comes from.\n"
    "6. relation must be one of: " + ", ".join(sorted(RELATIONS)) + ".\n"
    "7. subject and object must be concrete noun phrases from the paper, never a bare pronoun "
    "(it / this / they / 该 / 其).\n"
    "8. If the passage states no claim, return {\"claims\": []}. If information is missing, "
    "write \"not reported\"; never invent a number, author, year or DOI.\n"
    "9. Write claim, subject, object, qualifiers and uncertainty in the language of the passage; "
    "keep relation and claim_type in English.\n"
    "10. confidence is your own 0-1 estimate that the claim is faithful to the quote; state the "
    "basis in confidence_basis (e.g. \"directly stated\", \"inferred from Table 1\")."
)


def _doc_line(doc_meta):
    bits = [doc_meta.get("title") or "untitled"]
    if doc_meta.get("year"):
        bits.append(str(doc_meta["year"]))
    bits.append(f"{doc_meta.get('pages') or 0} pages")
    if doc_meta.get("language"):
        bits.append(f"language: {doc_meta['language']}")
    return " | ".join(bits)


def build_claim_prompt(chunk, doc_meta, language="auto", part=1, parts=1):
    sections = "; ".join(chunk.get("sections") or []) or "unknown"
    return (
        f"Paper: {_doc_line(doc_meta)}\n"
        f"Section context: {sections}\n"
        f"Passage {part}/{parts} (each line starts with [p<page> <unit_id>]):\n\n"
        f"{chunk['text']}\n\n"
        f"Rules:\n{RULES}\n\n"
        f"Return exactly this JSON shape: {CLAIM_SCHEMA}"
    )


def build_retry_prompt(base_prompt, problems):
    lines = "\n".join(f"- {p}" for p in problems)
    return (
        base_prompt
        + "\n\nYour previous answer was rejected by the verifier for these reasons:\n"
        + lines
        + "\nReturn a corrected JSON object. Do not explain."
    )
