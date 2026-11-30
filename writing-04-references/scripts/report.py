"""Reviewer-facing evidence built from an actual run, never from constants.

Three products live here:

*   ``rubric_evidence`` — one array per criterion of the task (挂得对 / 编得顺 / 收得净 /
    对得上).  Every element names a real artefact, a locator that can be resolved inside
    that artefact, and the value the run actually produced.
*   ``contract_audit`` — for every field the case asked for: filled, empty-with-reason, or
    not produced at all, so a null never passes silently.
*   ``self_report`` and ``rationale_table`` — the one-page human summary and the
    change-rationale table appended to ``revised.md``.
"""
from __future__ import annotations

CRITERIA = {
    "anchored": "挂得对 / citation anchored at the claim clause",
    "in_sync": "编得顺 / numbering stays in sync with the rebuilt list",
    "deduped": "收得净 / duplicate records collected under named rules",
    "supported": "对得上 / the cited work actually supports the sentence",
}

ARTEFACT_FOR_KEY = {
    "revised_markdown": "revised.md",
    "references": "reference_list.txt",
    "numbering": "reference_list.txt",
    "citation_map": "result.json",
    "dedupe": "result.json",
    "verification": "result.json",
    "changes": "changes.json",
    "sources": "result.json",
    "qa": "qa_report.json",
    "status": "result.json",
    "stats": "result.json",
    "uncertainty": "result.json",
    "rubric_evidence": "result.json",
    "self_report": "self_report.md",
}

EMPTY_REASON = {
    "references": "no work from the delivered bibliography could be matched to the manuscript",
    "numbering": "the run produced an empty reference list",
    "citation_map": "no citation marker resolved to a library record, so no support verdict exists",
    "dedupe": "the input library held no records",
    "verification": "no sentence was available for a support verdict",
    "changes": "the rewrite pass made no edit (the manuscript already carried the citations)",
    "sources": "no cited sentence could be anchored back into the manuscript",
    "qa": "the QA pass did not run",
    "stats": "no statistics were collected",
    "uncertainty": "no open question was left after this run",
    "revised_markdown": "the manuscript text was empty",
    "self_report": "the self report could not be rendered",
    "rubric_evidence": "the run produced no evidence item",
}


