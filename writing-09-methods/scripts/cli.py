#!/usr/bin/env python3
"""Command line entry point for the Methods/Experiments writing skill.

    cli.py probe     --input /input --work /app/work
    cli.py prepare   --input /input --work /app/work          (alias: analyze)
    cli.py compose   --input /input --work /app/work
    cli.py check     --input /input --work /app/work --threshold 0.8
    cli.py export    --input /input --work /app/work --out /app/output
    cli.py all       --input /input --work /app/work --out /app/output

Exit codes
    0  the requested stages ran and self-check passed
    2  the products were written but self-check did not pass
    3  no usable material directory (missing, empty, or unreadable)
    5  unexpected exception (a short traceback is printed, nothing is hidden)

The pipeline is deterministic: it reads files, extracts facts with regular
expressions, and renders text and SVG.  No network call and no language model
is involved, so the same input always produces byte-identical products.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import check as check_module  # noqa: E402
import compose as compose_module  # noqa: E402
import conflicts as conflicts_module  # noqa: E402
import elements as elements_module  # noqa: E402
import export as export_module  # noqa: E402
import gaps as gaps_module  # noqa: E402
import materials as materials_module  # noqa: E402

STATE_FILE = "state.json"


# ---------------------------------------------------------------------------
# path resolution with honest fallbacks
# ---------------------------------------------------------------------------
def _resolve_dir(explicit, env_name, primary, fallbacks, create=False):
    """Return (path, source, degraded) choosing an existing dir where possible."""
    candidates = []
    if explicit:
        candidates.append((explicit, "flag"))
    else:
        env_value = os.environ.get(env_name)
        if env_value:
            candidates.append((env_value, "env:" + env_name))
        candidates.append((primary, "default"))
    degraded = False
    for value, source in list(candidates):
        directory = os.path.abspath(value)
        if create:
            try:
                os.makedirs(directory, exist_ok=True)
            except OSError:
                pass
        if os.path.isdir(directory):
            return directory, source, degraded
    # the requested path does not exist: try the local convenience fallbacks
    for value in fallbacks:
        directory = os.path.abspath(value)
        if create:
            try:
                os.makedirs(directory, exist_ok=True)
            except OSError:
                continue
        if os.path.isdir(directory):
            return directory, "fallback:" + value, True
    # still nothing: return the requested path so the caller can report it
    return os.path.abspath(candidates[0][0]), candidates[0][1], True


def _state_path(work_dir):
    return os.path.join(work_dir, STATE_FILE)


def _load_state(work_dir):
    path = _state_path(work_dir)
    if not os.path.isfile(path):
        return {}
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, ValueError):
        return {}


def _save_state(work_dir, state):
    os.makedirs(work_dir, exist_ok=True)
    path = _state_path(work_dir)
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(state, handle, ensure_ascii=False)
        handle.write("\n")
    return path


def _load_materials(input_dir):
    return materials_module.load(input_dir)


def _has_materials(materials_state):
    return bool(materials_state.get("exists")) and bool(materials_state.get("files"))


# ---------------------------------------------------------------------------
# stages
# ---------------------------------------------------------------------------
def stage_probe(materials_state):
    by_kind = {}
    for entry in materials_state.get("files") or []:
        by_kind.setdefault(entry.get("kind"), []).append(entry.get("rel"))
    fields = [field.get("name") if isinstance(field, dict) else field
              for field in (materials_state.get("contract") or {}).get("fields") or []]
    return {
        "case_id": materials_state.get("case_id"),
        "language": materials_state.get("language"),
        "input_dir": materials_state.get("input_dir"),
        "files": len(materials_state.get("files") or []),
        "by_kind": {kind: len(values) for kind, values in sorted(by_kind.items())},
        "contract_fields": fields,
        "issues": materials_state.get("issues") or [],
        "notes": materials_state.get("notes") or [],
    }


def stage_prepare(materials_state):
    parsed = elements_module.extract(materials_state)
    conflicts = conflicts_module.detect(materials_state, parsed)
    gap_state = gaps_module.detect(materials_state, parsed, conflicts)
    return parsed, conflicts, gap_state


def stage_compose(materials_state, parsed, conflict_state, gap_state):
    return compose_module.compose(materials_state, parsed, conflict_state, gap_state)


def stage_check(materials_state, parsed, conflict_state, composition, threshold):
    return check_module.run(materials_state, parsed, conflict_state, composition, threshold)


# ---------------------------------------------------------------------------
# reporting
# ---------------------------------------------------------------------------
def _print_materials(materials_state, probe):
    print("input      : %s" % probe["input_dir"])
    print("materials  : %d file(s) -> %s" % (probe["files"], ", ".join("%s=%d" % item for item in probe["by_kind"].items())))
    print("case_id    : %s" % probe["case_id"])
    print("language   : %s" % probe["language"])
    print("contract   : %d field(s): %s" % (len(probe["contract_fields"]), ", ".join(probe["contract_fields"])))
    for issue in (materials_state.get("issues") or [])[:8]:
        print("issue      : [%s] %s" % (issue.get("kind"), issue.get("detail")))


def _print_analysis(parsed, conflict_state, gap_state):
    summary = elements_module.summary(parsed, elements_module.coverage(parsed, conflict_state))
    print("elements   : %d step(s), %d parameter(s), %d dataset fact(s), %d baseline(s), %d limitation(s)"
          % (summary["steps"], summary["params"], summary["datasets"], summary["baselines"], summary["limits"]))
    print("coverage   : %.3f (%d/%d required fields filled)"
          % (summary["coverage_overall"], summary["coverage_filled"], summary["coverage_required"]))
    counts = (conflict_state or {}).get("counts") or {}
    print("conflicts  : %d total (value_conflict=%d, condition_mixup=%d, number_without_source=%d, high=%d)"
          % (counts.get("total", 0), counts.get("value_conflict", 0), counts.get("condition_mixup", 0),
             counts.get("number_without_source", 0), counts.get("high", 0)))
    gap_counts = (gap_state or {}).get("counts") or {}
    print("gaps       : %d total (high=%d)" % (gap_counts.get("total", 0), gap_counts.get("high", 0)))


def _print_composition(composition):
    print("methods    : %d chars, %d lines" % (
        len(composition.get("methods_markdown") or ""), (composition.get("methods_markdown") or "").count("\n")))
    print("experiments: %d chars, %d lines" % (
        len(composition.get("experiments_markdown") or ""), (composition.get("experiments_markdown") or "").count("\n")))
    print("markers    : %d source/calc/conflict marker(s); conflict markers: %d; filler hits: %d"
          % (composition.get("marker_count", 0), composition.get("conflict_count", 0), len(composition.get("filler_hits") or [])))


def _print_check(check_state):
    summary = (check_state or {}).get("summary") or {}
    counts = summary.get("counts") or {}
    print("self-check : score=%.4f passed=%s threshold=%s high=%s medium=%s low=%s"
          % (summary.get("score", 0.0), summary.get("passed"), summary.get("threshold"),
             counts.get("high", 0), counts.get("medium", 0), counts.get("low", 0)))
    for issue in (summary.get("issues") or [])[:12]:
        print("  - [%s] %s: %s" % (issue.get("severity"), issue.get("check"), issue.get("message")))


# ---------------------------------------------------------------------------
# command implementations
# ---------------------------------------------------------------------------
def cmd_probe(args, dirs):
    materials_state = _load_materials(dirs["input"])
    probe = stage_probe(materials_state)
    _print_materials(materials_state, probe)
    state = {"input_dir": dirs["input"], "probe": probe}
    _save_state(dirs["work"], state)
    return 0 if _has_materials(materials_state) else 3


def cmd_prepare(args, dirs):
    materials_state = _load_materials(dirs["input"])
    if not _has_materials(materials_state):
        _print_no_materials(dirs["input"])
        return 3
    probe = stage_probe(materials_state)
    _print_materials(materials_state, probe)
    parsed, conflict_state, gap_state = stage_prepare(materials_state)
    _print_analysis(parsed, conflict_state, gap_state)
    _save_state(dirs["work"], {
        "input_dir": dirs["input"], "probe": probe,
        "elements": parsed, "conflicts": conflict_state, "gaps": gap_state,
    })
    return 0


def cmd_compose(args, dirs):
    materials_state = _load_materials(dirs["input"])
    if not _has_materials(materials_state):
        _print_no_materials(dirs["input"])
        return 3
    state = _load_state(dirs["work"])
    parsed = state.get("elements")
    if not parsed:
        parsed, conflict_state, gap_state = stage_prepare(materials_state)
        _print_analysis(parsed, conflict_state, gap_state)
    else:
        conflict_state = state.get("conflicts") or {}
        gap_state = state.get("gaps") or {}
    composition = stage_compose(materials_state, parsed, conflict_state, gap_state)
    _print_composition(composition)
    state.update({"input_dir": dirs["input"], "elements": parsed,
                  "conflicts": conflict_state, "gaps": gap_state, "composition": composition})
    _save_state(dirs["work"], state)
    os.makedirs(dirs["work"], exist_ok=True)
    for name, key in (("methods.md", "methods_markdown"), ("experiments.md", "experiments_markdown")):
        with open(os.path.join(dirs["work"], name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(composition.get(key) or "")
    return 0


def cmd_check(args, dirs):
    materials_state = _load_materials(dirs["input"])
    if not _has_materials(materials_state):
        _print_no_materials(dirs["input"])
        return 3
    state = _load_state(dirs["work"])
    parsed = state.get("elements")
    if not parsed:
        parsed, conflict_state, gap_state = stage_prepare(materials_state)
    else:
        conflict_state = state.get("conflicts") or {}
        gap_state = state.get("gaps") or {}
    composition = state.get("composition")
    if not composition:
        composition = stage_compose(materials_state, parsed, conflict_state, gap_state)
    check_state = stage_check(materials_state, parsed, conflict_state, composition, args.threshold)
    _print_check(check_state)
    state.update({"elements": parsed, "conflicts": conflict_state, "gaps": gap_state,
                  "composition": composition, "check": check_state})
    _save_state(dirs["work"], state)
    return 0 if (check_state.get("summary") or {}).get("passed") else 2


def cmd_export(args, dirs):
    materials_state = _load_materials(dirs["input"])
    if not _has_materials(materials_state):
        _print_no_materials(dirs["input"])
        return 3
    state = _load_state(dirs["work"])
    parsed = state.get("elements")
    if not parsed:
        parsed, conflict_state, gap_state = stage_prepare(materials_state)
    else:
        conflict_state = state.get("conflicts") or {}
        gap_state = state.get("gaps") or {}
    composition = state.get("composition") or stage_compose(materials_state, parsed, conflict_state, gap_state)
    check_state = state.get("check") or stage_check(materials_state, parsed, conflict_state, composition, args.threshold)
    gap_state = gap_state or state.get("gaps") or {}
    result = export_module.export(
        materials_state, parsed, conflict_state, composition, check_state, gap_state,
        dirs["out"], args.threshold,
    )
    print("export     : status=%s artifact(s)=%d" % (result["status"], len(result["artifacts"])))
    print("result     : %s" % result["result_path"])
    for artifact in result["artifacts"]:
        print("  %-24s %7d bytes  %s" % (artifact["name"], artifact["bytes"], artifact["path"]))
    if result["unmapped"]:
        print("unmapped   : %s (null in result.json, explained in uncertainty)" % ", ".join(result["unmapped"]))
    _print_check({"summary": (check_state or {}).get("summary") or {}})
    state.update({"elements": parsed, "conflicts": conflict_state, "gaps": gap_state,
                  "composition": composition, "check": check_state, "export": result})
    _save_state(dirs["work"], state)
    summary = (check_state.get("summary") or {})
    return 0 if summary.get("passed") else 2


def cmd_all(args, dirs):
    materials_state = _load_materials(dirs["input"])
    if not _has_materials(materials_state):
        _print_no_materials(dirs["input"])
        return 3
    probe = stage_probe(materials_state)
    _print_materials(materials_state, probe)
    parsed, conflict_state, gap_state = stage_prepare(materials_state)
    _print_analysis(parsed, conflict_state, gap_state)
    composition = stage_compose(materials_state, parsed, conflict_state, gap_state)
    _print_composition(composition)
    check_state = stage_check(materials_state, parsed, conflict_state, composition, args.threshold)
    _print_check(check_state)
    result = export_module.export(
        materials_state, parsed, conflict_state, composition, check_state, gap_state,
        dirs["out"], args.threshold,
    )
    print("export     : status=%s artifact(s)=%d -> %s"
          % (result["status"], len(result["artifacts"]), dirs["out"]))
    for artifact in result["artifacts"]:
        print("  %-24s %7d bytes" % (artifact["name"], artifact["bytes"]))
    _save_state(dirs["work"], {
        "input_dir": dirs["input"], "probe": probe, "elements": parsed,
        "conflicts": conflict_state, "gaps": gap_state, "composition": composition,
        "check": check_state, "export": result,
    })
    return 0 if (check_state.get("summary") or {}).get("passed") else 2


def _print_no_materials(input_dir):
    print("no materials: %s does not exist, is empty, or contains no readable text file" % input_dir)
    print("expected at least case.json and one of task.md / config.yaml / run.log / a draft")


COMMANDS = {
    "probe": cmd_probe,
    "prepare": cmd_prepare,
    "analyze": cmd_prepare,  # documented alias kept for the original contract
    "compose": cmd_compose,
    "check": cmd_check,
    "export": cmd_export,
    "all": cmd_all,
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="methods-experiments-writer",
        description="Extract, compose and self-check the Methods and Experiments sections of a paper.",
    )
    parser.add_argument("command", choices=sorted(COMMANDS), help="stage to run")
    parser.add_argument("--input", default=None,
                        help="material directory (default: $METH_INPUT, else /input)")
    parser.add_argument("--work", default=None,
                        help="working directory for state (default: $METH_WORK, else /app/work)")
    parser.add_argument("--out", default=None,
                        help="output directory (default: $METH_OUT, else /app/output)")
    parser.add_argument("--threshold", type=float, default=0.8,
                        help="minimum self-check score for passed=True (default 0.8)")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    dirs = {
        "input": _resolve_dir(args.input, "METH_INPUT", "/input", ["input", "fixtures"])[0],
        "work": _resolve_dir(args.work, "METH_WORK", "/app/work", ["work", "tmp"], create=True)[0],
        "out": _resolve_dir(args.out, "METH_OUT", "/app/output", ["output", "out"], create=True)[0],
    }
    try:
        return COMMANDS[args.command](args, dirs)
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 5
    except Exception:  # noqa: BLE001 - the contract asks for exit 5, not a crash
        print("unexpected error while running %r:" % args.command, file=sys.stderr)
        traceback.print_exc(file=sys.stderr)
        return 5


if __name__ == "__main__":
    sys.exit(main())
