"""Note schema, validation and markdown rendering.

A note is deliberately small and auditable: five prose fields that mirror what a
reader needs from a section, three constraint lists, and evidence that must quote
the source verbatim.  Everything else (section ids, page ranges, anchors) comes
from the deterministic side, never from the model.
"""

from __future__ import annotations

import re

SECTION_FIELDS = (
    ("purpose", "Purpose", "what this section sets out to do"),
    ("approach", "Approach", "method, model, data or argument used here"),
    ("results", "Results", "findings or claims with their numbers"),
    ("conclusions", "Conclusions", "what the authors conclude in this section"),
    ("data", "Data", "datasets, samples, sites, time ranges mentioned here"),
)

SECTION_LISTS = (
    ("key_numbers", "Key numbers"),
    ("preconditions", "Preconditions"),
    ("limitations", "Limitations"),
)

CARD_FIELDS = (
    ("research_question", "Research question"),
    ("data", "Data"),
    ("method_conditions", "Method conditions"),
    ("main_findings", "Main findings"),
    ("limitations", "Limitations"),
    ("preconditions", "Preconditions"),
    ("contributions", "Contributions"),
)

CARD_REQUIRED = ("research_question", "data", "method_conditions", "main_findings", "limitations")

KP_KINDS = ("concept", "variable", "method", "finding", "limitation", "equation")

ANCHOR_RE = re.compile(r"\[p(\d+)\s+s(\d{2})\s*\|\s*([A-Za-z0-9_#.\-]+)\]")
NOT_REPORTED = ("not reported", "not stated", "n/a", "未报告", "未说明", "无法判断")


def empty_note(section_id):
    note = {"section_id": section_id, "evidence": []}
    for key, _, _ in SECTION_FIELDS:
        note[key] = ""
    for key, _ in SECTION_LISTS:
        note[key] = []
    return note


def _clean(value, limit=1200):
    if value is None:
        return ""
    text = " ".join(str(value).split())
    return text[:limit]


def _clean_list(value, limit=12):
    if not value:
        return []
    if isinstance(value, str):
        value = [value]
    out = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("text") or item.get("value") or ""
        text = _clean(item, 400)
        if text and text.lower() not in [o.lower() for o in out]:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def normalise_evidence(items):
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        try:
            page = int(item.get("page"))
        except (TypeError, ValueError):
            continue
        block_id = str(item.get("block_id") or "").strip()
        quote = _clean(item.get("quote"), 300)
        if page and block_id and quote:
            out.append({"page": page, "block_id": block_id, "quote": quote})
    return out[:8]


def normalise_note(raw, section_id):
    note = empty_note(section_id)
    raw = raw or {}
    for key, _, _ in SECTION_FIELDS:
        note[key] = _clean(raw.get(key))
    for key, _ in SECTION_LISTS:
        note[key] = _clean_list(raw.get(key))
    note["evidence"] = normalise_evidence(raw.get("evidence"))
    note["confidence"] = _clean(raw.get("confidence"), 40)
    return note


CARD_ALIASES = {
    "question": "research_question",
    "research_questions": "research_question",
    "dataset": "data",
    "datasets": "data",
    "methods": "method_conditions",
    "method": "method_conditions",
    "experimental_conditions": "method_conditions",
    "findings": "main_findings",
    "results": "main_findings",
    "main_results": "main_findings",
    "conclusion": "conclusions",
    "contributions": "contributions",
    "limitation": "limitations",
    "constraints": "limitations",
}


def normalise_card(raw):
    card = {}
    raw = dict(raw or {})
    # accept the common synonyms a model uses instead of the schema names
    for alias, canonical in CARD_ALIASES.items():
        if alias in raw and canonical not in raw:
            raw[canonical] = raw.pop(alias)
    for key, _ in CARD_FIELDS:
        if key in ("method_conditions", "main_findings", "limitations", "preconditions", "contributions"):
            value = raw.get(key)
            card[key] = _clean_list(value if isinstance(value, list) else ([value] if value else []), 10)
        else:
            card[key] = _clean(raw.get(key))
    card["evidence"] = normalise_evidence(raw.get("evidence"))
    return card


def note_is_empty(note):
    return not any(note.get(key) for key, _, _ in SECTION_FIELDS) and not any(
        note.get(key) for key, _ in SECTION_LISTS)


def validate_note(note, section, evidence_ok=True):
    """Issues that the deterministic side can prove, not stylistic opinions."""
    issues = []
    sid = section["section_id"]
    if note_is_empty(note):
        issues.append({"kind": "empty_note", "section_id": sid, "severity": "high",
                       "detail": "no field was filled for section %s" % sid})
        return issues
    for key, label, _ in SECTION_FIELDS[:3]:
        if not note.get(key) and key != "conclusions":
            issues.append({"kind": "missing_field", "section_id": sid, "severity": "medium",
                           "detail": "%s.%s is empty" % (sid, key)})
    if not note.get("evidence"):
        issues.append({"kind": "no_evidence", "section_id": sid, "severity": "high",
                       "detail": "%s has no evidence quote" % sid})
    return issues


def anchor(page, section_id, block_id):
    return "[p%d %s | %s]" % (int(page), section_id, block_id)


def evidence_anchors(note, section_id):
    return [anchor(ev["page"], section_id, ev["block_id"]) for ev in note.get("evidence") or []]


def note_to_markdown(section, note):
    sid = section["section_id"]
    title = section.get("title") or "Part"
    depth = 2 if (section.get("level") or 1) <= 1 else 3
    lines = ["%s %s" % ("#" * depth, title), ""]
    lines.append("_section %s · pages %s–%s · %d chunks_"
                 % (sid, section.get("page_from"), section.get("page_to"), len(section.get("chunks") or [])))
    lines.append("")
    anchors = evidence_anchors(note, sid)
    first_anchor = anchors[0] if anchors else ""
    for key, label, _ in SECTION_FIELDS:
        value = note.get(key)
        if not value:
            continue
        lines.append("- **%s**: %s%s" % (label, value, (" " + first_anchor) if first_anchor else ""))
    for key, label in SECTION_LISTS:
        values = note.get(key) or []
        if not values:
            continue
        lines.append("- **%s**:" % label)
        for value in values:
            lines.append("  - %s" % value)
    if note.get("evidence"):
        lines.append("")
        lines.append("Evidence:")
        for ev in note["evidence"]:
            lines.append("- \"%s\" %s" % (ev["quote"], anchor(ev["page"], sid, ev["block_id"])))
    lines.append("")
    return "\n".join(lines)
