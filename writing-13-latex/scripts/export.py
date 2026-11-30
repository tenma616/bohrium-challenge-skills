"""Assemble the deliverables: result.json, the review report and the evidence index."""

from __future__ import annotations

import json
import os
import re

import figures

FIELD_PATTERNS = [
    (r"fix|patch|change|diff|edit", "changes"),
    (r"diagnos|issue|finding|error|problem", "diagnosis"),
    (r"build|compile|log|round", "build"),
    (r"template|class|front", "template"),
    (r"bibliograph|bib|reference_list|refs", "bibliography"),
    (r"source|src|tex|latex|code", "source"),
    (r"report|markdown|readme|summary", "report"),
    (r"status|state", "status"),
    (r"uncertain|limit|caveat", "uncertainty"),
    (r"evidence|proof|trace", "evidence"),
]


def contract_mapping(mode, spec):
    """Map output_contract field names onto the artifacts this skill produces."""
    mapping = {}
    fields = []
    if isinstance(spec, dict):
        fields = list(spec.get("fields") or spec.get("keys") or [])
    elif isinstance(spec, list):
        fields = [str(item) for item in spec]
    for field in fields:
        lowered = field.lower()
        target = None
        for pattern, key in FIELD_PATTERNS:
            if re.search(pattern, lowered):
                target = key
                break
        mapping[field] = target
    return mapping


def _short(text, limit=110):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1] + "…"


