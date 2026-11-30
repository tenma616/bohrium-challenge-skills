"""Paper card: the comparable, field-based view of one paper.

The card is what makes two papers comparable side by side, so its fields are fixed
and each item must point back to the paper through the section notes.
"""

from __future__ import annotations

from notes import CARD_FIELDS, CARD_REQUIRED


def digest_sections(sections, notes_by_section, max_chars=6000):
    """Compact per-section digest used to build the card prompt."""
    out = []
    for section in sections:
        note = notes_by_section.get(section["section_id"]) or {}
        out.append({
            "section_id": section["section_id"],
            "path": section.get("path") or [section.get("title") or ""],
            "pages": [section.get("page_from"), section.get("page_to")],
            "purpose": (note.get("purpose") or "")[:240],
            "results": (note.get("results") or "")[:240],
            "preconditions": (note.get("preconditions") or [])[:3],
            "limitations": (note.get("limitations") or [])[:3],
        })
        if sum(len(str(x)) for x in out) > max_chars:
            break
    return out


def missing_fields(card):
    missing = []
    for key in CARD_REQUIRED:
        value = (card or {}).get(key)
        if not value:
            missing.append(key)
    return missing


def completeness(card):
    return round(1.0 - len(missing_fields(card)) / float(len(CARD_REQUIRED)), 3)


def to_markdown(card, title=None):
    lines = ["# Paper card", ""]
    if title:
        lines.append("_Paper: %s_" % title)
        lines.append("")
    for key, label in CARD_FIELDS:
        value = (card or {}).get(key)
        if isinstance(value, list):
            if not value:
                continue
            lines.append("**%s**" % label)
            for item in value:
                lines.append("- %s" % item)
        else:
            if not value:
                continue
            lines.append("**%s**: %s" % (label, value))
        lines.append("")
    evidence = (card or {}).get("evidence") or []
    if evidence:
        lines.append("Evidence:")
        for ev in evidence:
            lines.append("- \"%s\" [p%s | %s]" % (ev["quote"], ev["page"], ev["block_id"]))
        lines.append("")
    return "\n".join(lines)


def to_jsonable(card):
    card = dict(card or {})
    card["missing_fields"] = missing_fields(card)
    card["completeness"] = completeness(card)
    return card
