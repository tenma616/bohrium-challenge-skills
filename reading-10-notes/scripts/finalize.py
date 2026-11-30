"""Assemble the deliverables: result.json, notes.md, card.json, knowledge, QA report."""

from __future__ import annotations

import os
import re
from pathlib import Path

from docmodel import sha256_text, write_json, write_text
from card import to_jsonable, to_markdown as card_markdown
from knowledge import to_markdown as knowledge_markdown

_CARD = re.compile(r"card|paper_card|metadata|fields")
_NOTES = re.compile(r"note|summar|markdown|digest|document|report_md")
_KNOW = re.compile(r"knowledge|concept|glossar|term|entit")
_QA = re.compile(r"qa|quality|check|verif|score")
_SEC = re.compile(r"sections?|outline|structure")
_EVID = re.compile(r"evidence|source|anchor|citation|reference")


def _mapping(target):
    text = (target or "").lower()
    if _CARD.search(text):
        return "card.json"
    if _KNOW.search(text):
        return "knowledge.json"
    if _QA.search(text):
        return "qa_report.json"
    if _SEC.search(text):
        return "sections.json"
    if _EVID.search(text):
        return "sources"
    if _NOTES.search(text):
        return "notes.md"
    return None


def sources_from_notes(sections, notes_by_section, knowledge_items):
    out, seen = [], set()
    for section in sections:
        note = notes_by_section.get(section["section_id"]) or {}
        for ev in note.get("evidence") or []:
            key = (ev["page"], ev["block_id"])
            if key in seen:
                continue
            seen.add(key)
            out.append({"page": ev["page"], "block_id": ev["block_id"],
                        "section_id": section["section_id"],
                        "quote": ev["quote"], "text_sha256": sha256_text(ev["quote"])})
    for item in knowledge_items or []:
        for ev in item.get("evidence") or []:
            key = (ev["page"], ev["block_id"])
            if key in seen:
                continue
            seen.add(key)
            out.append({"page": ev["page"], "block_id": ev["block_id"],
                        "kp_id": item.get("kp_id"), "quote": ev["quote"],
                        "text_sha256": sha256_text(ev["quote"])})
    return out


def build_notes_md(doc, sections, notes_by_section, card, knowledge_items, qa, case_id):
    lines = ["# Reading notes — %s" % (doc.get("title") or os.path.basename(doc.get("path") or "")),
             "",
             "_case %s · %s pages · %s sections · QA %.3f_"
             % (case_id, len(doc.get("pages") or []), len(sections), (qa.get("summary") or {}).get("score", 0.0)),
             "",
             card_markdown(card, doc.get("title")),
             ""]
    lines.append("## Section notes (in the paper's own order)")
    lines.append("")
    try:
        import render

        auto = sum(1 for n in notes_by_section.values() if (n or {}).get("auto"))
        anchors = sum(len((n or {}).get("evidence") or []) for n in notes_by_section.values())
        summary = qa.get("summary") or {}
        lines = lines[:4] + [
            "",
            "![coverage](coverage.svg)",
            "",
            "_Coverage at a glance: one row per section, one column per field. A red cell is a section "
            "with no note; a green cell was filled from metadata without a model call._",
            "",
            "| | |",
            "|---|---|",
            "| sections | %s/%s noted (%s auto) |" % (summary.get("covered"), summary.get("sections"), auto),
            "| anchors | %s (%s valid) |" % (anchors, summary.get("anchor_validity")),
            "| QA | %s (threshold %s) |" % (summary.get("score"), summary.get("threshold")),
            "",
            render.mermaid_coverage(sections, notes_by_section),
            "",
        ] + lines[4:]
    except Exception:
        pass
    for section in sections:
        note = notes_by_section.get(section["section_id"])
        if not note:
            lines.append("### %s — not covered (see QA)" % (section.get("title") or section["section_id"]))
            lines.append("")
            continue
        path = " > ".join(section.get("path") or [])
        lines.append("### %s" % path)
        lines.append("")
        lines.append("_%s · pages %s–%s_" % (section["section_id"], section.get("page_from"),
                                             section.get("page_to")))
        lines.append("")
        anchors = ["[p%s %s | %s]" % (ev["page"], section["section_id"], ev["block_id"])
                   for ev in note.get("evidence") or []]
        default_anchor = anchors[0] if anchors else ""
        for key, label in (("purpose", "Purpose"), ("approach", "Approach"), ("results", "Results"),
                           ("conclusions", "Conclusions"), ("data", "Data")):
            value = note.get(key)
            if value:
                lines.append("- **%s**: %s %s" % (label, value, default_anchor))
        for key, label in (("key_numbers", "Key numbers"), ("preconditions", "Preconditions"),
                           ("limitations", "Limitations")):
            values = note.get(key) or []
            if values:
                lines.append("- **%s**: %s" % (label, "; ".join(values)))
        for ev in note.get("evidence") or []:
            lines.append("  - \"%s\" [p%s %s | %s]" % (ev["quote"], ev["page"], section["section_id"],
                                                       ev["block_id"]))
        lines.append("")
    tables = doc.get("tables") or []
    if tables:
        lines.append("## Tables in the source")
        lines.append("")
        for table in tables:
            markdown = table.get("markdown") or ""
            if not markdown:
                continue
            lines.append("**%s** (page %s%s)" % (table.get("table_id"), table.get("page"),
                                                 ", continued" if table.get("continued") else ""))
            lines.append("")
            lines.append(markdown)
            lines.append("")
    equations = doc.get("formulas") or []
    if equations:
        lines.append("## Equations in the source")
        lines.append("")
        for eq in equations:
            lines.append("- `%s`%s [p%s]" % (eq.get("structured") or eq.get("text") or "",
                                            (" (%s)" % eq["eqno"]) if eq.get("eqno") else "",
                                            eq.get("page")))
        lines.append("")
    if knowledge_items:
        lines.append("## Knowledge items")
        lines.append("")
        lines.append(knowledge_markdown(knowledge_items))
        lines.append("")
    summary = qa.get("summary") or {}
    lines.append("## Verification summary")
    lines.append("")
    lines.append("- sections covered: %s/%s" % (summary.get("covered"), summary.get("sections")))
    lines.append("- anchor validity: %s (%s anchors)" % (summary.get("anchor_validity"), summary.get("anchors")))
    lines.append("- issues: %s %s" % (summary.get("issues"), summary.get("by_kind")))
    lines.append("- score: %s (threshold %s)" % (summary.get("score"), summary.get("threshold")))
    lines.append("")
    return "\n".join(lines)