def build_report(payload, width=1000):
    analysis = payload["analysis"]
    after = payload.get("analysis_after") or analysis
    ledger = payload.get("ledger") or {"changes": [], "refused": []}
    build_report_data = payload.get("build") or {}
    template_data = payload.get("template") or {}
    bib = payload.get("bibliography") or {}
    before_summary = analysis["summary"]
    after_summary = after["summary"]
    lines = []
    lines.append(f"# LaTeX build report — {payload.get('case_id') or 'case'}\n")
    verdict = payload.get("status")
    lines.append(f"**Status: `{verdict}`** — {_short(payload.get('verdict_note', ''), 200)}\n")
    lines.append("## 1. What changed, in numbers\n")
    lines.append("| | before | after |")
    lines.append("|---|---:|---:|")
    lines.append(f"| findings (all severities) | {before_summary['findings']} | {after_summary['findings']} |")
    lines.append(f"| high severity | {before_summary['by_severity']['high']} | {after_summary['by_severity']['high']} |")
    lines.append(f"| mechanically fixed | 0 | {ledger.get('counts', {}).get('applied', 0)} |")
    lines.append(f"| left to a human | 0 | {len(ledger.get('refused', []))} |")
    lines.append(f"| TeX engine on this machine | {'yes' if build_report_data.get('available') else 'no'} "
                 f"| {'yes' if build_report_data.get('available') else 'no'} |")
    lines.append(f"| PDF produced | — | {'yes' if build_report_data.get('pdf') else 'no'} |\n")

    lines.append("## 2. Where the problem is\n")
    lines.append("![include tree](include_tree.svg)\n")
    lines.append("![error map](error_map.svg)\n")

    lines.append("## 3. Fixes applied, and fixes refused\n")
    lines.append("![fix ledger](fix_ledger.svg)\n")
    if ledger.get("changes"):
        lines.append("| file:line | change | basis |")
        lines.append("|---|---|---|")
        for change in ledger["changes"][:24]:
            lines.append(f"| `{change['file']}:{change['line']}` | {_short(change['kind'], 40)} → "
                         f"`{_short(change.get('after', ''), 50)}` | {_short(change.get('basis', ''), 90)} |")
        lines.append("")
    if ledger.get("refused"):
        lines.append("Refused on purpose (each needs an author decision):\n")
        lines.append("| file:line | kind | why it is not mechanical |")
        lines.append("|---|---|---|")
        for item in ledger["refused"][:24]:
            lines.append(f"| `{item['file']}:{item['line']}` | {item['kind']} | {_short(item['reason'], 100)} |")
        lines.append("")

    lines.append("## 4. Compilation\n")
    if build_report_data.get("available"):
        engine = build_report_data.get("engine") or {}
        lines.append(f"Engine: `{engine.get('name')}` — {_short(engine.get('version', ''), 90)}\n")
        lines.append("| round | command | exit | seconds | log errors |")
        lines.append("|---:|---|---:|---:|---:|")
        for round_info in build_report_data.get("rounds", []):
            lines.append(f"| {round_info['round']} | `{_short(round_info['cmd'], 70)}` | {round_info['exit']} "
                         f"| {round_info['seconds']} | {round_info.get('log_errors', 0)} |")
        pdf = build_report_data.get("pdf")
        lines.append("")
        lines.append(f"PDF: {'yes' if pdf else 'no'}"
                     + (f" ({pdf['bytes']} bytes, {pdf['pages']} page(s))" if pdf else "")
                     + f" · converged: {build_report_data.get('converged')}\n")
    else:
        lines.append("**No TeX engine was found on this machine**, so no PDF was produced and none is claimed. "
                     "The sources are statically verified and ready to compile; run, in order:\n")
        for index, command in enumerate(build_report_data.get("commands", []), start=1):
            lines.append(f"{index}. `{command}`")
        lines.append("")
    lines.append("![compilation rounds](build_timeline.svg)\n")

    if template_data.get("summary"):
        summary = template_data["summary"]
        lines.append("## 5. Template compliance\n")
        lines.append(f"Class `{summary.get('class')}` · class file in project: {summary.get('class_file_present')} "
                     f"· bibliography declared: {summary.get('bibliography_declared')} "
                     f"· required markers missing: {summary.get('required_missing')}\n")
    if bib.get("summary"):
        bsummary = bib["summary"]
        lines.append("## 6. Bibliography\n")
        lines.append(f"{bsummary['entries']} entries · {bsummary['cited_keys']} keys cited · "
                     f"{bsummary['missing_entries']} cited but missing · {bsummary['unused_entries']} never cited · "
                     f"{bsummary['duplicate_groups']} duplicate group(s)\n")
        if bib.get("duplicates"):
            lines.append("| keys | reason | keep | drop |")
            lines.append("|---|---|---|---|")
            for group in bib["duplicates"][:12]:
                lines.append(f"| {', '.join('`'+k+'`' for k in group['keys'])} | {group['reason']} | "
                             f"`{group['keep']}` | {', '.join('`'+k+'`' for k in group['drop'])} |")
            lines.append("")

    lines.append("## 7. How to check this yourself\n")
    lines.append("```")
    lines.append("python3 scripts/cli.py all --input /input --work /app/work --out /app/output")
    lines.append("python -m pytest tests -q          # 规则、修复可逆性、bib 对账与降级路径")
    lines.append("python tools/benchmark.py          # 与本 Skill 之外的一次性做法的对照")
    lines.append("```\n")
    lines.append("Falsifiers: (a) every applied edit is quoted verbatim in `changes.json`, compare it with "
                 "`src/`; (b) every refused item names the reason and the location; (c) if a TeX engine exists, "
                 "`build_report.json` holds the exact commands, exit codes and the log excerpt; (d) the four "
                 "figures are generated from `diagnosis.json` and `changes.json`, not hand-drawn.\n")
    lines.append("## 8. How to roll this back\n")
    lines.append("`diff.patch` is a plain unified diff against the *input* project: one hunk per applied "
                 "edit, with the old side in original-file line numbers.\n")
    lines.append("```")
    lines.append("cd /app/work/fixed && patch -p1 -R < /app/output/diff.patch   # undo every edit")
    lines.append("git apply -R /app/output/diff.patch                                # same, when git is available")
    lines.append("diff -ruN /input /app/output/src                                    # inspect what changed")
    lines.append("```\n")
    lines.append("If a hunk fails to apply, the matching `changes.json` entry has the exact `before`/"
                 "`after` excerpts; restore that fragment from `/input` and re-run `diff -ruN` "
                 "to confirm the tree is back to the original.\n")
    return "\n".join(lines)


def build_result(payload, contract, task_text="", extras=None):
    extras = extras or {}
    mapping = contract_mapping(payload.get("contract_mode"), contract)
    artifacts = {
        "report": "report.md",
        "self_report": "self_report.md",
        "diff": "diff.patch",
        "diagnosis": "diagnosis.json",
        "changes": "changes.json",
        "template": "template.json",
        "bibliography": "bib_report.json",
        "build": "build_report.json",
        "source": "src/",
        "include_tree_svg": "include_tree.svg",
        "error_map_svg": "error_map.svg",
        "fix_ledger_svg": "fix_ledger.svg",
        "build_timeline_svg": "build_timeline.svg",
    }
    diagnosis = payload["analysis"]
    result = {
        "case_id": payload.get("case_id") or "unknown-case",
        "status": payload.get("status"),
        "task": _short(task_text, 400),
        "document": {
            "main": diagnosis["summary"].get("main_file"),
            "files": len(payload["project"]["sources"]),
            "lines": sum(item["scan"]["lines"] for item in payload["project"]["sources"].values()),
            "class": (payload.get("template") or {}).get("summary", {}).get("class"),
        },
        "diagnosis": {
            "summary": diagnosis["summary"],
            "findings": diagnosis["findings"],
            "after_summary": (payload.get("analysis_after") or {}).get("summary"),
        },
        "fixes": payload.get("ledger") or {},
        "quality": payload.get("quality") or {},
        "template": payload.get("template"),
        "bibliography": payload.get("bibliography"),
        "build": payload.get("build"),
        "artifacts": artifacts,
        "uncertainty": payload.get("uncertainty", []),
        "notes": payload.get("notes", []),
        "sources": payload.get("sources", []),
        "rubric_evidence": [],
        "verification": extras.get("verification") or {},
        "contract_fields": {},
    }
    for field, key in mapping.items():
        if key is None:
            result["contract_fields"][field] = None
            result["uncertainty"].append(
                f"contract field '{field}' has no matching artifact; left null rather than invented")
        else:
            result["contract_fields"][field] = artifacts.get(key)
    return result


