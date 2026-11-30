"""Invariant checks: the things a reviewer should be able to confirm in one pass."""
from __future__ import annotations

import re

import library as lb
import manuscript as ms

SEVERITY_WEIGHT = {"high": 3, "medium": 1, "low": 0.4}
TYPE_MARKER_RE = re.compile(r"\[(?:J|M|C|D|R|S|P|N|EB/OL|DB/OL|CP/DK|Z)\]")
APA_YEAR_RE = re.compile(r"\((?:19|20)\d{2}[a-z]?\)\.")


def check_numbering(parsed, numbering):
    issues = []
    numbers = [item["number"] for item in numbering]
    if len(set(numbers)) != len(numbers):
        issues.append({"kind": "duplicate_reference_numbers", "detail": numbers, "severity": "high"})
    if numbers != list(range(1, len(numbers) + 1)):
        issues.append({"kind": "numbering_not_contiguous", "detail": numbers, "severity": "high"})
    markers = sorted({int(number) for sentence in parsed["sentences"]
                      for marker in sentence["markers"]
                      for number in (marker.get("numbers") or []) if str(number).isdigit()})
    stale = [n for n in markers if int(n) > len(numbers)]
    if stale:
        issues.append({"kind": "marker_points_past_list", "detail": stale, "severity": "high"})
    return issues


def check_list_matches_markers(parsed, resolved, works_by_id, numbering):
    issues = []
    cited = {work_id for item in resolved for work_id in item["work_ids"]}
    listed = {item["work_id"] for item in numbering}
    for work_id in sorted(cited - listed):
        issues.append({"kind": "cited_but_not_listed", "work_id": work_id, "severity": "high"})
    for work_id in sorted(listed - cited):
        issues.append({"kind": "listed_but_not_cited", "work_id": work_id,
                       "detail": (works_by_id.get(work_id) or {}).get("title"),
                       "severity": "low"})
    return issues


def check_duplicate_entries(numbering, works_by_id):
    issues = []
    seen = {}
    for item in numbering:
        work = works_by_id.get(item["work_id"]) or {}
        key = (work.get("doi") or "").lower() or lb.norm_title(work.get("title") or "")
        if not key:
            continue
        if key in seen:
            issues.append({"kind": "duplicate_entry", "detail": [seen[key], item["work_id"]],
                           "severity": "high"})
        seen[key] = item["work_id"]
    return issues


def check_protected_spans(before, after):
    issues = []
    old_spans = ms.protected_spans(before)
    new_spans = ms.protected_spans(after)
    for kind in ("doi", "url", "figure_ref"):
        old = sorted(span["text"] for span in old_spans if span["kind"] == kind)
        new = sorted(span["text"] for span in new_spans if span["kind"] == kind)
        lost = [item for item in old if old.count(item) > new.count(item)]
        if lost:
            issues.append({"kind": f"protected_span_lost_{kind}", "lost": lost[:5],
                           "severity": "medium"})
    return issues


def check_reference_fields(numbering, works_by_id, style="gbt7714"):
    issues = []
    for item in numbering:
        work = works_by_id.get(item["work_id"]) or {}
        if not work.get("title"):
            issues.append({"kind": "reference_without_title", "work_id": item["work_id"],
                           "severity": "high"})
        if not work.get("year"):
            issues.append({"kind": "reference_without_year", "work_id": item["work_id"],
                           "severity": "medium"})
        if not work.get("authors"):
            issues.append({"kind": "reference_without_authors", "work_id": item["work_id"],
                           "severity": "medium"})
        if style == "gbt7714" and not TYPE_MARKER_RE.search(item.get("rendered", "")):
            issues.append({"kind": "missing_document_type_marker", "work_id": item["work_id"],
                           "detail": item.get("rendered", "")[:80], "severity": "low"})
        if style == "apa7" and not APA_YEAR_RE.search(item.get("rendered", "")):
            issues.append({"kind": "apa_year_not_parenthesised", "work_id": item["work_id"],
                           "detail": item.get("rendered", "")[:80], "severity": "medium"})
    return issues


def check_merge_decisions(cluster_result):
    issues = []
    for merge in cluster_result.get("merges", []):
        if not merge.get("rules") or not merge.get("evidence"):
            issues.append({"kind": "merge_without_basis", "detail": merge.get("work_id"),
                           "severity": "medium"})
    for refused in cluster_result.get("refused", []):
        if not (refused.get("reason") or refused.get("rationale")):
            issues.append({"kind": "refusal_without_reason", "detail": refused,
                           "severity": "low"})
    return issues


def run(parsed, rewritten_text, resolved, works_by_id, numbering, verification,
        cluster_result, style="gbt7714", threshold=0.8):
    issues = []
    issues += check_numbering(parsed, numbering)
    issues += check_list_matches_markers(parsed, resolved, works_by_id, numbering)
    issues += check_duplicate_entries(numbering, works_by_id)
    issues += check_protected_spans(parsed["text"], rewritten_text)
    issues += check_reference_fields(numbering, works_by_id, style)
    issues += check_merge_decisions(cluster_result)
    for issue in verification.get("issues", []):
        if issue.get("kind") in ("doi_unresolved", "citation_not_supporting_claim",
                                 "doi_malformed"):
            issues.append(issue)
    if verification["summary"]["support_rate"] < 0.6 and verification["summary"]["cited_sentences"]:
        issues.append({"kind": "low_support_rate",
                       "detail": verification["summary"]["support_rate"], "severity": "medium"})

    counts = {}
    for issue in issues:
        counts[issue["kind"]] = counts.get(issue["kind"], 0) + 1
    severity = {}
    penalty = 0.0
    for issue in issues:
        level = issue.get("severity", "medium")
        severity[level] = severity.get(level, 0) + 1
        penalty += SEVERITY_WEIGHT.get(level, 1)
    points = max(1, len(numbering) + max(1, verification["summary"]["cited_sentences"]))
    score = max(0.0, 1 - penalty / (3 * points))
    summary = {
        "references": len(numbering),
        "cited_sentences": verification["summary"]["cited_sentences"],
        "support_rate": verification["summary"]["support_rate"],
        "issues": len(issues),
        "by_kind": counts,
        "by_severity": severity,
        "score": round(score, 3),
        "threshold": threshold,
        "passed": score >= threshold and not severity.get("high"),
    }
    return {"summary": summary, "issues": issues}