def build_result(paths, doc, sections, notes_by_section, card, knowledge_items, qa, case,
                 contract_mode="none", contract_spec=None, task_text=""):
    case_id = (case or {}).get("case_id") or (case or {}).get("id") or "unknown-case"
    case_task = (case or {}).get("task") or (case or {}).get("instruction") or task_text or ""
    sources = sources_from_notes(sections, notes_by_section, knowledge_items)
    uncertainty = []
    if qa.get("summary", {}).get("coverage", 0) < 1.0:
        missing = [s["section_id"] for s in sections if not notes_by_section.get(s["section_id"])]
        uncertainty.append("sections without notes: %s" % ", ".join(missing))
    if doc.get("text_layer") in ("absent", "ocr_low_confidence"):
        uncertainty.append("source text came from OCR (%s); character-level errors are possible"
                           % doc.get("text_layer"))
    if qa.get("summary", {}).get("score", 0) < 0.8:
        uncertainty.append("QA score below 0.8; see qa_report.json for the failing checks")
    if doc.get("encrypted"):
        uncertainty.append("document was encrypted; parsed with the supplied password or marked unreadable")

    fields = {}
    if contract_mode in ("fields", "schema", "questions"):
        from docmodel import contract_field_names
        for name in contract_field_names(contract_mode, contract_spec) or []:
            target = _mapping(name)
            fields[name] = target if target else None
            if target is None:
                uncertainty.append("contract field %r has no direct artifact; see notes.md" % name)

    result = {
        "case_id": case_id,
        "task": case_task[:2000],
        "status": "ok" if qa.get("summary", {}).get("passed") else "partial",
        "document": {
            "path": doc.get("path"),
            "pages": len(doc.get("pages") or []),
            "title": doc.get("title"),
            "authors": doc.get("authors") or [],
            "text_layer": doc.get("text_layer"),
            "encrypted": bool(doc.get("encrypted")),
        },
        "card": to_jsonable(card),
        "sections": [{
            "section_id": s["section_id"],
            "path": s.get("path"),
            "title": s.get("title"),
            "level": s.get("level"),
            "pages": [s.get("page_from"), s.get("page_to")],
            "chunks": len(s.get("chunks") or []),
            "note": notes_by_section.get(s["section_id"]),
        } for s in sections],
        "knowledge": knowledge_items,
        "knowledge_count": len(knowledge_items),
        "tables": [{k: t.get(k) for k in ("table_id", "page", "last_page", "rows", "markdown", "continued")}
                   for t in (doc.get("tables") or [])],
        "equations": doc.get("formulas") or [],
        "sources": sources,
        "qa": qa.get("summary"),
        "uncertainty": uncertainty,
        "notes": ["notes in the paper's own section order", "every field carries a page+block anchor"],
        "artifacts": {"notes_md": "notes.md", "card": "card.json", "knowledge": "knowledge.json",
                      "qa_report": "qa_report.json", "sections": "sections.json",
                      "coverage_svg": "coverage.svg"},
        "contract": {"mode": contract_mode, "fields": fields},
    }
    return result


def write_outputs(paths, result, notes_md, qa, sections, knowledge_items, card):
    out = Path(paths.out)
    out.mkdir(parents=True, exist_ok=True)
    write_json(str(out / "result.json"), result)
    write_text(str(out / "notes.md"), notes_md)
    write_json(str(out / "card.json"), to_jsonable(card))
    write_json(str(out / "knowledge.json"), {"items": knowledge_items,
                                              "count": len(knowledge_items)})
    write_json(str(out / "qa_report.json"), qa)
    write_json(str(out / "sections.json"), {"sections": [
        {"section_id": s["section_id"], "path": s.get("path"), "chunks": len(s.get("chunks") or []),
         "tokens": s.get("tokens"), "pages": [s.get("page_from"), s.get("page_to")]}
        for s in sections]})
    try:
        import render

        notes = {item["section_id"]: item.get("note") for item in result.get("sections") or []}
        write_text(str(out / "coverage.svg"), render.coverage_svg(result.get("sections") or [], notes, qa))
    except Exception:
        pass
    return {"result": str(out / "result.json"), "notes": str(out / "notes.md"),
            "card": str(out / "card.json"), "knowledge": str(out / "knowledge.json"),
            "qa": str(out / "qa_report.json"), "sections": str(out / "sections.json")}