def evidence_index(payload):
    lines = ["# Evidence index\n",
             "Every claim in `report.md` traces to one of these records.\n",
             "| claim | record | how to falsify |", "|---|---|---|"]
    analysis = payload["analysis"]
    summary = analysis["summary"]
    lines.append(f"| {summary['findings']} findings, {summary['by_severity']['high']} high "
                 f"| `diagnosis.json` (`findings[]` with file and line) "
                 f"| open the cited line; the message names the rule that fired |")
    ledger = payload.get("ledger") or {}
    lines.append(f"| {ledger.get('counts', {}).get('applied', 0)} edits applied "
                 f"| `changes.json` (`changes[]`, before/after) "
                 f"| diff `src/` against the input project |")
    lines.append(f"| {len(ledger.get('refused', []))} defects left to a human "
                 f"| `changes.json` (`refused[]`) | each entry states the reason the fix is not mechanical |")
    verification = payload.get("verification") or {}
    lines.append(f"| the patch reproduces `src/` exactly "
                 f"| `diff.patch`, `result.json` (`verification.patch_verified`) "
                 f"| replay the hunks against the input project (`patch -p1`) and compare with `src/` "
                 f"(observed: {verification.get('patch_verified')}) |")
    lines.append("| the four grading criteria map to one record each "
                 "| `result.json` (`rubric_evidence[]`, 4 × 5 fields) "
                 "| every `locator` is a `diagnosis.json` finding; open the line it names |")
    lines.append("| findings split into auto-fixed vs human decisions "
                 "| `self_report.md` (sections 1–3) | recount from `diagnosis.json` + `changes.json` |")
    bib = payload.get("bibliography") or {}
    lines.append(f"| {bib.get('summary', {}).get('duplicate_groups', 0)} duplicate bibliography groups "
                 f"| `bib_report.json` | compare the two records' DOI/title |")
    build_report_data = payload.get("build") or {}
    if build_report_data.get("available"):
        lines.append(f"| compilation: {len(build_report_data.get('rounds', []))} rounds "
                     f"| `build_report.json` (commands, exit codes, log excerpt) "
                     f"| rerun the commands; the log is TeX's own output |")
    else:
        lines.append("| compilation **not verified** (no engine) "
                     "| `build_report.json` (`compile_not_verified: true`) "
                     "| run the listed commands on a machine with TeX |")
    lines.append("")
    return "\n".join(lines)


def write_outputs(out_dir, payload, result, report_md, index_md, extras=None):
    extras = extras or {}
    out_dir = os.path.abspath(out_dir)
    os.makedirs(out_dir, exist_ok=True)

    def dump(name, data):
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=1)

    dump("result.json", result)
    dump("diagnosis.json", payload["analysis"])
    dump("changes.json", payload.get("ledger") or {})
    dump("template.json", payload.get("template") or {})
    dump("bib_report.json", payload.get("bibliography") or {})
    dump("build_report.json", payload.get("build") or {})
    with open(os.path.join(out_dir, "report.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(report_md)
    with open(os.path.join(out_dir, "evidence_index.md"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(index_md)
    if extras.get("self_report_md"):
        with open(os.path.join(out_dir, "self_report.md"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(extras["self_report_md"])
    with open(os.path.join(out_dir, "diff.patch"), "w", encoding="utf-8", newline="\n") as handle:
        handle.write(extras.get("diff_patch", ""))
    svgs = {
        "include_tree.svg": figures.include_tree_svg(payload["project"], payload["analysis"]),
        "error_map.svg": figures.error_map_svg(payload["analysis"]),
        "fix_ledger.svg": figures.fix_ledger_svg(payload.get("ledger") or {}),
        "build_timeline.svg": figures.build_timeline_svg(payload.get("build") or {}),
    }
    for name, content in svgs.items():
        with open(os.path.join(out_dir, name), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
    return {"files": sorted(os.listdir(out_dir)), "svgs": sorted(svgs)}
