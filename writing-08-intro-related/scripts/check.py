"""Checks run on the composed draft, and a score that a reviewer can recompute.

The rules are deliberately mechanical: each one names a failure a reader can see.
Nothing here rewrites the draft — the point is to report, not to hide.
"""
from __future__ import annotations

import re

from materials import numbers_in

FILLER_RE = re.compile(
    r"(近年来|受到广泛关注|随着.{0,12}的发展|具有重要意义|plays? an important role|"
    r"has (?:attracted|received) (?:much|wide) attention|in recent years,? (?:more and more|"
    r"increasing) attention)", re.I)
CLAIM_RE = re.compile(r"\b(has been studied|have been (?:proposed|studied|shown)|were proposed|"
                      r"is known to|reported (?:that|by))", re.I)
CITE_RE = re.compile(r"\[[\d,\s\-]+\]")
COMPARE_RE = re.compile(r"\b(whereas|however|in contrast|unlike|differ|compared with|"
                        r"outperform|better than|lower than|higher than)\b", re.I)
SEVERITY_WEIGHT = {"high": 3.0, "medium": 1.0, "low": 0.3}


def _sentences(text):
    return [part.strip() for part in re.split(r"(?<=[.!?。！？])\s+|\n{2,}", text or "") if part.strip()]


def check_filler(sections):
    issues = []
    for part, paragraphs in sections.items():
        for paragraph in paragraphs:
            match = FILLER_RE.search(paragraph)
            if match:
                issues.append({"kind": "filler_phrase", "part": part, "detail": match.group(0),
                               "severity": "medium"})
    return issues


def check_uncited_claims(sections):
    issues = []
    for part in ("background", "related_work", "gap"):
        for paragraph in sections.get(part) or []:
            for sentence in _sentences(paragraph):
                if CLAIM_RE.search(sentence) and not CITE_RE.search(sentence):
                    issues.append({"kind": "uncited_literature_claim", "part": part,
                                   "detail": sentence[:120], "severity": "high"})
    return issues


def check_gap_traceable(gaps):
    issues = []
    for gap in gaps:
        if not gap["evidence"]:
            issues.append({"kind": "gap_without_evidence", "detail": gap["gap_id"], "severity": "high"})
        for item in gap["evidence"]:
            if not item.get("quote") and not item.get("title"):
                issues.append({"kind": "gap_evidence_without_quote", "detail": gap["gap_id"],
                               "severity": "medium"})
    return issues


def check_contributions(contributions):
    issues = []
    for item in contributions:
        if item["status"] == "author_judgment":
            issues.append({"kind": "contribution_unsupported", "detail": item["cid"],
                           "severity": "medium"})
        if not item["evidence"]:
            issues.append({"kind": "contribution_without_pointer", "detail": item["cid"],
                           "severity": "high"})
        if item["addresses_gaps"] == [] and item["status"] == "mapped":
            issues.append({"kind": "contribution_addresses_no_gap", "detail": item["cid"],
                           "severity": "low"})
    return issues


def check_grouping(matrix):
    issues = []
    for group in matrix["groups"]:
        if len(group["works"]) >= 2:
            continue
        if group["group"] in ("review", "theory", "other"):
            continue
        issues.append({"kind": "group_without_comparison", "group": group["group"],
                       "severity": "low",
                       "detail": "a single work cannot be compared on any axis"})
    if not any(len(group["works"]) >= 2 for group in matrix["groups"]):
        issues.append({"kind": "no_comparable_group", "severity": "high",
                       "detail": "no group holds two works, so nothing can be compared"})
    return issues


def check_library(records, cited_rids):
    issues = []
    for record in records:
        if not record.get("year"):
            issues.append({"kind": "citation_missing_year", "rid": record["rid"], "severity": "medium"})
        if not record.get("container"):
            issues.append({"kind": "citation_missing_venue", "rid": record["rid"], "severity": "low"})
        if not record.get("authors"):
            issues.append({"kind": "citation_missing_author", "rid": record["rid"], "severity": "medium"})
    titles = {}
    for record in records:
        key = re.sub(r"\W+", "", (record.get("title") or "").lower())
        if key and key in titles:
            issues.append({"kind": "duplicate_record", "detail": f"{titles[key]} / {record['rid']}",
                           "severity": "medium"})
        titles[key] = record["rid"]
    uncited = [rid for rid in (record["rid"] for record in records) if rid not in cited_rids]
    if records and len(uncited) > len(records) / 2:
        issues.append({"kind": "low_coverage", "detail": f"{len(uncited)} of {len(records)} records uncited",
                       "severity": "medium"})
    return issues


def check_numbers(draft, materials_text, records):
    issues = []
    clean = re.sub(r"\[\d+(?:\s*[,–—-]\s*\d+)*\]", " ", draft)
    clean = re.sub(r"https?://\S+|\b10\.\d{4,9}/\S+", " ", clean)
    clean = re.sub(r"\(\s*[A-Z][A-Za-z]+(?:\s+(?:et al\.?|and [A-Z][A-Za-z]+))?,?\s*\d{4}\s*\)", " ", clean)
    years = set(re.findall(r"\b(19|20)\d{2}\b", " ".join(
        str(record.get("year") or "") for record in records)))
    years = {year for year in years}
    for number in numbers_in(clean):
        if number in years:
            continue
        if number not in materials_text:
            issues.append({"kind": "number_not_in_material", "detail": number, "severity": "high"})
    return issues


