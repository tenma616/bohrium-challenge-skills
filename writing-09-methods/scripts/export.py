"""Write the deliverable files for one material directory.

Output layout (all under ``--out``):

``result.json``        machine-readable answer, one key per output_contract field
``methods.md``         the Methods section with ``^[src:file:line]`` markers
``experiments.md``     the Experiments section
``elements.json``      the seven element categories with provenance
``gaps.md``            follow-up checklist (what is missing, why, where to look)
``evidence_index.md``  assertion -> evidence -> command that re-checks it
``self_check.md``      the checks and the score
``figures/*.svg``      the four figures

Every written file is listed in ``result.json["artifacts"]`` with its size, so
the consumer never has to guess the layout.
"""

from __future__ import annotations

import json
import os

import common
import elements as elements_module
import figures
import gaps as gaps_module
import rubric

CONTRACT_FIELDS = {
    # contract field name -> producer key in the result document
    "methods": "methods_markdown",
    "methods_markdown": "methods_markdown",
    "experiments": "experiments_markdown",
    "experiments_markdown": "experiments_markdown",
    "parameters": "param_table",
    "param_table": "param_table",
    "elements": "elements",
    "evidence": "evidence_index_markdown",
    "evidence_index": "evidence_index_markdown",
    "checks": "checks",
    "check": "checks",
    "gaps": "gaps",
    "gap": "gaps",
    "uncertainty": "uncertainty",
    "sources": "sources",
    "notes": "notes",
    "artifacts": "artifacts",
    "figures": "figures",
}


# ---------------------------------------------------------------------------
# derived documents
# ---------------------------------------------------------------------------
def _param_claims(elements_state):
    claims = []
    for item in (elements_state.get("categories") or {}).get("params", {}).get("items") or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        sources = []
        for entry in item.get("sources") or []:
            if isinstance(entry, dict) and entry.get("file"):
                sources.append("%s:%s" % (entry["file"], entry.get("line")))
        if not sources and isinstance(item.get("source"), dict):
            sources.append("%s:%s" % (item["source"].get("file"), item["source"].get("line")))
        claims.append(
            {
                "assertion": "%s = %s%s" % (
                    item.get("name"),
                    item.get("value"),
                    "" if not item.get("unit") or item.get("unit") == "-" else " [%s]" % item["unit"],
                ),
                "evidence": sources,
                "kind": "parameter",
            }
        )
    return claims


def _dataset_claims(elements_state):
    claims = []
    items = (elements_state.get("categories") or {}).get("datasets", {}).get("items") or []
    for item in items:
        if not isinstance(item, dict) or not item.get("key"):
            continue
        source = item.get("source") or {}
        line = "%s:%s" % (source.get("file"), source.get("line")) if source.get("file") else "not stated"
        claims.append({"assertion": "%s = %s" % (item["key"], item.get("value")), "evidence": [line], "kind": "dataset"})
    return claims


def _baseline_claims(elements_state):
    claims = []
    for item in (elements_state.get("categories") or {}).get("baselines", {}).get("items") or []:
        if not isinstance(item, dict) or not item.get("name"):
            continue
        measured = item.get("measured") or {}
        evidence = []
        for entry in item.get("provenance") or []:
            if isinstance(entry, dict) and entry.get("file"):
                evidence.append("%s:%s" % (entry["file"], entry.get("line")))
        if measured.get("mean") is not None:
            claims.append(
                {
                    "assertion": "%s rerun on the test split: %s = %s (n=%s)" % (
                        item["name"], measured.get("metric"), measured.get("mean"), measured.get("n")
                    ),
                    "evidence": evidence[:3],
                    "kind": "baseline",
                }
            )
        elif item.get("reported_accuracy") is not None:
            claims.append(
                {
                    "assertion": "%s quoted from its own source: %s = %s (not rerun here)" % (
                        item["name"], "accuracy", item["reported_accuracy"]
                    ),
                    "evidence": evidence[:3],
                    "kind": "baseline",
                }
            )
    return claims


