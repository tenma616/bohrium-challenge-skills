"""Assemble the deliverable: bilingual/single document, result.json, honest report."""
from __future__ import annotations

import json
import os

import qa as qa_mod
import terms as terms_mod


def _anchor(record):
    spans = record.get("spans") or []
    span_text = "+".join(spans) if isinstance(spans, list) else str(spans)
    return f"[p{record.get('page')} {record.get('unit_id')} | {span_text}]"


def build_document_md(units, translations, glossary=None, qa_result=None, case_id="",
                      title="", bilingual=False, wording="zh"):
    lines = []
    if title:
        lines.append(f"# {title}")
        lines.append("")
    lines.append(f"> Translated units: {len(translations)} / {len(units)} · "
                 f"case `{case_id}` · target language: {wording}")
    lines.append("")
    lines.append("Each translated unit ends with an anchor `[page unit_id | source_span_ids]` so every "
                 "sentence can be traced back to the source PDF page and block. Protected numbers, "
                 "citations, figure references and formulas were masked during translation and "
                 "restored verbatim afterwards.")
    lines.append("")
    try:
        import render as render_mod

        summary = (qa_result or {}).get("summary") or {}
        lines.append("![translation coverage](units.svg)")
        lines.append("")
        lines.append("![locked glossary](glossary.svg)")
        lines.append("")
        lines.append(f"_Coverage at a glance: {len(translations)}/{len(units)} units delivered, "
                     f"{(summary.get('placeholders') or {}).get('placeholders_expected', '?')} protected spans restored, "
                     f"{summary.get('glossary_violations', 0)} glossary drift(s). Segments are sized by "
                     f"source tokens; a gap is a unit that was not delivered._")
        lines.append("")
        _ = render_mod
    except Exception:
        pass
    for unit in units:
        record = translations.get(unit["unit_id"])
        if not record:
            lines.append(f"{_anchor({'page': unit.get('page'), 'unit_id': unit['unit_id'], 'spans': unit.get('spans')})} "
                         f"UNTRANSLATED ({unit.get('role')})")
            lines.append("")
            continue
        text = (record.get("target") or "").strip()
        anchor = _anchor(record)
        role = unit.get("role") or "body"
        if role == "heading":
            lines.append(f"## {text}  {anchor}")
        elif role == "caption":
            lines.append(f"*{text}*  {anchor}")
        else:
            lines.append(text)
            lines.append("")
            lines.append(f"{anchor}")
        if bilingual:
            lines.append("")
            lines.append(f"> SOURCE: {(unit.get('text') or '').strip()}")
        lines.append("")
    if glossary and glossary.get("terms"):
        lines.append("## Terminology used")
        lines.append("")
        lines.append("| source | target | evidence units |")
        lines.append("| --- | --- | --- |")
        for term in glossary["terms"]:
            evidence = ", ".join(term.get("evidence") or []) or "—"
            lines.append(f"| {term['source']} | {term['target']} | {evidence} |")
        lines.append("")
    if qa_result:
        summary = qa_result.get("summary", {})
        lines.append("## Quality report")
        lines.append("")
        lines.append(f"- units: {summary.get('units')} · translated: {summary.get('translated')} · "
                     f"missing: {summary.get('missing')} · issues: {summary.get('issues')} "
                     f"(high {summary.get('by_severity', {}).get('high', 0)}, "
                     f"medium {summary.get('by_severity', {}).get('medium', 0)})")
        lines.append(f"- placeholders: {summary.get('placeholders')}")
        lines.append(f"- glossary violations: {summary.get('glossary_violations')}")
        lines.append("")
        top = [i for i in qa_result.get("issues", []) if i.get("severity") == "high"][:10]
        if top:
            lines.append("High-severity findings:")
            lines.append("")
            for issue in top:
                lines.append(f"- `{issue.get('unit_id')}` {issue.get('kind')}: {issue.get('detail')}")
            lines.append("")
    return "\n".join(lines).strip() + "\n"


def _contract_fields(contract):
    if not isinstance(contract, dict):
        return []
    for key in ("fields", "outputs", "required", "keys", "schema"):
        value = contract.get(key)
        if isinstance(value, list) and value:
            return [v if isinstance(v, str) else (v.get("name") or v.get("key") or "")
                    for v in value]
    return []


