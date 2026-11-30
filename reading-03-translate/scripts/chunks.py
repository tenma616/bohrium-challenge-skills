"""Chunking and prompt rendering for chunked, glossary-locked translation.

Chunk boundaries follow unit boundaries, never sentence fragments, so the model
always sees whole paragraphs.  Every prompt carries the locked glossary and the
tail of the previous translation, which is what keeps terminology and pronouns
stable across calls.
"""
from __future__ import annotations

import re

UNIT_HEADER_RE = re.compile(r"^\s{0,3}#{1,4}\s*(u\d{4,6})\b\s*:?(.*)$", re.M)
ROLE_HINT = {
    "heading": "heading (keep it a heading, translate the words)",
    "caption": "figure/table caption (keep the number and the object it labels)",
    "body": "body paragraph",
    "abstract": "abstract paragraph",
    "reference": "reference entry (keep authors, venues and years exactly as masked)",
    "footnote": "footnote",
}


def token_cost(text, counter=None):
    if counter:
        return counter(text)
    cjk = len(re.findall(r"[\u4e00-\u9fa5]", text))
    latin = len(re.findall(r"[A-Za-z]+", text))
    return int(cjk + latin * 1.3) + 1


def build_chunks(units, max_units=8, max_tokens=900, counter=None):
    chunks, current, tokens = [], [], 0
    for unit in units:
        cost = token_cost(unit.get("text", ""), counter)
        too_many = len(current) >= max_units
        too_long = tokens + cost > max_tokens and current
        if too_many or too_long:
            chunks.append(current)
            current, tokens = [], 0
        current.append(unit)
        tokens += cost
    if current:
        chunks.append(current)
    out = []
    for index, items in enumerate(chunks, start=1):
        out.append({
            "chunk_id": f"c{index:03d}",
            "unit_ids": [u["unit_id"] for u in items],
            "tokens": sum(token_cost(u.get("text", ""), counter) for u in items),
            "pages": sorted({u.get("page") for u in items if u.get("page")}),
        })
    return out


def _unit_block(unit):
    role = unit.get("role", "body")
    hint = ROLE_HINT.get(role, role)
    head = f"## {unit['unit_id']}  [{hint}]"
    text = unit.get("masked") or unit.get("text", "")
    return f"{head}\n{text.strip()}\n"


def render_prompt(chunk, units_by_id, glossary_table, prev_tail="", next_head="",
                  target_lang="简体中文", doc_title="", max_source_chars=12000):
    """A self-contained prompt: role, glossary, context, source, output format."""
    parts = []
    parts.append("You are translating one part of a scientific/technical document into "
                 f"{target_lang}. Translate meaning, keep structure.")
    if doc_title:
        parts.append(f"Document title (for context only, do not translate here): {doc_title}")
    parts.append(
        "Hard rules:\n"
        "1. Output ONLY the translations, each starting with the same `## <unit_id>` header line.\n"
        "2. Text like ⟦N3⟧ ⟦C1⟧ ⟦R2⟧ ⟦F1⟧ ⟦W1⟧ is a protected placeholder. Copy every placeholder "
        "exactly, exactly once, in the same order and roughly the same position. Never translate, "
        "renumber, merge or drop one.\n"
        "3. Use the locked glossary exactly as given; do not invent synonyms for locked terms.\n"
        "4. Keep the paragraph/heading/caption role of each unit; do not merge or split units.\n"
        "5. Do not add commentary, notes, or units that were not in the source.")
    if glossary_table:
        parts.append("Locked glossary (source => target), MUST be followed:\n" + glossary_table)
    if prev_tail:
        parts.append("End of the previous translated chunk (for continuity of terms and pronouns):\n"
                     + prev_tail.strip()[-600:])
    if next_head:
        parts.append("Start of the next source chunk (for look-ahead only, do not translate):\n"
                     + next_head.strip()[:400])
    body = []
    for unit_id in chunk["unit_ids"]:
        unit = units_by_id.get(unit_id)
        if unit:
            body.append(_unit_block(unit))
    source = "\n".join(body)[:max_source_chars]
    parts.append("Source units to translate now:\n" + source)
    return "\n\n".join(parts).strip() + "\n"


def parse_translation(text):
    """Split a model answer into {unit_id: translation} using `## u0007` headers."""
    matches = list(UNIT_HEADER_RE.finditer(text or ""))
    if not matches:
        return {}
    out = {}
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        body = (match.group(2) or "") + "\n" + text[start:end]
        unit_id = match.group(1)
        out[unit_id] = body.strip()
    return out
