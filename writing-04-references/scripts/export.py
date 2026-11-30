"""Turn the pipeline state into result.json plus the reviewer-facing artefacts."""
from __future__ import annotations

import hashlib
import json
import os
import re

import figures
import manuscript as ms
import report
import styles

FIELD_KEYS = {
    "self_report": "self_report", "rubric": "rubric_evidence",
    "completeness": "contract_completeness", "qa": "qa",
    "revised": "revised_markdown", "manuscript": "revised_markdown", "document": "revised_markdown",
    "markdown": "revised_markdown", "reference": "references", "bibliograph": "references",
    "list": "references", "dedupe": "dedupe", "duplicate": "dedupe", "merge": "dedupe",
    "citation": "citation_map", "map": "citation_map", "verif": "verification",
    "support": "verification", "change": "changes", "edit": "changes", "uncertain": "uncertainty",
    "limit": "uncertainty", "source": "sources", "provenance": "sources", "status": "status",
    "stat": "stats", "count": "stats", "number": "numbering",
}


def _digest(text):
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _contract_mapping(mode, spec):
    mapping = {}
    if mode == "fields" and isinstance(spec, list):
        for field in spec:
            name = str(field)
            for needle, key in FIELD_KEYS.items():
                if needle in name.lower():
                    mapping[name] = key
                    break
            else:
                mapping[name] = None
    return mapping


def reference_payload(numbering, works_by_id):
    payload = []
    for item in numbering:
        work = works_by_id.get(item["work_id"]) or {}
        payload.append({
            "number": item["number"],
            "old_number": item.get("old_number"),
            "work_id": item["work_id"],
            "title": work.get("title"),
            "authors": [a.get("name") for a in (work.get("authors") or [])],
            "year": work.get("year"),
            "container": work.get("container"),
            "volume": work.get("volume"),
            "issue": work.get("issue"),
            "pages": work.get("pages"),
            "doi": work.get("doi"),
            "type": work.get("type"),
            "rendered": item.get("rendered"),
            "merged_from": work.get("merged_from") or [],
            "field_choices": work.get("field_choices") or {},
        })
    return payload


def citation_payload(verdicts):
    return [{"sid": v["sid"], "section": v["section"], "status": v["status"],
             "work_ids": v["work_ids"], "score": v["score"],
             "shared_terms": v["shared_terms"], "polarity": v.get("polarity"),
             "text": v["text"]} for v in verdicts]


def dedupe_payload(cluster):
    stats = cluster.get("stats") or {}
    works = cluster.get("works") or []
    records = stats.get("records")
    if not records:
        records = sum(len(work.get("merged_from") or []) for work in works) or len(works)
    return {
        "records": records,
        "works": len(works),
        "merges": [{"rules": m.get("rules"), "work_id": m.get("work_id"),
                    "members": m.get("members"),
                    "evidence": m.get("evidence")}
                   for m in cluster.get("merges", [])],
        "refused": cluster.get("refused", []),
        "stats": stats,
    }


