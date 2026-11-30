"""Parse model answers and turn them into validated notes.

Model output is treated as untrusted input: we extract the first JSON object, check
the identifiers, coerce the shapes and drop anything that does not fit.  Defects are
reported as issues, never silently patched with invented content.
"""

from __future__ import annotations

import json
import re

from knowledge import normalise_items
from notes import normalise_card, normalise_note, note_is_empty

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.MULTILINE)


def extract_json(text):
    if not text:
        return None, "empty answer"
    cleaned = _FENCE.sub("", text).strip()
    try:
        return json.loads(cleaned), None
    except json.JSONDecodeError:
        pass
    start = cleaned.find("{")
    if start < 0:
        return None, "no JSON object in answer"
    depth, in_string, escape = 0, False, False
    for i in range(start, len(cleaned)):
        ch = cleaned[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(cleaned[start:i + 1]), None
                except json.JSONDecodeError as exc:
                    return None, "invalid JSON: %s" % exc
    return None, "unbalanced JSON object"


def apply_section_answer(section, chunk, answer_text):
    payload, error = extract_json(answer_text)
    issues = []
    if payload is None:
        return None, [], [{"kind": "unparsable_answer", "severity": "high",
                           "section_id": section["section_id"], "chunk_id": chunk["chunk_id"],
                           "detail": error}]

    got_section = str(payload.get("section_id") or "").strip()
    if got_section and got_section != section["section_id"]:
        issues.append({"kind": "section_mismatch", "severity": "high",
                       "section_id": section["section_id"], "chunk_id": chunk["chunk_id"],
                       "detail": "answer says %s, expected %s" % (got_section, section["section_id"])})
    got_chunk = str(payload.get("chunk_id") or "").strip()
    if got_chunk and got_chunk != chunk["chunk_id"]:
        issues.append({"kind": "chunk_mismatch", "severity": "medium",
                       "section_id": section["section_id"], "chunk_id": chunk["chunk_id"],
                       "detail": "answer says %s, expected %s" % (got_chunk, chunk["chunk_id"])})

    note = normalise_note(payload, section["section_id"])
    note["chunk_id"] = chunk["chunk_id"]
    if note_is_empty(note):
        issues.append({"kind": "empty_note", "severity": "high", "section_id": section["section_id"],
                       "chunk_id": chunk["chunk_id"],
                       "detail": "model returned no usable field for %s" % chunk["chunk_id"]})
    if len(section.get("chunks") or []) > 1:
        note["partial"] = True
        issues.append({"kind": "chunked_section", "severity": "low",
                       "section_id": section["section_id"], "chunk_id": chunk["chunk_id"],
                       "detail": "section spans %d chunks; note is merged from chunks"
                                 % len(section["chunks"])})
    items = normalise_items(payload.get("knowledge"), section["section_id"], chunk["chunk_id"])
    return note, items, issues


def merge_chunk_notes(notes_list):
    """Merge partial notes of a chunked section, in chunk order."""
    if not notes_list:
        return None
    merged = dict(notes_list[0])
    for note in notes_list[1:]:
        for key in ("purpose", "approach", "results", "conclusions", "data"):
            a, b = merged.get(key) or "", note.get(key) or ""
            if b and b not in a:
                merged[key] = (a + " " + b).strip() if a else b
        for key in ("key_numbers", "preconditions", "limitations"):
            pool = list(merged.get(key) or [])
            for value in note.get(key) or []:
                if value not in pool:
                    pool.append(value)
            merged[key] = pool
        for ev in note.get("evidence") or []:
            if ev not in merged["evidence"]:
                merged["evidence"].append(ev)
    merged["evidence"] = merged["evidence"][:8]
    merged.pop("partial", None)
    return merged


def apply_card(answer_text):
    payload, error = extract_json(answer_text)
    if payload is None:
        return None, [{"kind": "unparsable_card", "severity": "high", "detail": error}]
    card = normalise_card(payload)
    issues = []
    if not card.get("research_question"):
        issues.append({"kind": "card_missing_field", "severity": "medium",
                       "detail": "research_question is empty"})
    if not card.get("evidence"):
        issues.append({"kind": "card_no_evidence", "severity": "high",
                       "detail": "card has no evidence quote"})
    return card, issues