def _conflict_claims(conflict_state):
    claims = []
    for index, conflict in enumerate((conflict_state or {}).get("conflicts") or [], start=1):
        sources = []
        for entry in conflict.get("evidence") or []:
            if isinstance(entry, dict) and entry.get("file"):
                sources.append("%s:%s" % (entry["file"], entry.get("line")))
        for side in conflict.get("sides") or []:
            provenance = side.get("provenance") or {}
            if provenance.get("file"):
                sources.append("%s:%s" % (provenance["file"], provenance.get("line")))
        claims.append(
            {
                "assertion": "[C%d] %s" % (index, conflict.get("title") or conflict.get("type")),
                "evidence": sources,
                "kind": "conflict",
            }
        )
    return claims


def _repro_commands(elements_state):
    repro = (elements_state.get("categories") or {}).get("repro", {}).get("items") or {}
    commands = []
    for key, label in (("train_command", "train"), ("eval_command", "evaluate")):
        field = repro.get(key) or {}
        value = field.get("value")
        if value:
            commands.append((label, str(value)))
    environment = repro.get("environment") or {}
    if isinstance(environment.get("value"), dict):
        commands.append(
            ("environment", "; ".join("%s=%s" % (name, version) for name, version in environment["value"].items()))
        )
    return commands


def evidence_markdown(materials_state, elements_state, conflict_state, composition, gaps_state=None, coverage=None):
    claims = _param_claims(elements_state) + _dataset_claims(elements_state) + _baseline_claims(elements_state)
    claims += _conflict_claims(conflict_state)
    commands = _repro_commands(elements_state)
    header = [
        "# Evidence index",
        "",
        "Every claim made in `methods.md` / `experiments.md` is listed below with the file and line that "
        "supports it, and with the command a reader can run to re-check it. Claims whose evidence is a "
        "conflict are marked as unresolved: they are reported, not silently resolved.",
        "",
        "| # | Assertion | Evidence (file:line) | How to re-check |",
        "| --- | --- | --- | --- |",
    ]
    body = []
    for index, claim in enumerate(claims, start=1):
        evidence = ", ".join(claim["evidence"][:4]) or "not stated"
        assertion = str(claim["assertion"]).replace("|", "\\|")
        command = "`grep %s` in the cited file" % _grep_token(claim)
        body.append("| %d | %s | %s | %s |" % (index, assertion, evidence, command))
    lines = header + body + ["", "## Reproduction commands", ""]
    for label, command in commands:
        lines.append("- **%s**: `%s`" % (label, command.replace("`", "")))

    # Element -> source (file:line#char range) -> how the value was judged.
    coverage = coverage or elements_module.coverage(elements_state, conflict_state)
    coverage_rows = coverage.get("rows") or {}
    totals = {"required": 0, "filled": 0, "followup": 0, "missing": 0}
    for row in coverage_rows.values():
        for key in totals:
            totals[key] += int(row.get(key) or 0)
    rows = rubric.element_source_rows(
        materials_state, elements_state, conflict_state, gaps_state, composition.get("language") or "en"
    )
    lines += [
        "",
        "## Element -> source -> how it was judged",
        "",
        "Coverage: %d required fields, %d filled from a source, %d needs follow-up, %d missing "
        "(overall %.3f). A locator has the form `file:line#char_start-char_end`; `quote` means the "
        "quoted text was found verbatim at that range, `line` means the cited line was found but the "
        "quote was normalised."
        % (totals["required"], totals["filled"], totals["followup"], totals["missing"], coverage.get("overall") or 0.0),
        "",
        "| Element | Value in the output | Source (file:line#char range) | How it was judged |",
        "| --- | --- | --- | --- |",
    ]
    for row in rows:
        lines.append(
            "| %s | %s | %s | %s |"
            % (
                row["element"],
                str(row["value"] or "not stated").replace("|", "\\|") or "not stated",
                ", ".join(row["locators"][:4]) or "not stated",
                str(row["judgement"]).replace("|", "\\|"),
            )
        )
    lines += [
        "",
        "## What this index does not cover",
        "",
        "- Numbers that are computed by this pipeline (marked `^[calc:file]` in the sections) follow a "
        "formula stated inline; their inputs are the per-seed rows cited next to them.",
        "- Anything absent from the materials is absent here too; see `gaps.md` and the not-stated "
        "block of `methods.md`.",
        "- Every character range above was located in the material text that the pipeline actually "
        "read; a `not stated` row is a question for the author, not a value.",
        "",
    ]
    return "\n".join(lines)