def build_result(case, contract_mode, contract_spec, parsed, rewritten, works_by_id,
                 cluster, numbering, verification, qa_result, changes, task_text, papers=None):
    mapping = _contract_mapping(contract_mode, contract_spec)
    uncertainty = []
    for issue in qa_result["issues"]:
        if issue.get("severity") in ("high", "medium"):
            uncertainty.append(f'{issue["kind"]}: {issue.get("detail") or issue.get("work_id") or ""}'.strip())
    if verification["summary"]["doi_not_checked"]:
        uncertainty.append(f'{verification["summary"]["doi_not_checked"]} DOI(s) were only checked '
                           f'structurally (offline); resolution needs --online')
    payload = {
        "case_id": (case or {}).get("case_id") or "unknown-case",
        "task": {"contract_mode": contract_mode, "fields": sorted(mapping)},
        "status": "ok" if qa_result["summary"]["passed"] else "partial",
        "revised_markdown": rewritten,
        "references": reference_payload(numbering, works_by_id),
        "citation_map": citation_payload(verification["verdicts"]),
        "dedupe": dedupe_payload(cluster),
        "verification": verification["summary"],
        "numbering": [{"number": item["number"], "old_number": item.get("old_number"),
                       "work_id": item["work_id"]} for item in numbering],
        "changes": changes,
        "stats": {"blocks": len(parsed["blocks"]), "sentences": len(parsed["sentences"]),
                  "references": len(numbering), "works": len(works_by_id),
                  "characters": len(rewritten)},
        "sources": [{"section": sentence["section"], "sid": sentence["sid"],
                     "block_id": sentence["block_id"], "char_start": sentence["char_start"],
                     "char_end": sentence["char_end"], "text_sha256": _digest(sentence["text"])}
                    for sentence in parsed["sentences"] if sentence["has_citation"]],
        "qa": qa_result["summary"],
        "uncertainty": uncertainty[:40],
        "notes": ["Rendering follows GB/T 7714—2015 unless the case asks for APA 7.",
                  "Merges record which record each field came from; refusals record why."],
        "artifacts": {"revised_markdown": "revised.md", "citation_map": "citation_map.svg",
                      "numbering": "numbering.svg", "dedupe": "dedupe.svg",
                      "qa_report": "qa_report.json", "changes": "changes.json",
                      "evidence_index": "evidence_index.md"},
    }
    for field, key in mapping.items():
        if key is None:
            payload[field] = None
        else:
            payload[field] = payload.get(key)

    # reviewer-facing evidence derived from this run, then the contract audit that turns
    # every null or empty field into an explicit, reasoned entry
    payload["rubric_evidence"] = report.rubric_evidence(parsed, works_by_id, cluster, numbering,
                                                       verification, changes)
    payload["artifacts"]["self_report"] = "self_report.md"
    payload["artifacts"]["change_rationale"] = "revised.md"
    payload["self_report_markdown"] = report.self_report(payload, parsed, works_by_id, cluster,
                                                         numbering, verification, qa_result)
    rows = report.contract_audit(mapping, payload)
    payload["contract_completeness"] = rows
    uncertainty.extend(report.contract_uncertainty(rows))
    payload["uncertainty"] = uncertainty[:60]
    # re-render now that the audit rows and the final uncertainty list exist
    payload["self_report_markdown"] = report.self_report(payload, parsed, works_by_id, cluster,
                                                         numbering, verification, qa_result)
    for field, key in mapping.items():
        if key == "self_report":
            payload[field] = payload["self_report_markdown"]

    table = report.rationale_table(changes, works_by_id, numbering)
    if table and (rewritten or "").strip():
        payload["revised_markdown"] = rewritten.rstrip("\n") + "\n" + table
    return payload


def evidence_index_md(payload, works_by_id, numbering):
    lines = ["# Evidence index", "",
             "Every claim in `revised.md` that carries a citation, with the work it points at and "
             "the lexical support score used by the checker.", "",
             "| sentence | section | status | score | cited work |", "|---|---|---|---|---|"]
    for item in payload["citation_map"]:
        work = (works_by_id.get(item["work_ids"][0]) or {}) if item["work_ids"] else {}
        lines.append(f'| {item["sid"]} | {item["section"]} | {item["status"]} | '
                     f'{item["score"]:.2f} | {(work.get("title") or "—")[:60]} |')
    lines += ["", "## Reference list as rendered", ""]
    for item in numbering:
        lines.append(f'{item["number"]}. {item.get("rendered", "")}')
    lines.append("")
    return "\n".join(lines)


def write_outputs(out_dir, payload, parsed, numbering, works_by_id, qa_result, changes,
                  cluster, records):
    os.makedirs(out_dir, exist_ok=True)
    paths = {}

    def write(name, text):
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        paths[name] = path

    write("result.json", json.dumps(payload, ensure_ascii=False, indent=2))
    write("revised.md", payload["revised_markdown"])
    write("self_report.md", payload["self_report_markdown"])
    write("qa_report.json", json.dumps(qa_result, ensure_ascii=False, indent=2))
    write("changes.json", json.dumps(changes, ensure_ascii=False, indent=2))
    write("reference_list.txt", "\n".join(item["rendered"] for item in numbering))
    write("evidence_index.md", evidence_index_md(payload, works_by_id, numbering))
    write("citation_map.svg", figures.citation_map_svg(parsed, payload_verdicts(payload)))
    write("numbering.svg", figures.numbering_svg(numbering, works_by_id))
    write("dedupe.svg", figures.dedupe_svg(cluster, records, works_by_id))
    return paths


def payload_verdicts(payload):
    return [{"sid": item["sid"], "status": item["status"], "work_ids": item["work_ids"],
             "text": item["text"]} for item in payload["citation_map"]]
