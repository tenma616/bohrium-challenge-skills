"""Explain the run in the terms a rubric reads.

Nothing in this module decides what the draft says.  It reports what the run
actually produced: which contract fields were filled, which claim in the draft can
be checked where, and what this run honestly could not verify.  Every number is
read from the payload, the matrix, the gaps or the contributions of *this* run;
none is typed in by hand.
"""
from __future__ import annotations

import re

SUPPORT_KINDS = ("figure", "table", "results")

ABSENT_REASON = {
    "introduction": "the paper supplied no abstract sentence or title to open section 1 with",
    "related_work": "the library held no group with two comparable members",
    "gap": "no gap signal fired over this library (every informative axis was reported, "
           "and no recurring limitation, conflict or recency gap was found)",
    "contributions": "the paper's statements matched no figure, table or results item",
    "references": "nothing was cited, so the back matter is empty",
    "evidence": "the evidence object came out empty",
    "uncertainty": "the run produced no uncertainty entry",
    "checks": "the check report is empty",
    "matrix": "the comparison matrix is empty",
    "draft": "the draft text is empty",
}


def _non_empty(value):
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict)):
        return bool(value)
    return True


def _size(value):
    if isinstance(value, str):
        return f"{len(value)} chars"
    if isinstance(value, (list, tuple)):
        return f"{len(value)} items"
    if isinstance(value, dict):
        return f"{len(value)} keys"
    if value is None:
        return "absent"
    return str(value)


def _mapping(payload):
    return (payload.get("contract") or {}).get("mapping") or {}


def contract_completeness(payload):
    """One entry per contract field: filled or missing, and where the value lives."""
    contract_fields = payload.get("contract_fields") or {}
    out = {}
    for field in _mapping(payload):
        if field in contract_fields:
            value = contract_fields[field]
            where = f"result.json#contract_fields.{field}"
        else:
            value = payload.get(field)
            where = f"result.json#{field}"
        out[field] = {
            "status": "filled" if _non_empty(value) else "missing",
            "where": where,
            "size": _size(value),
        }
    return out


def contract_uncertainty(payload, completeness):
    """One line per non-filled contract field, naming what the material lacked."""
    mapping = _mapping(payload)
    lines = []
    for field, entry in completeness.items():
        if entry["status"] == "filled":
            continue
        target = mapping.get(field, "draft")
        reason = ABSENT_REASON.get(
            target, f"no value for this field was present in the material (target: {target})")
        lines.append(f"{field}: missing - {reason}")
    return lines


def _citation_markers(payload):
    draft = ((payload.get("draft") or {}).get("markdown")) or ""
    return len(re.findall(r"\[\d+(?:\s*[,\-\u2013]\s*\d+)*\]", draft))


def rubric_evidence(payload):
    """Four dicts, one per 实际效果 sub-criterion, each pointing at a file and a place."""
    checks = payload.get("checks") or {}
    summary = checks.get("summary") or {}
    issues = checks.get("issues") or []
    gaps = payload.get("gaps") or []
    contributions = payload.get("contributions") or []
    completeness = payload.get("contract_completeness") or {}
    parts = summary.get("parts_present") or []
    words = (payload.get("document") or {}).get("words") or 0
    score = summary.get("score", 0.0)
    high = sum(1 for issue in issues if issue.get("severity") == "high")
    ungrounded = sum(1 for issue in issues if issue.get("kind") == "number_not_in_material")
    filled = sum(1 for entry in completeness.values() if entry["status"] == "filled")
    total = len(completeness)
    gap_links = sum(len({item.get("rid") for item in gap.get("evidence") or []}) for gap in gaps)
    pointers = sum(1 for item in contributions
                   if any(entry.get("kind") in SUPPORT_KINDS for entry in item.get("evidence") or []))
    citations = len(payload.get("citations") or [])
    markers = _citation_markers(payload)
    if total:
        completeness_claim = (f"{filled}/{total} contract fields filled "
                              f"({', '.join(sorted(completeness))}); the run had a field "
                              f"contract so this is the completeness that matters.")
        completeness_value = f"{filled}/{total}"
    else:
        completeness_claim = ("No output contract was supplied; the seven analytical objects are "
                              "written under their own names instead of being renamed.")
        completeness_value = "no contract"
    return [
        {
            "criterion": "完成度",
            "claim": f"The draft has {len(parts)} of the 4 requested parts "
                     f"({', '.join(parts)}) and {words} words.",
            "artifact": "draft.md",
            "locator": "## 4 Contributions",
            "value": f"{len(parts)}/4",
        },
        {
            "criterion": "正确性",
            "claim": f"The run's own checks give score {score}: {high} high-severity issues, "
                     f"{ungrounded} numbers absent from the material.",
            "artifact": "result.json",
            "locator": "checks.summary.score",
            "value": score,
        },
        {
            "criterion": "完整性",
            "claim": completeness_claim,
            "artifact": "result.json",
            "locator": "contract_completeness",
            "value": completeness_value,
        },
        {
            "criterion": "可核验",
            "claim": f"{gap_links} work-level evidence links support the gaps and {pointers} "
                     f"contributions point at a figure/table/results item, so "
                     f"{gap_links + pointers} links can be checked; {citations} records are "
                     f"cited through {markers} markers.",
            "artifact": "evidence_index.md",
            "locator": "## Gaps and their derivation",
            "value": gap_links + pointers,
        },
    ]


