# Output contract

`finalize` writes `result.json` into `--out`. Field names follow the case's
`output_contract` when one is present; otherwise the canonical names below are used.

```json
{
  "case_id": "demo-en-to-zh",
  "task": "translate the paper",
  "status": "ok",
  "document": {
    "title": "Electro-optic Modulation in Thin-Film Lithium Niobate",
    "path": "/app/output/document.md",
    "units": 9,
    "translated": 9,
    "pages": 1,
    "target_language": "zh",
    "source_language": "en"
  },
  "translation": {
    "units": [{"unit_id": "u0003", "page": 1, "spans": ["p0001_b002"],
               "source": "...", "target": "...", "source_sha256": "...",
               "role": "body", "section": "Abstract", "issues": []}],
    "glossary": {"terms": [...]},
    "score": 0.956
  },
  "qa": {"summary": {...}, "issues": [...]},
  "sources": [{"page": 1, "block_id": "p0001_b002", "text_sha256": "..."}],
  "uncertainty": [],
  "notes": [],
  "artifacts": {"document_md": "...", "qa_report": "...", "units_json": "..."}
}
```

## Status semantics

| status | meaning |
| --- | --- |
| `ok` | every unit translated; the run delivered what it promised |
| `partial` | some units were never translated; the missing ids are listed in `quality.missing_units` and `uncertainty` |
| `failed` | no translation at all (encrypted, corrupt, no PDF engine, or no material found) |

`status` is deliberately narrow: it answers *did the pipeline deliver a translation of
everything it could read*. Unconfirmed glossary terms, high-severity QA issues, missing
placeholder tokens and contract fields that could not be mapped do **not** silently turn
`ok` into `partial`; they accumulate in the `quality` block (with `verdict` =
`clean` / `attention` / `incomplete` / `failed`) and are copied verbatim into
`uncertainty`. A reviewer can therefore tell "the run is incomplete" (`status`) apart from
"the run is complete but has warnings" (`quality`).

## Evidence blocks

Every result carries four additional blocks, computed from the live run (`scripts/report.py`):

* `rubric_evidence` — exactly four entries with **only** `criterion`, `claim`, `artifact`,
  `locator`, `value`, one per criterion `任务完成度` / `结果正确性` / `完整性` / `可核验性`.
  Locators use the `artifact:needle` form and resolve inside the shipped output directory,
  e.g. `document.md:u0001`, `qa_report.json:placeholders_missing`,
  `document.md:## Terminology used`, `units.json:u0001`.
* `contract_completeness` — `required` / `covered` / `complete` / `missing` plus one row per
  declared `output_contract.fields` entry (`present`, `value_type`, `locator`). A list value
  counts as present even when empty (an honest empty `uncertainty` is still delivered).
* `contract_uncertainty` — one line per field that is declared but has no artifact mapping,
  plus declared-but-unmapped extras. These lines are also appended to `uncertainty`.
* `decisions` — per glossary lock (`why`, `evidence.locked_at` / `evidence_units` /
  `variants`), per insertion (`chunk_id` or `unit_id`, `position`, accepted/missing counts)
  and per placeholder restoration (`occurrences_in_answer`, `raw_present_in_target`).
* `self_report_markdown` — the same content rendered as markdown tables, identical to the
  written `self_report.md`.
* `quality` — `verdict`, `unresolved[]`, missing units, placeholder accounting, glossary
  gaps and contract gaps.
* `searched_materials` — the paths/extensions where input material was looked for, empty when
  found.

`docs/06-evidence-index.md` maps each criterion to the artifact it points at and how to
re-resolve it: `python3 -c "import json,report; ... verify_rubric_evidence(result, out)"`.

## Anchors

Every translated unit in `document.md` ends with `[p<page> <unit_id> | <span ids>]`, for
example `[p3 u0012 | p0003_b004 p0004_b000]`. The same ids appear in `sources[]` and in
`units.json`, so an anchor can be resolved to a page, a block and a source hash without
re-parsing the PDF.

## Placeholders

Source text in prompts replaces protected spans with `⟦<code><n>⟧` where the code is one of
`N` (quantity/number), `C` (citation), `R` (figure/table/equation reference), `F` (formula),
`W` (URL/DOI/email). Restoration requires each token exactly once. `qa_report.json` reports
`placeholders_expected`, `placeholders_missing`, `placeholders_extra` and any order change
(order changes are low severity, because natural word order legitimately differs).

## Quality score

`score = 1 - penalty / (3 × units)`, with high/medium/low issues weighted 3 / 1 / 0.4 and
capped. `check` exits 2 below `--threshold` (0.8). The score is a gate, not a grade: its job
is to stop a document with dropped numbers or mismatched terminology from being shipped.

## Files written

| File | Content |
| --- | --- |
| `result.json` | the machine-readable deliverable above, including the evidence blocks |
| `document.md` | the translated document with per-unit anchors, glossary and QA report |
| `qa_report.json` | summary + issue list |
| `units.json` | unit records with source text, spans, hashes (audit trail) |
| `units.svg` | page-by-page coverage figure (when units exist) |
| `glossary.svg` | every locked term and whether it held (when terms exist) |
| `glossary.json` | the glossary as written in the run |
| `self_report.md` | prose version of the evidence blocks (`self_report_markdown`) |
| `report.md` | short run report; on an empty input it states what was searched |

On an empty input the run still writes `result.json`, `document.md`, `qa_report.json`,
`units.json`, `self_report.md` and `report.md`, with `status: failed`,
`quality.verdict: failed` and `searched_materials` populated, then exits `0` unless
`SKILL_STRICT_EXIT=1` is set.