def build_result(units, translations, glossary, qa_result, case_id="", task="", contract=None,
                 title="", notes=None, artifacts=None):
    missing = [u["unit_id"] for u in units if u["unit_id"] not in translations]
    # `status` answers one question: did the run deliver the artifact it promised?
    #   failed  - nothing usable was produced (no material, no translation)
    #   partial - the deliverable exists but some promised units are absent
    #   ok      - every promised unit is present; quality findings live in the
    #             `quality` block and `uncertainty`, never hidden behind a vague partial
    if not translations:
        status = "failed"
    elif missing:
        status = "partial"
    else:
        status = "ok"
    uncertainty = []
    for unit in units:
        for issue in (translations.get(unit["unit_id"], {}) or {}).get("issues", []):
            if issue.get("severity") == "high":
                uncertainty.append(f"{unit['unit_id']}: {issue.get('kind')} — {issue.get('detail')}")
    for unit in units:
        if unit.get("role") == "body" and not unit.get("text", "").strip():
            uncertainty.append(f"{unit['unit_id']}: empty source block; left untranslated")
        if unit.get("issues"):
            for issue in unit["issues"][:2]:
                uncertainty.append(f"{unit['unit_id']}: source issue {issue.get('kind')}")
    result = {
        "case_id": case_id,
        "task": task or "translate the supplied document",
        "status": status,
        "document": {
            "title": title,
            "source_language": (glossary.get("meta") or {}).get("source_lang", "auto"),
            "target_language": (glossary.get("meta") or {}).get("target_lang", "zh"),
            "units": len(units),
            "pages": max([u.get("page") or 0 for u in units] or [0]),
            "glossary_terms": len(glossary.get("terms", [])),
        },
        "translation": [translations[u["unit_id"]] for u in units if u["unit_id"] in translations],
        "units_source": [{"unit_id": u["unit_id"], "page": u.get("page"), "role": u.get("role"),
                          "spans": u.get("spans"), "text_sha256": u.get("text_sha256")} for u in units],
        "glossary": glossary,
        "qa": qa_result,
        "sources": [{"unit_id": u["unit_id"], "page": u.get("page"), "spans": u.get("spans"),
                     "text_sha256": u.get("text_sha256")} for u in units],
        "uncertainty": uncertainty[:200],
        "notes": notes or [],
        "artifacts": artifacts or {},
    }
    names = _contract_fields(contract)
    for name in names:
        if name in result:
            continue
        low = name.lower()
        if "translat" in low or "document" in low or "markdown" in low:
            result[name] = artifacts.get("document_md") if artifacts else None
        elif "glossar" in low or "term" in low:
            result[name] = glossary
        elif "qa" in low or "quality" in low or "check" in low:
            result[name] = qa_result
        elif "source" in low:
            result[name] = result["sources"]
        else:
            result[name] = None
            uncertainty.append(f"contract field '{name}' has no direct artifact mapping")
    return result


def write_outputs(out_dir, result, document_md, units_payload=None, qa_result=None):
    os.makedirs(out_dir, exist_ok=True)
    paths = {}
    paths["result.json"] = os.path.join(out_dir, "result.json")
    with open(paths["result.json"], "w", encoding="utf-8") as handle:
        json.dump(result, handle, ensure_ascii=False, indent=2)
        handle.write("\n")
    paths["document.md"] = os.path.join(out_dir, "document.md")
    with open(paths["document.md"], "w", encoding="utf-8") as handle:
        handle.write(document_md)
    if qa_result is not None:
        paths["qa_report.json"] = os.path.join(out_dir, "qa_report.json")
        with open(paths["qa_report.json"], "w", encoding="utf-8") as handle:
            json.dump(qa_result, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    if units_payload is not None:
        paths["units.json"] = os.path.join(out_dir, "units.json")
        with open(paths["units.json"], "w", encoding="utf-8") as handle:
            json.dump(units_payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
    try:
        import render as render_mod

        units = list((units_payload or {}).get("units") or [])
        translations = {record.get("unit_id"): record for record in (result.get("translation") or [])
                        if isinstance(record, dict) and record.get("unit_id")}
        if units:
            paths["units.svg"] = os.path.join(out_dir, "units.svg")
            with open(paths["units.svg"], "w", encoding="utf-8") as handle:
                handle.write(render_mod.unit_strip_svg(units, translations, qa_result))
        glossary = result.get("glossary") or {}
        if glossary.get("terms"):
            paths["glossary.svg"] = os.path.join(out_dir, "glossary.svg")
            with open(paths["glossary.svg"], "w", encoding="utf-8") as handle:
                handle.write(render_mod.glossary_svg(glossary, units, qa_result))
    except Exception:
        pass
    return paths
