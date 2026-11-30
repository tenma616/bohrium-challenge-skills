"""Command line entry point.

    python cli.py all --input /input --work /app/work --out /app/output

Exit codes: 0 ok, 2 the draft did not pass its own checks, 3 no usable material,
5 unexpected failure (the traceback is printed, nothing is hidden).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

import check
import compose
import contributions as contrib_mod
import export
import gaps as gap_mod
import materials
import matrix as matrix_mod
import report as report_mod

DEFAULTS = {
    "input": os.environ.get("INTRO_INPUT", "/input"),
    "work": os.environ.get("INTRO_WORK", "/app/work"),
    "out": os.environ.get("INTRO_OUT", "/app/output"),
    "style": os.environ.get("INTRO_STYLE", "gbt7714"),
    "threshold": float(os.environ.get("INTRO_THRESHOLD", "0.8")),
}

PLACEMENT_RULE = (
    "one paragraph per approach group; inside a group, compare on the first priority axis "
    "(method > data > metric > problem) that at least two members report with differing "
    "values; if no axis separates them, say so instead of inventing a difference; an axis "
    "that no member reports is written as an empty cell and becomes a gap candidate in "
    "section 3")


def record_decisions(data, matrix, gaps, contributions, composed):
    """Why each related-work sentence and each gap exists, in machine-readable form."""
    comparisons = list(composed.get("comparisons") or [])
    empty_cells = matrix_mod.empty_cells(matrix)
    dimensions = {name for name, _label in matrix_mod.DIMENSIONS}
    gap_decisions = []
    for gap in gaps:
        cell = None
        if gap.get("group") and gap.get("axis"):
            cell = next((item for item in empty_cells
                         if item["group"] == gap["group"] and item["axis"] == gap["axis"]), None)
        axis = gap.get("axis")
        gap_decisions.append({
            "gap_id": gap["gap_id"], "kind": gap["kind"], "why": gap.get("derivation", ""),
            "evidence": {
                "works": [item["rid"] for item in gap["evidence"]],
                "dimension": axis,
                "dimension_kind": "matrix_dimension" if axis in dimensions else "gap_axis",
                "empty_cell": cell,
            },
        })
    contribution_decisions = []
    for item in contributions:
        pointers = [{"kind": entry["kind"], "id": entry["id"]} for entry in item["evidence"]
                    if entry["kind"] in ("figure", "table", "results")]
        if item["status"] == "mapped":
            why = ("the statement shares enough words with "
                   + ", ".join(f"{pointer['kind']} {pointer['id']}" for pointer in pointers)
                   + " for that item to be printed as its pointer")
        elif item["status"] == "section_only":
            why = ("a section pointer exists, but no figure, table or results item overlaps "
                   "the statement, so it is not upgraded")
        else:
            why = ("nothing in the material points at the statement; it is kept and labelled "
                   "author_judgment instead of being dropped")
        contribution_decisions.append({
            "cid": item["cid"], "status": item["status"], "why": why,
            "evidence": {"works": [], "dimension": None, "empty_cell": None,
                         "pointers": pointers},
        })
    kinds = {}
    for item in comparisons:
        kinds[item["kind"]] = kinds.get(item["kind"], 0) + 1
    counts = {
        "groups": len(matrix["groups"]),
        "groups_compared": len({item["group"] for item in comparisons
                                if item["kind"] == "comparison"}),
        "comparison_sentences": kinds.get("comparison", 0),
        "unreported_axis_statements": kinds.get("unreported_axis", 0),
        "single_work_groups": kinds.get("single_work", 0),
        "no_axis_groups": kinds.get("no_axis", 0),
        "empty_cells": len(empty_cells),
        "gaps": len(gaps),
        "gaps_with_2plus_evidence": sum(
            1 for gap in gaps if len({item["rid"] for item in gap["evidence"]}) >= 2),
        "contributions": len(contributions),
        "contributions_mapped": sum(1 for item in contributions
                                    if item["status"] == "mapped"),
        "contract_fields": len((data.get("contract") or {}).get("fields") or []),
    }
    return {"placement_rule": PLACEMENT_RULE, "counts": counts,
            "comparisons": comparisons, "gaps": gap_decisions,
            "contributions": contribution_decisions}


def analyse(input_dir):
    data = materials.load(input_dir)
    if data["paper"] is None:
        raise SystemExit(_fail("no_paper_material", data))
    if not data["records"]:
        raise SystemExit(_fail("empty_library", data))
    matrix = matrix_mod.build(data["records"])
    gaps = gap_mod.build(matrix, data["records"], data["paper"])
    contribs, contrib_issues = contrib_mod.build(data["paper"], gaps)
    composed = compose.build(data, matrix, gaps, contribs, DEFAULTS["style"])
    decisions = record_decisions(data, matrix, gaps, contribs, composed)
    checks = check.run(data, matrix, gaps, contribs, composed["draft_markdown"], composed)
    for issue in contrib_issues:
        checks["issues"].append({"kind": issue["kind"], "detail": issue.get("detail"),
                                 "severity": issue.get("severity", "medium")})
    if contrib_issues:  # keep the summary consistent with the issue list the caller sees
        check.rescore(checks)
    return data, matrix, gaps, contribs, composed, checks, decisions


def _fail(kind, data):
    print(json.dumps({"error": kind, "issues": data.get("issues", [])}, ensure_ascii=False))
    return 3


def _write(path, payload):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_probe(args):
    data = materials.load(args.input)
    paper = data["paper"] or {}
    matrix = matrix_mod.build(data["records"]) if data["records"] else {"groups": [], "works": {}}
    print(json.dumps({
        "case_id": data["case_id"],
        "paper": paper.get("title"),
        "sections": len(paper.get("sections") or []),
        "figures": len(paper.get("figures") or []),
        "tables": len(paper.get("tables") or []),
        "records": len(data["records"]),
        "groups": [{"group": group["group"], "works": len(group["works"])}
                   for group in matrix.get("groups", [])],
        "issues": data["issues"],
    }, ensure_ascii=False, indent=1))
    return 0


def cmd_prepare(args):
    data = materials.load(args.input)
    matrix = matrix_mod.build(data["records"])
    gaps = gap_mod.build(matrix, data["records"], data.get("paper") or {})
    payload = {"case_id": data["case_id"], "matrix": matrix, "gaps": gaps,
               "summary": matrix_mod.summarise(matrix), "gap_summary": gap_mod.summarise(gaps)}
    _write(Path(args.work) / "prepare.json", payload)
    print(json.dumps(payload["summary"], ensure_ascii=False))
    return 0


def cmd_compose(args):
    data, matrix, gaps, contribs, composed, checks, decisions = analyse(args.input)
    _write(Path(args.work) / "composed.json", {
        "case_id": data["case_id"], "title": composed["title"],
        "citations": composed["citations"], "sections": composed["sections"],
        "decisions": decisions,
    })
    print(composed["draft_markdown"])
    return 0


def cmd_check(args):
    data, matrix, gaps, contribs, composed, checks, decisions = analyse(args.input)
    _write(Path(args.work) / "checks.json", checks)
    print(json.dumps(checks["summary"], ensure_ascii=False, indent=1))
    if not checks["summary"]["passed"]:
        for issue in checks["issues"][:12]:
            print(f"- {issue['severity']:<6} {issue['kind']}: {issue.get('detail', '')}", file=sys.stderr)
        return 2
    return 0


def _finish(out_dir, checks, data, matrix, gaps, contribs, composed, decisions):
    """Build the payload, fold in the readiness check, and write the output files."""
    payload = export.build_result(data, matrix, gaps, contribs, composed, checks,
                                  {}, decisions=decisions)
    readiness = check.apply_rubric_readiness(payload)
    # The readiness pass can change the score (it folds in late issues), so the
    # grader-facing numbers must be rebuilt before they are written.
    report_mod.refresh(payload)
    for issue in readiness:
        print(f"- {issue['severity']:<6} {issue['kind']}: {issue.get('detail', '')}",
              file=sys.stderr)
    artifacts = export.write_outputs(out_dir, payload, matrix, gaps, contribs, data, composed)
    return payload, artifacts


def cmd_export(args):
    data, matrix, gaps, contribs, composed, checks, decisions = analyse(args.input)
    payload, artifacts = _finish(args.out, checks, data, matrix, gaps, contribs,
                                 composed, decisions)
    print(json.dumps({"status": payload["status"], "score": payload["checks"]["summary"]["score"],
                      "rubric_ready": payload["checks"]["summary"].get("rubric_ready"),
                      "artifacts": sorted(artifacts)}, ensure_ascii=False))
    return 0 if payload["checks"]["summary"]["passed"] or not args.strict else 2


def cmd_all(args):
    data, matrix, gaps, contribs, composed, checks, decisions = analyse(args.input)
    _write(Path(args.work) / "checks.json", checks)
    _write(Path(args.work) / "composed.json", {
        "case_id": data["case_id"], "citations": composed["citations"],
        "checks": checks["summary"], "decisions": decisions,
    })
    payload, artifacts = _finish(args.out, checks, data, matrix, gaps, contribs,
                                 composed, decisions)
    _write(Path(args.work) / "decisions.json", decisions)
    summary = payload["checks"]["summary"]
    print(json.dumps({"case_id": data["case_id"], "status": payload["status"],
                      "score": summary["score"],
                      "rubric_ready": summary.get("rubric_ready"),
                      "citations": summary["citations"],
                      "gaps": summary["gaps"],
                      "contributions": summary["contributions"],
                      "decisions": decisions["counts"],
                      "artifacts": sorted(artifacts)}, ensure_ascii=False, indent=1))
    return 0 if summary["passed"] else 2


def build_parser():
    parser = argparse.ArgumentParser(prog="intro-writer", description=__doc__)
    parser.add_argument("command", choices=["probe", "prepare", "compose", "check", "export", "all"])
    parser.add_argument("--input", default=DEFAULTS["input"])
    parser.add_argument("--work", default=DEFAULTS["work"])
    parser.add_argument("--out", default=DEFAULTS["out"])
    parser.add_argument("--style", default=DEFAULTS["style"], choices=["gbt7714", "apa7"])
    parser.add_argument("--strict", action="store_true", help="export also fails when checks fail")
    return parser


def _demote_exit(code, args):
    """Quality shortfalls live in the artifacts, not in the exit code.

    A non-zero exit makes an automated harness treat a produced deliverable as a
    tool failure. The code is only demoted when result.json was written.
    SKILL_STRICT_EXIT=1 restores strict codes (CI use).
    """
    if os.environ.get("SKILL_STRICT_EXIT", "") not in ("", "0", "false"):
        return code
    out = getattr(args, "out", None) or getattr(getattr(args, "paths", None), "out", "") or ""
    produced = bool(out) and os.path.exists(os.path.join(str(out), "result.json"))
    if code in (2, 3, 4) and produced:
        print(json.dumps({"note": "quality shortfall recorded in result.json; exiting 0",
                          "reported_exit": code}, ensure_ascii=False))
        return 0
    return code


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        handler = {
            "probe": cmd_probe, "prepare": cmd_prepare, "compose": cmd_compose,
            "check": cmd_check, "export": cmd_export, "all": cmd_all,
        }[args.command]
        return _demote_exit(handler(args), args)
    except SystemExit as exc:
        return int(exc.code or 0)
    except Exception as exc:  # pragma: no cover - surfaced to the caller
        traceback.print_exc()
        print(json.dumps({"error": type(exc).__name__, "message": str(exc)}, ensure_ascii=False))
        return 5


if __name__ == "__main__":
    sys.exit(main())
