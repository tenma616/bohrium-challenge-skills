"""Write the deliverables: the draft, the evidence index, the figures, result.json."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

import figures
import library as lib
import report as report_mod
import styles

FIELD_MAP = [
    (r"intro(duction)?|background|opening", "introduction"),
    (r"related|prior|literature|state of the art", "related_work"),
    (r"gap|novelty|motivation", "gap"),
    (r"contribut|novelty statement|our work", "contributions"),
    (r"refer|bibliograph|cite|citation", "references"),
    (r"evidence|sourc|trace|proof", "evidence"),
    (r"uncertain|limit|risk|open", "uncertainty"),
    (r"draft|manuscript|text|output", "draft"),
    (r"check|qa|quality", "checks"),
    (r"group|cluster|taxonom|comparison", "matrix"),
]


def _sha(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def contract_mapping(contract):
    fields = (contract or {}).get("fields") or []
    mapping = {}
    for field in fields:
        target = "draft"
        for pattern, name in FIELD_MAP:
            if re.search(pattern, field, re.I):
                target = name
                break
        mapping[field] = target
    return mapping


def build_result(data, matrix, gaps, contributions, composed, checks, artifacts, decisions=None):
    paper = data["paper"] or {}
    cited = composed["citations"]
    sections = composed["sections"]
    gap_payload = [{
        "gap_id": gap["gap_id"], "kind": gap["kind"], "statement": gap["statement"],
        "derivation": gap.get("derivation", ""),
        "why": gap.get("derivation", ""),
        "evidence": [{"rid": item["rid"], "label": item["label"], "quote": item.get("quote", "")}
                     for item in gap["evidence"]],
        "addressed_by": [c["cid"] for c in contributions if gap["gap_id"] in c["addresses_gaps"]],
    } for gap in gaps]
    contributions_payload = [{
        "cid": item["cid"], "text": item["text"], "status": item["status"],
        "evidence": [{"kind": entry["kind"], "id": entry["id"], "label": entry.get("label", "")}
                     for entry in item["evidence"]],
        "numbers": item["numbers"], "scope": item["scope"],
        "addresses_gaps": item["addresses_gaps"],
    } for item in contributions]
    mapping = contract_mapping(data.get("contract"))
    payload = {
        "case_id": data["case_id"],
        "task": "introduction and related work",
        "status": "ok" if checks["summary"]["passed"] else "partial",
        "language": data.get("language"),
        "document": {
            "title": composed["title"],
            "parts": checks["summary"]["parts_present"],
            "words": len(re.findall(r"\S+", composed["draft_markdown"])),
        },
        "draft": {"markdown": composed["draft_markdown"], "sections": sections},
        "matrix": {
            "groups": [{"group": group["group"], "label": group["label"], "works": group["works"]}
                       for group in matrix["groups"]],
            "works": matrix["works"], "coverage": matrix["coverage"],
        },
        "gaps": gap_payload,
        "contributions": contributions_payload,
        "citations": cited,
        "references": {"style": "gbt7714", "list": composed["reference_list"]},
        "evidence": {
            "records": len(data["records"]),
            "files": data["files"],
            "cited_works": len(cited),
            "uncited_works": [{"rid": rid, "reason": "not needed by any drafted statement"}
                              for rid in composed["uncited_rids"]],
        },
        "checks": checks,
        "artifacts": artifacts,
        "uncertainty": [],
        "notes": [],
        "contract": {"mode": "fields" if mapping else "none", "mapping": mapping},
    }
    if "review" in (data["case"].get("venue") or "").lower():
        payload["notes"].append("venue supplied by the case; formatting follows GB/T 7714 for references.")
    for record in data["records"]:
        if record.get("issues"):
            for issue in record["issues"]:
                if issue.get("severity") == "high":
                    payload["uncertainty"].append({
                        "topic": "citation metadata", "rid": record["rid"],
                        "detail": f"{issue.get('kind')}: {issue.get('field') or issue.get('detail')}",
                        "action": "kept as exported; not corrected by the skill"})
    if not any(gap["addressed_by"] for gap in gap_payload):
        payload["uncertainty"].append({"topic": "gap closure", "detail":
                                       "no gap is mapped to a contribution; the draft says so instead of claiming closure"})
    payload["contract_fields"] = {}
    for field, target in mapping.items():
        if field in payload:
            payload["contract_fields"][field] = _field_value(target, sections, composed, payload, checks)
            payload["uncertainty"].append({
                "topic": "contract field name", "field": field,
                "detail": "the case asked for this field name; the structured value lives in "
                          "contract_fields so the analytical objects keep their names",
            })
            continue
        if target == "introduction":
            payload[field] = "\n\n".join(sections["background"] + sections["gap"])
        elif target == "related_work":
            payload[field] = "\n\n".join(sections["related_work"])
        elif target == "gap":
            payload[field] = "\n\n".join(sections["gap"])
        elif target == "contributions":
            payload[field] = sections["contributions"]
        elif target == "references":
            payload[field] = composed["reference_list"]
        elif target == "evidence":
            payload[field] = payload["evidence"]
        elif target == "uncertainty":
            payload[field] = payload["uncertainty"]
        elif target == "checks":
            payload[field] = checks
        elif target == "matrix":
            payload[field] = payload["matrix"]
        else:
            payload[field] = composed["draft_markdown"]
    payload["decisions"] = decisions or {}
    payload.update(report_mod.build(data, matrix, gaps, contributions, composed, checks, payload))
    return payload


def _field_value(target, sections, composed, payload, checks):
    if target == "introduction":
        return "\n\n".join(sections["background"] + sections["gap"])
    if target == "related_work":
        return "\n\n".join(sections["related_work"])
    if target == "gap":
        return "\n\n".join(sections["gap"])
    if target == "contributions":
        return sections["contributions"]
    if target == "references":
        return composed["reference_list"]
    if target == "evidence":
        return payload["evidence"]
    if target == "uncertainty":
        return payload["uncertainty"]
    if target == "checks":
        return checks
    if target == "matrix":
        return payload["matrix"]
    return composed["draft_markdown"]


def evidence_index(data, matrix, gaps, contributions, composed):
    lines = ["# Evidence index", "",
             "Every claim in the draft points back to a record, a figure, a table or a results item.",
             "", "## Gaps and their derivation", "",
             "| gap | kind | derived from | evidence | answered by |", "|---|---|---|---|---|"]
    for gap in gaps:
        evidence = "; ".join(f"{item['label']} ({item['rid']})" for item in gap["evidence"])
        answered = ", ".join(c["cid"] for c in contributions if gap["gap_id"] in c["addresses_gaps"]) or "—"
        lines.append(f"| {gap['gap_id']} | {gap['kind']} | {gap.get('derivation', '')} | {evidence} | {answered} |")
    lines += ["", "## Contributions and their evidence", "",
              "| contribution | status | points at | numbers | scope |", "|---|---|---|---|---|"]
    for item in contributions:
        pointer = "; ".join(f"{entry['kind']}:{entry['id']}" for entry in item["evidence"]) or "—"
        scope = item["scope"][0] if item["scope"] else "—"
        lines.append(f"| {item['cid']} | {item['status']} | {pointer} | "
                     f"{', '.join(item['numbers']) or '—'} | {scope} |")
    lines += ["", "## Library records", "",
              "| rid | year | title | group | cited |", "|---|---|---|---|---|"]
    for record in data["records"]:
        work = matrix["works"][record["rid"]]
        lines.append(f"| {record['rid']} | {record.get('year') or '—'} | {record.get('title', '')} | "
                     f"{work['group']} | {'yes' if record['rid'] in composed['cited_rids'] else 'no'} |")
    lines += ["", "## How to falsify this draft", "",
              "1. Pick a gap in section 3 and check the quoted sentence in the cited record.",
              "2. Pick a contribution and open the figure or table it points at.",
              "3. Search the draft for a number and confirm it appears in the material.",
              "4. Look for `[n]` markers on every sentence about other work.",
              "5. Run `python -m pytest tests -q` and `python tools/benchmark.py`."]
    return "\n".join(lines) + "\n"


def write_outputs(out_dir, payload, matrix, gaps, contributions, data, composed):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    artifacts = {}
    figures_map = {
        "matrix_svg": figures.matrix_svg(matrix),
        "gap_svg": figures.gap_svg(gaps, contributions),
        "contribution_svg": figures.contribution_svg(contributions),
        "coverage_svg": figures.coverage_svg(matrix, composed["cited_rids"],
                                             {record["rid"]: record for record in data["records"]}),
    }
    for name, svg in figures_map.items():
        (out / f"{name}.svg").write_text(svg, encoding="utf-8")
        artifacts[name] = f"{name}.svg"
    cited_records = [record for record in data["records"] if record["rid"] in composed["cited_rids"]]
    (out / "references.bib").write_text(styles.to_bibtex(cited_records) + "\n", encoding="utf-8")
    artifacts["references_bib"] = "references.bib"
    (out / "draft.md").write_text(composed["draft_markdown"], encoding="utf-8")
    artifacts["draft"] = "draft.md"
    (out / "evidence_index.md").write_text(evidence_index(data, matrix, gaps, contributions, composed),
                                           encoding="utf-8")
    artifacts["evidence_index"] = "evidence_index.md"
    (out / "gaps.json").write_text(json.dumps(payload["gaps"], ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "matrix.json").write_text(json.dumps(payload["matrix"], ensure_ascii=False, indent=2), encoding="utf-8")
    artifacts["gaps"] = "gaps.json"
    artifacts["matrix"] = "matrix.json"
    artifacts["self_report"] = "self_report.md"
    payload["artifacts"] = artifacts
    payload["hashes"] = {
        "draft_sha256": _sha(composed["draft_markdown"]),
        "records_sha256": _sha(json.dumps(data["records"], sort_keys=True, ensure_ascii=False)),
    }
    # Rebuild the self-report now that the artifact map is known.
    payload["self_report_markdown"] = report_mod.self_report(payload)
    (out / "self_report.md").write_text(payload["self_report_markdown"], encoding="utf-8")
    (out / "result.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return artifacts