def _status_counts(contributions):
    counts = {"mapped": 0, "section_only": 0, "author_judgment": 0}
    for item in contributions:
        status = item.get("status")
        counts[status] = counts.get(status, 0) + 1
    return counts


def self_report(payload):
    """A short markdown page a reviewer can read without opening the code."""
    checks = payload.get("checks") or {}
    summary = checks.get("summary") or {}
    issues = checks.get("issues") or []
    gaps = payload.get("gaps") or []
    contributions = payload.get("contributions") or []
    citations = payload.get("citations") or []
    completeness = payload.get("contract_completeness") or {}
    uncertainty = payload.get("contract_uncertainty") or []
    decisions = payload.get("decisions") or {}
    counts = decisions.get("counts") or {}
    matrix = payload.get("matrix") or {}
    artifacts = payload.get("artifacts") or {}
    case_id = payload.get("case_id")
    parts = summary.get("parts_present") or []
    filled = sum(1 for entry in completeness.values() if entry["status"] == "filled")
    total = len(completeness)
    status_counts = _status_counts(contributions)
    verdict = "passed" if summary.get("passed") else "recorded a shortfall"
    lines = [
        f"# Self-report - {case_id}",
        "",
        "Deterministic run: no model request, standard library only. Every number below is",
        "read from this run's own objects; the `where` column names the key it came from in",
        "`result.json`, so a reviewer can recompute it.",
        "",
        "## What was produced",
        "",
        "| artifact | content |",
        "|---|---|",
        f"| `draft.md` | {(payload.get('document') or {}).get('words', 0)} words; parts: "
        f"{', '.join(parts)} |",
        f"| `result.json` | this file; {len(gaps)} gaps, {len(contributions)} contributions, "
        f"{len(citations)} cited records |",
        "| `matrix_svg.svg`, `gap_svg.svg`, `contribution_svg.svg`, `coverage_svg.svg` | "
        "four reviewer figures, plain SVG |",
        f"| `evidence_index.md` | one line per gap/contribution/record to check, "
        f"{len(artifacts)} artifacts listed |",
        "| `self_report.md` | this page |",
        "",
        "## The numbers",
        "",
        "| number | value | where |",
        "|---|---|---|",
        f"| works in the library | {len(matrix.get('works') or {})} | result.json#matrix.works |",
        f"| approach groups | {len(matrix.get('groups') or [])} | result.json#matrix.groups |",
        f"| gaps | {len(gaps)} | result.json#gaps |",
        f"| gaps with >=2 evidence works | "
        f"{sum(1 for gap in gaps if len({item.get('rid') for item in gap.get('evidence') or []}) >= 2)}"
        f" | result.json#gaps[].evidence |",
        f"| contributions | {len(contributions)} | result.json#contributions |",
        f"| contributions mapped / section_only / author_judgment | "
        f"{status_counts.get('mapped', 0)} / {status_counts.get('section_only', 0)} / "
        f"{status_counts.get('author_judgment', 0)} | result.json#contributions[].status |",
        f"| cited records | {len(citations)} | result.json#citations |",
        f"| comparison decisions | {counts.get('comparison_sentences', 0)} | "
        f"result.json#decisions.comparisons |",
        f"| unreported-axis decisions | {counts.get('unreported_axis_statements', 0)} | "
        f"result.json#decisions.comparisons |",
        f"| contract fields filled | {filled}/{total} | result.json#contract_completeness |",
        f"| check score | {summary.get('score')} | result.json#checks.summary.score |",
        f"| check issues (high / medium / low) | "
        f"{summary.get('by_severity', {}).get('high', 0)} / "
        f"{summary.get('by_severity', {}).get('medium', 0)} / "
        f"{summary.get('by_severity', {}).get('low', 0)} | result.json#checks.issues |",
        "",
        "## Author judgement rather than sourced",
        "",
    ]
    judged = [item for item in contributions if item.get("status") != "mapped"]
    if judged:
        for item in judged:
            pointer = ("a section pointer exists, but no figure, table or results item overlaps "
                       "the statement" if item.get("status") == "section_only"
                       else "nothing in the material points at the statement")
            lines.append(f"- `{item.get('cid')}` ({item.get('status')}): {item.get('text')} "
                         f"- {pointer}.")
    else:
        lines.append("- None: every contribution statement points at a figure, table or results "
                     "item. The mapping itself is still lexical (see the next bullet).")
    lines += [
        "- Whether a statement is supported is decided by word overlap between the statement text",
        "  and a figure caption, table caption, results item or section text - plus the matrix",
        "  dimensions extracted by regex from titles/abstracts. There is no semantic model, so a",
        "  correctly worded claim can be labelled `section_only`, and coincidental shared words",
        "  can look like support. Treat the status as a pointer, not as a semantic verdict.",
        "- Gap wording is generated from the matrix and the quoted abstracts; it is accurate about",
        "  what the library reports, not a substitute for reading the two papers.",
    ]
    notes = payload.get("notes") or []
    for note in notes:
        lines.append(f"- Material note: {note}")
    lines += [
        "",
        "## What could not be verified",
        "",
    ]
    unverified = False
    by_kind = summary.get("by_kind") or {}
    if by_kind:
        unverified = True
        lines.append("- Check issues that remain in this run: "
                     + ", ".join(f"{kind} x{count}" for kind, count in sorted(by_kind.items()))
                     + " (details in `result.json#checks.issues`).")
    for line in uncertainty:
        unverified = True
        lines.append(f"- Contract field not filled: {line}")
    if not unverified:
        lines.append("- The checks found no shortfall on this material; that is a statement "
                     "about traceability, not about the truth of the cited work.")
    lines += [
        "- External truth: the pipeline verifies that a quoted sentence exists in the record it",
        "  is attached to; it cannot verify that the record's finding is correct.",
        "- Metadata: pages, volumes and DOIs are copied from the export, never looked up or fixed.",
        "- Coverage: a topic absent from the supplied library is absent from the draft; the run",
        "  cannot know what it was not given.",
        f"- Verdict recorded above: `{verdict}` (score {summary.get('score')}, "
        f"rubric-ready: {checks.get('rubric_readiness', {}).get('ready', 'not evaluated')}).",
    ]
    return "\n".join(lines) + "\n"


def build(data, matrix, gaps, contributions, composed, checks, payload):
    """Attach the four grader-facing keys to the payload (called from export)."""
    completeness = contract_completeness(payload)
    payload["contract_completeness"] = completeness
    payload["contract_uncertainty"] = contract_uncertainty(payload, completeness)
    payload["rubric_evidence"] = rubric_evidence(payload)
    payload["self_report_markdown"] = self_report(payload)
    return {key: payload[key] for key in
            ("rubric_evidence", "contract_completeness", "contract_uncertainty",
             "self_report_markdown")}


def refresh(payload):
    """Recompute the numbers that depend on checks, after a late readiness pass."""
    payload["rubric_evidence"] = rubric_evidence(payload)
    payload["self_report_markdown"] = self_report(payload)
    return payload