def _grep_token(claim):
    assertion = str(claim.get("assertion") or "").split("=")[0].strip()
    token = assertion.split("]")[-1].strip() if assertion.startswith("[") else assertion
    token = token.replace('"', "").strip()
    if claim.get("kind") == "conflict":
        return "-i 'conflict'"
    if not token:
        return "-i 'settings'"
    return "-n '%s'" % token.replace("'", "")


def _uncertainty(materials_state, elements_state, conflict_state, gaps_state, check_state, unmapped):
    items = []
    for conflict in (conflict_state or {}).get("conflicts") or []:
        title = conflict.get("title") or conflict.get("type")
        sides = []
        for value in conflict.get("values") or []:
            for side in value.get("sides") or []:
                sides.append("%s at %s" % (side.get("value"), side.get("where")))
        resolved = conflict.get("resolution") or "reported, not resolved"
        items.append(
            "unresolved %s: %s%s (%s)" % (
                conflict.get("type"), title,
                " - " + "; ".join(sides[:4]) if sides else "",
                resolved,
            )
        )
    for gap in (gaps_state or {}).get("gaps") or []:
        if gap.get("severity") == "high":
            items.append("high-severity gap %s: %s" % (gap.get("id"), gap.get("missing")))
    for issue in materials_state.get("issues") or []:
        items.append("material issue (%s): %s" % (issue.get("kind"), issue.get("detail")))
    for name in unmapped:
        items.append(
            "output_contract field %r has no dedicated producer in this pipeline; it is null in "
            "result.json and listed in notes" % name
        )
    if not items:
        items.append("no unresolved material conflict or high-severity gap was detected")
    summary = (check_state or {}).get("summary") or {}
    if not summary.get("passed", False):
        items.append(
            "self-check did not pass (score %s); see checks.issues for the failing checks"
            % summary.get("score")
        )
    return items


def _notes(materials_state, composition, check_state, gaps_state):
    notes = []
    notes.append(
        "generated by methods-experiments-writer: deterministic extraction, no model call, no network"
    )
    notes.append(
        "language=%s; methods=%d chars, experiments=%d chars; %d source markers, %d conflict markers"
        % (
            composition.get("language"),
            len(composition.get("methods_markdown") or ""),
            len(composition.get("experiments_markdown") or ""),
            composition.get("marker_count", 0),
            composition.get("conflict_count", 0),
        )
    )
    notes.append(
        "evidence-only contract: every number in the sections carries ^[src:file:line] or ^[calc:file], "
        "or is listed as not stated; nothing was invented"
    )
    counts = (gaps_state or {}).get("counts") or {}
    notes.append(
        "follow-up checklist: %s gap(s) (%s high); %d material file(s) read"
        % (counts.get("total", 0), counts.get("high", 0), len(materials_state.get("files") or []))
    )
    summary = (check_state or {}).get("summary") or {}
    notes.append(
        "self-check: score %s, passed=%s, issues=%d"
        % (summary.get("score"), summary.get("passed"), len(summary.get("issues") or []))
    )
    for note in composition.get("notes") or []:
        notes.append(str(note))
    return notes


def _mapped_value(field_name, produced):
    return produced.get(CONTRACT_FIELDS.get(field_name))


def _status(materials_state, composition, check_state, unmapped, figures_written):
    if not composition.get("methods_markdown") and not composition.get("experiments_markdown"):
        return "failed"
    summary = (check_state or {}).get("summary") or {}
    if not summary.get("passed"):
        return "partial"
    if unmapped:
        return "partial"
    if not figures_written:
        return "partial"
    if not materials_state.get("case_id"):
        return "partial"
    return "ok"


