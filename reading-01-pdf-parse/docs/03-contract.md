# result.json contract

Top level:

| Field | Type | Meaning |
| --- | --- | --- |
| `case_id` | string | echoed from `case.json`, or `unknown` |
| `status` | `ok` \| `partial` \| `failed` | **delivery** state, not a document score, see below |
| `task` | object | the contract fields detected in the task file, echo only |
| `document` | object | `path`, `pages`, `title`, `authors`, `text_layer`, `encrypted` |
| `answer` | object | the extraction result, see below |
| `stats` | object | page/block/table/formula counts, per-stage seconds |
| `sources` | array | `{page, block_id, text_sha256}` for every unit |
| `tables`, `formulas`, `structure` | arrays/objects | structured detail |
| `contract` | object | `{kind, names, source}` when a case contract was detected |
| `contract_completeness` | object | per contract field `filled` / `missing`, see below |
| `uncertainty` | array of strings | everything doubtful, in plain language; one line per missing contract field |
| `quality` | object | document-level gaps: `clean`, `unresolved`, `human_decisions_required`, `checks`, `delivery` |
| `rubric_evidence` | array | exactly four `{criterion, claim, artifact, locator, value}` entries |
| `decisions` | array | per reading-order / table / formula decision: `kind`, `decision`, `why`, `evidence` |
| `self_report_markdown` | string | the same text as `self_report.md` |
| `failure` | object | only on a failed run: `reason`, `message`, `looked_for` (also at top level as `looked_for`) |
| `looked_for` | object | only on a failed run: searched input/work/out paths and the PDFs found |
| `notes` | array of strings | what the run did (OCR used, fallbacks taken) |
| `artifacts` | object | `document_md`, `blocks_jsonl`, `result_json`, `layout_svg`, `reading_order_markdown`, `self_report_markdown` |

`answer` fields:

* `title`, `authors` — first-page title block and author line, empty when absent.
* `sections` — `{title, level, page}`; the tree comes from font-size
  headings, numbering patterns and known section names.
* `abstract` — only text under an actual Abstract heading; empty otherwise, with
  the reason appended to `uncertainty`.
* `references`, `footnotes`, `captions` — lists of `{text, page, block_id}`.
* `tables` — `{table_id, page, last_page, rows, header, markdown, continued}`.
  Merged cells are `""`, never guessed.
* `equations` — `{text, structured, latex_hint, eqno, page, block_id}` where
  `structured` uses `^{...}`/`_{...}`.
* `full_text` — markdown with `[p<page> <block_id>]` after each unit.
* Task-specific fields (when the contract names them) are filled only from
  extracted evidence; a missing field is reported in `uncertainty`, not invented.

## Anchors

Format: `[p12 p0012_b003#f1]` — page number, then the block id as it appears in
`blocks.jsonl` (`#fN` is a fragment produced by column splitting, `_oNNN` marks
an OCR block). Anchors are stable for a given PDF and appear both in
`document.md` and in every `sources[].block_id`.

## `rubric_evidence`

Exactly four entries, one per judged criterion:

```json
{"criterion": "可核验性", "claim": "22 个源锚点写入 result.json …",
 "artifact": "result.json", "locator": "page 1 block p0001_b002#f0", "value": 22}
```

`value` is always a number computed from this run (block/table/formula/source
counts), never a constant. `locator` is machine-resolvable:

* `page <n> block <block_id>` — `block_id` appears in `sources` for page `n`;
* `table <table_id> row <k>` — `table_id` is in `tables` and row `k` (1-based)
  exists.

`artifact` is a file name that exists in the output directory. A run that parsed
nothing still emits four entries, all with `value: 0` and
`locator: "quality.unresolved"`, so the shape is stable for automated graders.

## `contract_completeness`

```json
{"kind": "fields", "source": "case.json", "total": 8, "filled": 4, "missing": 4,
 "complete": false, "filled_fields": ["title", "authors", "sections", "full_text"],
 "missing_fields": ["abstract", "tables", "equations", "references"],
 "fields": [{"field": "abstract", "status": "missing", "where": "answer.abstract"}]}
```

Every field named by the case contract is listed exactly once. A value counts as
filled when it is a non-empty string/list/object or a number (0 and `false` count
as filled); `null`, `""` and empty containers are missing. Each missing field gets
one `uncertainty` line saying what the material lacked (e.g. "no Abstract heading
found", "no vector grid or ruling lines"), so a missing field is never silent.

## `quality`

```json
{"status_meaning": "承诺的产物都已交付；文档内容层面的缺口仍列在 unresolved …",
 "clean": false, "unresolved": ["…"], "human_decisions_required": [
   {"item": "abstract", "why": "…", "locator": "answer.abstract",
    "action": "confirm the field from the PDF or leave it empty"}],
 "checks": {"pages_accounted": "2/2", "readable_pages": "2/2",
            "contract_filled": "4/8", "traced_blocks": 22},
 "delivery": {"files": ["blocks.jsonl", "document.md", "layout_p1.svg",
                        "reading_order.md", "result.json", "self_report.md"]}}
```

`quality.clean` is `true` only when `unresolved` and `human_decisions_required`
are both empty. It is never forced clean.

## Status semantics (delivery, not perfection)

* `ok` — every promised artifact was written, all pages parsed, no human decision
  needed. The document can still have gaps: those live in `quality`, not here.
* `partial` — artifacts written, but a page is unreadable/OCR-limited or a
  contract field needs a human; `quality.unresolved` is non-empty.
* `failed` — nothing could be parsed (encrypted without password, no PDF, no text
  engine, exception before any document). `result.json` + `report.md` are still
  written and explain what was looked for.

## Failed-run output

When no material is found the CLI writes `result.json` with `status: failed`,
`failure: {reason, looked_for, message}` (where `looked_for` echoes the input /
work / out paths and the PDFs found), zeroed `stats`, all-missing
`contract_completeness`, empty `decisions`, four zero-valued `rubric_evidence`
entries, plus `report.md`. The process then exits 0 because `result.json` exists;
`SKILL_STRICT_EXIT=1` keeps the raw exit code 3.

## selfcheck.json

`{score, checks: [{name, passed, detail}]}` written to `--work`. Score is the
fraction of passed checks; `audit` fails below 0.8.