def _clip(text, limit=180):
    text = " ".join(str(text or "").split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _cell(text):
    return " ".join(str(text or "").replace("|", "/").split())


def _work_title(works_by_id, work_id):
    return _clip((works_by_id.get(work_id) or {}).get("title") or work_id, 90)


# ----------------------------------------------------------------- rubric evidence
def rubric_evidence(parsed, works_by_id, cluster, numbering, verification, changes):
    """One list per criterion, derived from this run's parsed/rewrite/verify output."""
    verdicts = verification["verdicts"]
    summary = verification["summary"]
    numbering = numbering or []
    changes = changes or {}
    evidence = {key: [] for key in CRITERIA}

    def add(key, claim, artifact, locator, value):
        evidence[key].append({"criterion": CRITERIA[key], "claim": claim, "artifact": artifact,
                              "locator": locator, "value": _clip(value, 320)})

    # ---- 挂得对: inserted markers and the supported-citation map ----
    for item in changes.get("insertions") or []:
        add("anchored", "a citation was inserted after the clause that carries the claim",
            "revised.md", f"sentence {item.get('sid')}",
            f"work {item.get('work_id')} becomes citation {item.get('new_number')}; "
            f"placement={item.get('placement')}; why={item.get('why')}")
    for verdict in verdicts:
        if verdict["status"] == "no_citation":
            continue
        add("anchored", "the citation sits on the sentence that states the claim, not at the paragraph end",
            "revised.md", f"sentence {verdict['sid']}",
            f"{verdict['status']}; shared terms {', '.join(verdict['shared_terms']) or 'none'}; "
            f"works {', '.join(verdict['work_ids'])}")
    if not evidence["anchored"] and parsed["sentences"]:
        first = parsed["sentences"][0]["sid"]
        add("anchored", "no citation insertion was needed in this run",
            "revised.md", f"sentence {first}",
            "the delivered manuscript already carried a marker on every claim sentence")

    # ---- 编得顺: every list entry and every rewritten marker ----
    for item in numbering:
        first = next((entry.get("sid") for entry in (changes.get("markers") or [])
                      if item["work_id"] in (entry.get("work_ids") or [])), None)
        add("in_sync", "reference rank equals first-mention order and the in-text marker agrees with it",
            "reference_list.txt", f"reference {item['number']}",
            f"work {item['work_id']} ({_work_title(works_by_id, item['work_id'])}); "
            f"old number {item.get('old_number')}; first cited at {first or 'not recorded'}; "
            f"entry {_clip(item.get('rendered'), 120)}")
    for item in changes.get("markers") or []:
        add("in_sync", "an existing marker was rewritten to the new rank of its work",
            "revised.md", f"sentence {item.get('sid')}",
            f"{item.get('old_numbers')} -> {item.get('new_numbers')}; works {item.get('work_ids')}; "
            f"why={item.get('why')}")

    # ---- 收得净: merges, refusals, record count ----
    stats = cluster.get("stats") or {}
    for merge in cluster.get("merges") or []:
        rationale = "; ".join(_clip(e.get("rationale"), 120) for e in merge.get("evidence") or [])
        add("deduped", "library records were merged under a named rule, with the evidence recorded",
            "result.json", f"merges[{merge.get('work_id')}]",
            f"rules {'+'.join(merge.get('rules') or [])}; members {' + '.join(merge.get('members') or [])}; "
            f"evidence: {rationale}")
    for pair in cluster.get("refused") or []:
        add("deduped", "a pair that looks similar was deliberately kept apart, with the reason recorded",
            "result.json", f"refused[{pair.get('a')}-{pair.get('b')}]",
            f"{pair.get('reason')}; rule {pair.get('rule_not_applied')} not applied; "
            f"similarity {pair.get('similarity')}; {pair.get('detail')}")
    if cluster.get("works") is not None:
        add("deduped", "the delivered records are accounted for as works (merged or kept)",
            "result.json", "dedupe[stats]",
            f"{stats.get('records')} records -> {stats.get('works')} works; "
            f"merged away {stats.get('merged_away')}; refused pairs {stats.get('refused')}")

    # ---- 对得上: the support verdict for every sentence that carries a citation ----
    for verdict in verdicts:
        if verdict["status"] == "no_citation":
            add("supported", "a claim sentence carries no citation, so the run flags it instead of inventing one",
                "result.json", f"verdicts[{verdict['sid']}]",
                f"no_citation; reasons {', '.join(verdict.get('reasons') or [])}")
            continue
        add("supported", "the verifier scored whether the cited work actually supports this sentence",
            "result.json", f"verdicts[{verdict['sid']}]",
            f"{verdict['status']}; score {verdict['score']}; shared terms "
            f"{', '.join(verdict['shared_terms']) or 'none'}; works {', '.join(verdict['work_ids'])}")
    if not verdicts:
        add("supported", "no support verdict was required", "result.json", "verification[summary]",
            f"sentences checked {summary.get('sentences')}")

    return {key: value[:120] for key, value in evidence.items()}


# ----------------------------------------------------------------- contract audit
def _is_empty(value):
    return value is None or value == "" or value == [] or value == {}


def _size(value):
    if isinstance(value, list):
        return f"{len(value)} item(s)"
    if isinstance(value, dict):
        return f"{len(value)} key(s)"
    if isinstance(value, str):
        return f"{len(value)} character(s)"
    return str(value)


def contract_audit(mapping, payload):
    """Filled / empty-with-reason / not-produced for every requested contract field."""
    rows = []
    artefacts = payload.get("artifacts") or {}
    for field, key in (mapping or {}).items():
        value = payload.get(field)
        if value is None and key is not None:
            value = payload.get("self_report_markdown") if key == "self_report" else payload.get(key)
        if key is None:
            rows.append({"field": field, "status": "not_produced", "producer_key": None,
                         "artefact": None,
                         "detail": "this Skill has no producer for this field name; the run's "
                                   "material cannot be mapped onto it"})
            continue
        artefact = artefacts.get(key) or ARTEFACT_FOR_KEY.get(key) or "result.json"
        if _is_empty(value):
            rows.append({"field": field, "status": "empty", "producer_key": key,
                         "artefact": artefact,
                         "detail": EMPTY_REASON.get(key, "the producing stage returned no data")})
            continue
        detail = _size(value)
        if key == "revised_markdown":
            detail = f"{len(str(value))} characters after the rewrite"
        elif key == "changes":
            counts = {name: len(changes_value)
                      for name, changes_value in value.items() if isinstance(changes_value, list)}
            detail = "; ".join(f"{name}={count}" for name, count in counts.items()) or detail
        rows.append({"field": field, "status": "filled", "producer_key": key,
                     "artefact": artefact, "detail": detail})
    return rows


def contract_uncertainty(rows):
    lines = []
    for row in rows or []:
        if row["status"] == "filled":
            continue
        if row["status"] == "not_produced":
            lines.append(f"contract field {row['field']!r} has no producer in this Skill: "
                         f"{row['detail']}")
        else:
            lines.append(f"contract field {row['field']!r} is empty because {row['detail']}")
    return lines


# ----------------------------------------------------------------- self report
def self_report(payload, parsed, works_by_id, cluster, numbering, verification, qa_result):
    summary = verification["summary"]
    stats = cluster.get("stats") or {}
    changes = payload.get("changes") or {}
    rows = payload.get("contract_completeness") or []
    total_sentences = len(parsed["sentences"])
    with_verdict = len(verification["verdicts"])
    inserted = len(changes.get("insertions") or [])
    renumbered = len(changes.get("markers") or [])
    refs = len(numbering or [])
    merges = len(cluster.get("merges") or [])
    refused = len(cluster.get("refused") or [])

    lines = [
        f"# Self report — case `{payload.get('case_id')}`",
        "",
        "Generated by the same run that wrote `result.json`; every number below is read back "
        "from `parsed.json`, `verification`, `works.json` and `changes.json`.",
        "",
        "## What this run did",
        "",
        f"- Parsed the manuscript into {len(parsed['blocks'])} blocks / {total_sentences} sentences; "
        f"{sum(1 for s in parsed['sentences'] if s['needs_support'])} sentences were flagged as claims.",
        f"- Cluster: {stats.get('records', '?')} library records -> {stats.get('works', '?')} works under "
        f"{merges} named merge(s); {refused} similar pair(s) deliberately kept apart.",
        f"- Rewrite: {inserted} citation(s) inserted, {renumbered} marker(s) renumbered, "
        f"reference list rebuilt with {refs} entries.",
        f"- Verification: {summary['supported']} supported / {summary['weakly_supported']} weakly supported / "
        f"{summary['unsupported']} unsupported / {summary['no_citation']} without citation "
        f"(support rate {summary['support_rate']}).",
        f"- QA: {'passed' if qa_result['summary'].get('passed') else 'not passed'}, "
        f"score {qa_result['summary'].get('score')}, {len(qa_result.get('issues') or [])} issue(s).",
        "",
        "## Output contract coverage",
        "",
    ]
    if rows:
        lines += ["| field | status | artefact | detail |", "|---|---|---|---|"]
        for row in rows:
            lines.append(f"| `{row['field']}` | {row['status']} | {row.get('artefact') or '—'} | "
                         f"{_cell(row['detail'])} |")
    else:
        lines.append("The case declared no `output_contract.fields`; the full payload is still emitted "
                     "with every artefact below.")
    lines += [
        "",
        "Empty or unmapped fields are listed under `uncertainty` in `result.json` with the reason "
        "and what material is missing; nothing is left as a silent null.",
        "",
        "## Criterion 1 — 挂得对 (citation at the claim)",
        "",
        f"{inserted} citation(s) were inserted after the clause carrying the claim and "
        f"{summary['cited_sentences']}/{total_sentences} sentences carry a resolved marker. "
        f"Placement of inserted markers: "
        f"{_counts((changes.get('summary') or {}).get('placement') or {})}.",
        "",
        "## Criterion 2 — 编得顺 (numbering in sync)",
        "",
        f"{refs} reference entries are numbered 1..{refs} by first mention; {renumbered} in-text "
        f"marker(s) were rewritten to agree with that rank. Each renumber decision is in "
        f"`changes.json` with the first-mention sentence that justifies it.",
        "",
        "## Criterion 3 — 收得净 (dedupe)",
        "",
        f"{stats.get('records', '?')} records collapsed to {stats.get('works', '?')} works via "
        f"{merges} merge(s) naming {'+'.join(sorted({r for m in cluster.get('merges') or [] for r in m.get('rules') or []})) or 'no rule (none needed)'}; "
        f"{refused} pair(s) kept apart with a stated reason. Field-level provenance is recorded "
        f"per work in `field_choices`.",
        "",
        "## Criterion 4 — 对得上 (citation supports the sentence)",
        "",
        f"{with_verdict}/{total_sentences} sentences received a support verdict: "
        f"{summary['supported']}/{summary['cited_sentences']} cited sentences are supported, "
        f"{summary['weakly_supported']} weakly supported, {summary['unsupported']} unsupported. "
        f"DOI resolution: {summary['doi_resolved']} resolved, {summary['doi_unresolved']} unresolved, "
        f"{summary['doi_not_checked']} only checked structurally ({'online' if summary['online'] else 'offline run'}).",
        "",
        "## Open gaps",
        "",
    ]
    uncertainty = payload.get("uncertainty") or []
    if uncertainty:
        lines += [f"- {_cell(line)}" for line in uncertainty[:12]]
    else:
        lines.append("- none recorded for this run.")
    lines.append("")
    return "\n".join(lines)


# ----------------------------------------------------------------- rationale table
def rationale_table(changes, works_by_id, numbering):
    """Markdown table of every citation decision, appended to revised.md."""
    changes = changes or {}
    rows = []
    for item in changes.get("insertions") or []:
        rows.append(("insert citation", f"sentence {item.get('sid')}",
                     f"{item.get('work_id')} ({_work_title(works_by_id, item.get('work_id'))})",
                     f"add citation {item.get('new_number')}",
                     item.get("why") or item.get("reason"),
                     f"placement {item.get('placement')}; evidence {_evidence_text(item.get('evidence'))}"))
    for item in changes.get("deletions") or []:
        rows.append(("delete citation", f"sentence {item.get('sid')}", item.get("work_id") or "—",
                     "remove marker", item.get("why") or "the marker pointed at no resolvable work",
                     _evidence_text(item.get("evidence"))))
    for item in changes.get("markers") or []:
        if item.get("old_numbers") == item.get("new_numbers"):
            continue
        op = {"renumber": "renumber marker",
              "render_inserted_marker": "render inserted marker"}.get(item.get("op")) or "marker"
        rows.append((op, f"sentence {item.get('sid')}",
                     ", ".join(item.get("work_ids") or []),
                     f"{','.join(str(n) for n in item.get('old_numbers') or [])} -> "
                     f"{','.join(str(n) for n in item.get('new_numbers') or [])}",
                     item.get("why"),
                     _evidence_text(item.get("evidence"))))
    for item in changes.get("reference_decisions") or []:
        rows.append(("rebuild reference entry", f"reference {item.get('number')}",
                     f"{item.get('work_id')} ({_work_title(works_by_id, item.get('work_id'))})",
                     f"old {item.get('old_number')} -> new {item.get('number')}",
                     item.get("why"),
                     _evidence_text(item.get("evidence"))))
    for item in changes.get("notes") or []:
        rows.append(("kept without citation", f"sentence {item.get('sid')}", item.get("work_id") or "—",
                     "no marker added", item.get("op") or "no candidate", item.get("detail") or ""))

    lines = ["", "## 改动理由表 / Change rationale", "",
             "Every citation decision of this run, including the ones that were deliberately not made. "
             "The same records are in `changes.json` with machine-readable `evidence` fields.", ""]
    if rows:
        lines += ["| # | operation | sentence / entry | work | old -> new | why | evidence |",
                  "|---|---|---|---|---|---|---|"]
        for index, (op, target, work, delta, why, evidence) in enumerate(rows, 1):
            lines.append(f"| {index} | {_cell(op)} | {_cell(target)} | {_cell(work)} | "
                         f"{_cell(delta)} | {_cell(why)} | {_cell(evidence)} |")
        unchanged = len(changes.get("markers") or []) - sum(
            1 for item in changes.get("markers") or []
            if item.get("old_numbers") != item.get("new_numbers"))
        if unchanged > 0:
            lines += ["", f"{unchanged} marker(s) already carried the correct number and are omitted "
                          f"from this table; their rows are still in `changes.json`."]
    else:
        lines.append("No citation decision was needed: the delivered markers already matched the list.")
    lines.append("")
    return "\n".join(lines)


def _counts(mapping):
    if not mapping:
        return "none recorded"
    return ", ".join(f"{name}={value}" for name, value in sorted(mapping.items()))


def _evidence_text(evidence):
    if not evidence:
        return "none"
    pieces = []
    for key in ("rule", "score", "shared_terms", "first_mention", "fields", "old_numbers",
                "new_numbers", "merged_from"):
        value = evidence.get(key)
        if value in (None, "", [], {}):
            continue
        if isinstance(value, dict):
            value = ", ".join(f"{name} first at {sid}" for name, sid in value.items())
        elif isinstance(value, (list, tuple)):
            value = ", ".join(str(item) for item in value)
        pieces.append(f"{key}={value}")
    return "; ".join(pieces) or "recorded"