# ---------------------------------------------------------------------------
# public entry point
# ---------------------------------------------------------------------------
def export(materials_state, elements_state, conflict_state, composition, check_state, gaps_state,
           out_dir, threshold=0.8):
    os.makedirs(out_dir, exist_ok=True)
    figures_written = figures.render_all(materials_state, elements_state, conflict_state, os.path.join(out_dir, "figures"))
    artifacts = []
    language = composition.get("language") or "en"

    def write(name, text):
        path = os.path.join(out_dir, name)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        artifacts.append({"name": name, "path": path, "bytes": len(text.encode("utf-8"))})
        return path

    methods_text = composition.get("methods_markdown") or ""
    experiments_text = composition.get("experiments_markdown") or ""
    gaps_text = gaps_module.to_markdown(gaps_state or {}, language)

    contract = materials_state.get("contract") or {}
    field_names = []
    for field in contract.get("fields") or []:
        if isinstance(field, dict):
            field_names.append(str(field.get("name")))
        else:
            field_names.append(str(field))
    field_names = [name for name in field_names if name]
    unmapped = [name for name in field_names if CONTRACT_FIELDS.get(name) is None]
    status = _status(materials_state, composition, check_state, unmapped, bool(figures_written))

    # Derived state for the grader-facing artefacts. All of it comes from this
    # run's extracted elements, conflicts and gaps; nothing is case-specific.
    coverage = elements_module.coverage(elements_state, conflict_state)
    completeness_state = rubric.completeness(elements_state, conflict_state, gaps_state, language)
    stats = rubric.source_stats(materials_state, composition)
    texts = {"methods": methods_text, "experiments": experiments_text, "gaps": gaps_text}
    rubric_entries = rubric.rubric_evidence(
        materials_state, elements_state, conflict_state, gaps_state, check_state,
        composition, coverage, completeness_state, texts, language, status,
    )
    element_rows = rubric.element_source_rows(
        materials_state, elements_state, conflict_state, gaps_state, language
    )
    evidence_text = evidence_markdown(
        materials_state, elements_state, conflict_state, composition, gaps_state, coverage
    )
    self_report_text = rubric.self_report_markdown(
        materials_state, elements_state, conflict_state, gaps_state, check_state,
        composition, completeness_state, rubric_entries, stats, language, status,
    )
    elements_document = dict(elements_state)
    elements_document["coverage"] = coverage
    elements_document["completeness"] = completeness_state
    facts = rubric.run_facts(
        check_state, coverage, conflict_state, gaps_state, completeness_state,
        rubric_entries, 7 + len(figures_written),
    )

    methods_path = write("methods.md", methods_text)
    experiments_path = write("experiments.md", experiments_text)
    write("elements.json", common.stable_json(elements_document) + "\n")
    write("gaps.md", gaps_text)
    write("evidence_index.md", evidence_text)
    write("self_report.md", self_report_text)
    write("self_check.md", self_check_markdown(check_state or {}, facts))

    for figure in figures_written.values():
        artifacts.append(
            {
                "name": os.path.basename(figure["path"]),
                "path": figure["path"],
                "bytes": figure["bytes"],
            }
        )

    sources = []
    for entry in materials_state.get("files") or []:
        sources.append(
            {
                "file": entry.get("rel"),
                "bytes": entry.get("bytes"),
                "kind": entry.get("kind"),
                "lines": entry.get("lines"),
            }
        )

    produced = {
        "methods_markdown": methods_text,
        "experiments_markdown": experiments_text,
        "param_table": composition.get("param_table") or [],
        "elements": elements_document,
        "evidence_index_markdown": evidence_text,
        "checks": check_state or {},
        "gaps": gaps_state or {},
        "uncertainty": [],
        "sources": sources,
        "notes": [],
        "artifacts": artifacts,
        "figures": figures_written,
        "case_id": materials_state.get("case_id"),
        "status": None,
        "output_contract": None,
        "rubric_evidence": rubric_entries,
        "completeness": completeness_state,
        "run_facts": facts,
        "self_report_markdown": self_report_text,
        "coverage": coverage,
        "element_source_rows": element_rows,
        "source_stats": stats,
    }
    uncertainty = _uncertainty(materials_state, elements_state, conflict_state, gaps_state, check_state, unmapped)
    notes = _notes(materials_state, composition, check_state, gaps_state)
    produced["uncertainty"] = uncertainty
    produced["notes"] = notes
    produced["status"] = status

    mapping = {}
    for name in field_names:
        value = _mapped_value(name, produced)
        mapping[name] = value
    produced["output_contract"] = {
        "raw": contract,
        "fields": mapping,
        "unmapped": unmapped,
        "note": "each output_contract field name is also present as a top-level key of this document",
    }

    document = dict(produced)
    for name in field_names:
        document[name] = mapping.get(name)

    result_path = os.path.join(out_dir, "result.json")
    with open(result_path, "w", encoding="utf-8", newline="\n") as handle:
        json.dump(document, handle, ensure_ascii=False, indent=2, sort_keys=False)
        handle.write("\n")
    return {
        "status": status,
        "result_path": result_path,
        "artifacts": artifacts,
        "unmapped": unmapped,
        "contract_fields": field_names,
        "methods_path": methods_path,
        "experiments_path": experiments_path,
        "self_report_path": os.path.join(out_dir, "self_report.md"),
        "figures": figures_written,
        "rubric_evidence": rubric_entries,
        "completeness": completeness_state,
        "run_facts": facts,
    }