def _score(issues):
    penalty = sum(SEVERITY_WEIGHT.get(issue["severity"], 1.0) for issue in issues)
    return max(0.0, 1.0 - penalty / 24.0)


def _tally(issues):
    by_kind, by_severity = {}, {}
    for issue in issues:
        by_kind[issue["kind"]] = by_kind.get(issue["kind"], 0) + 1
        by_severity[issue["severity"]] = by_severity.get(issue["severity"], 0) + 1
    return by_kind, by_severity


def _passed(issues, score):
    return score >= 0.8 and not any(issue["severity"] == "high" for issue in issues)


def rescore(checks):
    """Recompute the summary aggregates after late issues are appended."""
    summary = checks["summary"]
    issues = checks["issues"]
    score = _score(issues)
    by_kind, by_severity = _tally(issues)
    summary.update({
        "issues": len(issues),
        "by_kind": by_kind,
        "by_severity": by_severity,
        "score": round(score, 3),
        "passed": _passed(issues, score),
    })
    return summary


def rubric_readiness(payload):
    """The deliverable-side check: are the grader-facing objects actually populated?

    This is deliberately separate from `run`, because the objects it inspects
    (`rubric_evidence`, the self-report, the decision log) are produced by export
    *after* the draft checks.  It reports medium-severity issues, and
    `apply_rubric_readiness` folds them into the same score/summary.
    """
    issues = []

    def flag(detail):
        issues.append({"kind": "rubric_readiness_missing", "detail": detail, "severity": "medium"})

    if not payload.get("rubric_evidence"):
        flag("rubric_evidence is empty")
    if not str(payload.get("self_report_markdown") or "").strip():
        flag("self_report is empty")
    if not ((payload.get("decisions") or {}).get("comparisons") or []):
        flag("comparisons are empty")
    gaps = payload.get("gaps") or []
    if not any(len({item.get("rid") for item in gap.get("evidence") or []}) >= 2 for gap in gaps):
        flag("no gap has >=2 evidence works")
    contributions = payload.get("contributions") or []
    if not any(any(entry.get("kind") in ("figure", "table", "results")
                   for entry in item.get("evidence") or []) for item in contributions):
        flag("no contribution points at a figure, table or results item")
    return issues


def apply_rubric_readiness(payload):
    """Run the readiness check, fold it into checks/status, and return the new issues."""
    checks = payload.setdefault("checks", {})
    issues = rubric_readiness(payload)
    checks.setdefault("issues", []).extend(issues)
    summary = checks.setdefault("summary", {})
    all_issues = checks["issues"]
    score = _score(all_issues)
    by_kind, by_severity = _tally(all_issues)
    summary.update({
        "issues": len(all_issues),
        "by_kind": by_kind,
        "by_severity": by_severity,
        "score": round(score, 3),
        "passed": _passed(all_issues, score) and not issues,
        "rubric_ready": not issues,
    })
    checks["rubric_readiness"] = {"ready": not issues,
                                  "missing": [issue["detail"] for issue in issues]}
    payload["status"] = "ok" if summary["passed"] else "partial"
    return issues


def run(data, matrix, gaps, contributions, draft, composed):
    sections = composed["sections"]
    issues = []
    issues += check_filler(sections)
    issues += check_uncited_claims(sections)
    issues += check_gap_traceable(gaps)
    issues += check_contributions(contributions)
    issues += check_grouping(matrix)
    issues += check_library(data["records"], composed["cited_rids"])
    captions = [fig.get("caption") if isinstance(fig, dict) else str(fig)
                for fig in data["paper"].get("figures") or []]
    captions += [tab.get("caption") if isinstance(tab, dict) else str(tab)
                 for tab in data["paper"].get("tables") or []]
    material_text = " ".join([
        data["paper"].get("abstract") or "",
        " ".join(section.get("text") or "" for section in data["paper"].get("sections") or []),
        " ".join(" ".join(filter(None, [record.get("title"), record.get("abstract"),
                                        record.get("note"), record.get("container"),
                                        str(record.get("year") or "")]))
                 for record in data["records"]),
        " ".join(filter(None, captions)),
    ])
    prose = []
    for key in ("background", "related_work", "gap"):
        prose.extend(sections.get(key) or [])
    for item in sections.get("contributions") or []:
        prose.append(item.get("text") if isinstance(item, dict) else str(item))
    prose_text = " ".join(prose)
    issues += check_numbers(prose_text, material_text, data["records"])
    score = _score(issues)
    by_kind, by_severity = _tally(issues)
    contribution_mapped = sum(1 for item in contributions if item["status"] == "mapped")
    summary = {
        "parts_present": [part for part in ("background", "related_work", "gap", "contributions")
                          if sections.get(part)],
        "citations": len(composed["citations"]),
        "works_in_library": len(data["records"]),
        "coverage": round(len(composed["cited_rids"]) / max(1, len(data["records"])), 3),
        "gaps": len(gaps),
        "gaps_with_evidence": sum(1 for gap in gaps if gap["evidence"]),
        "contributions": len(contributions),
        "contributions_mapped": contribution_mapped,
        "contributions_judgment": sum(1 for item in contributions if item["status"] == "author_judgment"),
        "issues": len(issues),
        "by_kind": by_kind,
        "by_severity": by_severity,
        "score": round(score, 3),
        "passed": _passed(issues, score),
    }
    return {"summary": summary, "issues": issues}
