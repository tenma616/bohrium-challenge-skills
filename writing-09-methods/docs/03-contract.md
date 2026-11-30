# 03 · Contract: `result.json`

`result.json` is the single file a grader or downstream tool needs. It contains **one top-level key
per `output_contract.fields` entry**, plus the `output_contract` block that documents the mapping.

## Top level

| key | type | meaning |
| --- | --- | --- |
| `case_id` | string | `case.json.case_id`; empty string if the case file is unreadable (reported in material issues) |
| `status` | `ok` \| `partial` \| `failed` | see semantics below |
| `methods_markdown` | string | full Methods section, marker convention explained at the top |
| `experiments_markdown` | string | full Experiments section |
| `param_table` | list | rows `{name, value, unit, scope, source, sources, conflict}` |
| `elements` | object | the seven categories (`steps/settings/params/datasets/baselines/repro/limits`) with provenance |
| `evidence_index_markdown` | string | assertion → evidence → re-check command table |
| `checks` | object | `{summary, checks}`, the 11 checks and the score |
| `gaps` | object | `{gaps, counts}`, the follow-up checklist |
| `uncertainty` | list of strings | every unresolved conflict, high-severity gap, material issue, unknown contract field, failed check |
| `sources` | list | one entry per material file read: `{file, bytes, kind, lines}` |
| `notes` | list of strings | how the document was produced, language, marker counts, score |
| `artifacts` | list | every written file `{name, path, bytes}` |
| `figures` | object | figure name → `{path, bytes}` |
| `rubric_evidence` | list | one record per grading criterion: `{criterion_id, criterion, claim, artifact, locator, value, status}`; `locator` is `<artifact>:<start>[-<end>]` (1-based lines of that artifact in this run) |
| `completeness` | object | `{rows, totals, overall_coverage, missing, needs_followup, disclosed_gaps, gap_counts, conflict_count}` — the task requirement → output mapping behind the Methods completeness matrix |
| `self_report_markdown` | string | the full `self_report.md` text (one-page evidence summary) |
| `run_facts` | object | the numbers repeated in `self_check.md`: score, coverage filled/required/overall, conflict and gap counts, missing/follow-up counts, rubric evidence count, artifact count |
| `coverage` | object | `elements.coverage(...)`: per-category required/filled/missing/follow-up/ratio |
| `element_source_rows` | list | element → value → source locators (`file:line#start-end`) → how the value was judged |
| `source_stats` | object | marker counts per section/file and number counts (C03/C04 corpus) |
| `output_contract` | object | `{raw, fields, unmapped, note}`; `fields` maps every contract field name to its value |

Each contract field name also appears as a top-level key, so both of these work:

```python
result["methods"]                    # contract-shaped access
result["methods_markdown"]           # named access
```

## `output_contract` block

```json
"output_contract": {
  "raw": { "fields": [ ... ], "status_values": [...], ... },
  "fields": { "methods": "<markdown>", "checks": { ... }, "gaps": { ... } },
  "unmapped": [],
  "note": "each output_contract field name is also present as a top-level key of this document"
}
```

Producer map (case-insensitive prefix matching is not used; names are matched exactly, with a
small alias table): `methods`/`methods_markdown` → Methods text, `experiments`/
`experiments_markdown` → Experiments text, `parameters`/`param_table` → parameter table,
`elements` → element graph, `evidence`/`evidence_index` → evidence index, `checks`/`check` →
self-check, `gaps`/`gap` → gap list, `uncertainty` → uncertainty list, `sources`, `notes`,
`artifacts`, `figures`.

A contract field with no producer is set to `null` **and** listed in `unmapped` and in
`uncertainty` — it is never filled with a placeholder. That case also forces status `partial`.

## `status` semantics

| value | when | consequence |
| --- | --- | --- |
| `ok` | two sections produced, self-check passed, all contract fields mapped, four figures written, `case_id` known | deliverable is ready for review |
| `partial` | sections produced but at least one of: self-check failed, an unknown contract field, a figure failed to render, `case_id` missing | deliverable is still written and complete where possible; `uncertainty` explains what is missing |
| `failed` | neither section could be produced (no usable material at all) | CLI exits 3 before export, so this is mainly a defensive value |

Important: `ok` means **the pipeline's own job is complete**, not that the source materials are
clean. The fixture package has 4 detected conflicts and 10 follow-up questions and still returns
`ok`, because reporting them is the task. The conflicts are listed in `uncertainty` and
`methods.md` §Material conflicts; nothing is hidden.

## `checks` (self-check summary)

```json
"summary": {
  "score": 1.0, "passed": true, "threshold": 0.8,
  "issues": [], "counts": {"high": 0, "medium": 0, "low": 0, "failed": 0},
  "checks": 11, "penalty": 0.0
}
```

Formula: `score = 1 − penalty / (3 × 11)`, with penalties high = 3, medium = 1, low = 0.4;
`passed = score ≥ threshold and counts.high == 0`. Each check entry is
`{id, title, severity, status, detail, items}`.

| id | check | severity |
| --- | --- | --- |
| C01 | materials present and readable | high |
| C02 | seven element categories filled | high |
| C03 | every number carries a source marker | high |
| C04 | no fabricated numbers (every number is in the materials, `calc` backed by rows) | high |
| C05 | train/validation/test conditions do not mix | high |
| C06 | seeds and repeat count are stated | medium |
| C07 | limitations name ≥2 concrete failure scenarios, no boilerplate | high |
| C08 | no filler phrases, no overclaiming | high |
| C09 | both sections exist and the marker convention is explained | medium |
| C10 | every `output_contract` field has a producer | medium |
| C11 | missing information is disclosed, not invented | medium |

## Side files

| file | role |
| --- | --- |
| `methods.md` / `experiments.md` | the same text as `result.json`, convenient to paste into a manuscript |
| `elements.json` | full element graph, for a reviewer who wants to audit extraction |
| `gaps.md` | questions for the authors, ranked by severity |
| `evidence_index.md` | assertion → `file:line` → command that re-checks it, plus the `element → source (file:line#char range) → how judged` table |
| `self_report.md` | one page: seven-category fill rates, source count per number, conflict adjudications, four-criteria self-assessment |
| `self_check.md` | the 11 checks with details, the score, and a `Run facts` table identical to `result.json["run_facts"]` |
| `figures/*.svg` | deterministic figures (no external font/script) |