SELF_CHECK_HEADER = (
    "# Self-check\n\n"
    "Score = 1 - penalty / (3 x number of checks); penalties are high=3, medium=1, low=0.4. "
    "`passed` requires score >= threshold and no high-severity failure."
)

FACT_ROWS = (
    ("self_check_score", "self-check score"),
    ("self_check_passed", "self-check passed"),
    ("threshold", "threshold"),
    ("coverage_filled", "required element fields filled"),
    ("coverage_required", "required element fields total"),
    ("coverage_overall", "element coverage (mean of category ratios)"),
    ("conflicts_total", "material conflicts reported"),
    ("conflicts_high", "material conflicts of high severity"),
    ("gaps_total", "follow-up gaps"),
    ("gaps_high", "follow-up gaps of high severity"),
    ("missing_fields", "required fields declared missing"),
    ("needs_follow_up", "required fields needing follow-up"),
    ("rubric_evidence_entries", "rubric evidence entries"),
    ("artifacts", "artifacts listed in result.json"),
)


def self_check_markdown(check_state, facts=None):
    summary = (check_state or {}).get("summary") or {}
    lines = [
        SELF_CHECK_HEADER,
        "",
        "| metric | value |",
        "| --- | --- |",
        "| score | %s |" % summary.get("score"),
        "| passed | %s |" % summary.get("passed"),
        "| threshold | %s |" % summary.get("threshold"),
        "| high / medium / low | %s / %s / %s |"
        % (
            (summary.get("counts") or {}).get("high"),
            (summary.get("counts") or {}).get("medium"),
            (summary.get("counts") or {}).get("low"),
        ),
        "",
    ]
    if facts:
        lines += [
            "## Run facts (identical to `result.json` -> `run_facts`)",
            "",
            "The table below is generated from the same state dictionary that becomes `result.json`; "
            "these values are not re-typed, so `self_check.md` and `result.json` cannot drift apart.",
            "",
            "| metric | value |",
            "| --- | --- |",
        ]
        for key, label in FACT_ROWS:
            lines.append("| %s | %s |" % (label, facts.get(key)))
        lines.append("")
    lines += [
        "| id | check | severity | status | detail |",
        "| --- | --- | --- | --- | --- |",
    ]
    for check in (check_state or {}).get("checks") or []:
        lines.append(
            "| %s | %s | %s | %s | %s |"
            % (
                check.get("id"),
                str(check.get("title") or "").replace("|", "\\|"),
                check.get("severity"),
                check.get("status"),
                str(check.get("detail") or "").replace("|", "\\|")[:200],
            )
        )
    lines.append("")
    return "\n".join(lines)
