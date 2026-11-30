"""Prompt templates for section notes and the paper card.

The prompts carry the whole contract: what to fill, how to quote, what to say when
the paper does not report something.  Keep them short enough to leave room for the
source text inside the 16384-token response budget and the 900-second run budget.
"""

from __future__ import annotations

import json

SECTION_SCHEMA = {
    "section_id": "s03",
    "chunk_id": "s03c1",
    "purpose": "",
    "approach": "",
    "results": "",
    "conclusions": "",
    "data": "",
    "key_numbers": [],
    "preconditions": [],
    "limitations": [],
    "evidence": [{"page": 3, "block_id": "p0003_b004", "quote": "verbatim source sentence"}],
    "knowledge": [
        {"kind": "method|concept|variable|finding|limitation|equation",
         "term": "", "aliases": [], "statement": "",
         "evidence": {"page": 3, "block_id": "p0003_b004", "quote": "verbatim"}}
    ],
    "confidence": "high|medium|low",
}

CARD_SCHEMA = {
    "research_question": "",
    "data": "",
    "method_conditions": [],
    "main_findings": [],
    "limitations": [],
    "preconditions": [],
    "contributions": [],
    "evidence": [{"page": 1, "block_id": "p0001_b002", "quote": "verbatim"}],
}

SYSTEM = (
    "You are a scientific reading assistant that produces auditable notes. "
    "You never invent content: everything you write must be traceable to the supplied text, "
    "and every claim carries a verbatim quote with its page and block id. "
    "If the material does not state something, write \"not reported\". "
    "You answer with a single JSON object and nothing else."
)


def _doc_header(doc_meta):
    title = (doc_meta or {}).get("title") or "unknown title"
    authors = (doc_meta or {}).get("authors") or []
    pages = (doc_meta or {}).get("pages")
    bits = ["Paper: %s" % title]
    if authors:
        bits.append("Authors: %s" % ", ".join(authors[:8]))
    if pages:
        bits.append("Pages: %d" % pages)
    return "\n".join(bits)


def build_section_prompt(section, chunk, doc_meta, part=1, parts=1, target_language="English"):
    path = " > ".join(section.get("path") or [section.get("title") or ""])
    lines = [
        SYSTEM,
        "",
        _doc_header(doc_meta),
        "",
        "Section: %s  \"%s\"  (pages %s-%s), chunk %s of %s"
        % (section["section_id"], section.get("title") or "", section.get("page_from"),
           section.get("page_to"), part, parts),
        "Section path: %s" % path,
        "",
        "SOURCE TEXT (each paragraph starts with [p<page> <block_id>]):",
        "----",
        chunk["text"],
        "----",
        "",
        "TASK",
        "Fill the note for THIS chunk only, following the paper's own logic in this section:",
        "- purpose: what this part of the section sets out to establish;",
        "- approach: the method, model, data or argument used;",
        "- results: what is reported, with the numbers exactly as written;",
        "- conclusions: what the authors conclude here (only if stated here);",
        "- data: datasets, samples, sites, time ranges, sample sizes mentioned here;",
        "- key_numbers: the numbers that matter, copied verbatim (value + unit);",
        "- preconditions: what must hold for the results to be valid (stated or clearly implied by this text);",
        "- limitations: limits the text itself acknowledges or that the text makes obvious;",
        "- evidence: 1-4 verbatim quotes (<=240 chars each) with page and block_id; quote must be an"
        " exact substring of the source paragraph you cite;",
        "- knowledge: 0-5 atomic items (concept, variable, method, finding, limitation, equation).",
        "",
        "RULES",
        "1. Use only the source text above. No outside knowledge, no plausibility filling.",
        "2. If a field is not stated, write \"not reported\" and do not guess.",
        "3. Keep numbers, units, symbols and citation markers verbatim; do not round or convert.",
        "4. Do not restate the section title as the note; write content, not a template.",
        "5. Write in %s." % target_language,
        "6. Output ONE JSON object matching this schema (no markdown fence, no commentary):",
        json.dumps(SECTION_SCHEMA, ensure_ascii=False, indent=1),
    ]
    return "\n".join(lines)


def build_card_prompt(doc_meta, section_digests, target_language="English"):
    """section_digests: [{"section_id","path","purpose","results","preconditions","limitations"}]"""
    lines = [
        SYSTEM,
        "",
        _doc_header(doc_meta),
        "",
        "You are now assembling the paper card from the section notes below.",
        "Section notes (JSON):",
        json.dumps(section_digests, ensure_ascii=False, indent=1)[:12000],
        "",
        "TASK",
        "Produce the card fields: research_question, data, method_conditions, main_findings,",
        "limitations, preconditions, contributions.",
        "Every list item must be one sentence and must be supported by the section notes;",
        "evidence quotes must come verbatim from the paper (use the quotes already recorded).",
        "If the paper does not report a field, write \"not reported\".",
        "Write in %s. Output ONE JSON object (no fence):" % target_language,
        json.dumps(CARD_SCHEMA, ensure_ascii=False, indent=1),
    ]
    return "\n".join(lines)


def build_retry_prompt(base_prompt, problems):
    bullets = "\n".join("- %s" % p for p in problems[:8])
    return (
        base_prompt
        + "\n\nYOUR PREVIOUS ANSWER HAD THESE DEFECTS (fix them, keep everything else):\n"
        + bullets
        + "\nReturn the corrected JSON object only."
    )
