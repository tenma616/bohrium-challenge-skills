# Output contract

`/app/output/result.json` is the graded artefact; `notes.md` is the human-readable version of the same data.

## Top level

| key | type | meaning |
|---|---|---|
| `case_id` | string | copied from `case.json` (`case_id`, `id` or `caseId`) |
| `task` | string | `task.md` content, plus `--task` if given |
| `status` | `ok` / `partial` / `failed` | `ok` only when QA passes |
| `document` | object | `{path, title, authors, pages, text_layer, encrypted, sha256}` |
| `sections` | array | `{section_id, title, path, level, pages, chunks, tokens}` in paper order |
| `notes` | array | one note per section (`section_id`, `title`, `note{…}`, `issues`) |
| `card` | object | `research_question`, `data`, `methods`, `findings`, `limitations`, `conclusions`, `evidence` |
| `knowledge` | array | `{kp_id, kind, term, statement, evidence[], merged_from[]}` |
| `qa` | object | verifier summary (see below) |
| `sources` | array | `{page, section_id, block_id, text_sha256, quote}` for every anchor |
| `tables` | array | `{table_id, page, last_page, rows, markdown, continued}` |
| `equations` | array | `{block_id, page, structured, latex_hint}` |
| `uncertainty` | array | explicit reasons the notes may be incomplete |
| `artifacts` | object | paths of `notes.md`, `card.json`, `knowledge.json`, `qa_report.json` |
| `tables_seen`, `equations_seen`, `pages` | int | quick counters |

Optional contract fields from `case.json` are mapped by name: `notes`/`summary`/`document` → `notes.md` path, `card`/`paper_card` → `card.json` path, `knowledge`/`points` → `knowledge.json` path, `qa`/`quality`/`check` → the QA object, `sources`/`evidence` → `sources`. Unknown field names are set to `null` and recorded in `uncertainty` rather than invented.

## Note schema

```json
{"purpose": "…", "approach": "…", "results": "…", "conclusions": "…", "data": "…",
 "key_numbers": ["…"], "preconditions": ["…"], "limitations": ["…"],
 "evidence": [{"page": 1, "block_id": "p0001_b017#f15", "quote": "…"}]}
```

Empty fields are allowed but reduce `field_presence`; a note with every field empty is treated as missing for coverage.

## Anchors

Two forms appear in the Markdown and JSON:

- inline note anchor: `[p3 s05 | p0003_b004]` — page, section id, block id;
- evidence entries keep `page` + `block_id` + `quote`.

`verify.check_anchor` requires `quote` to be a whitespace-normalised, case-insensitive substring of the block text on that page. Ellipses (`…`) split a quote into pieces, each of which must appear.

## QA summary

```json
{"sections": 8, "covered": 8, "coverage": 1.0, "anchors": 22, "anchor_validity": 1.0,
 "issues": 0, "by_kind": {}, "by_severity": {}, "knowledge_items": 13,
 "score": 1.0, "threshold": 0.8, "passed": true}
```

`score = 1 - penalty / (3 × sections)`, penalty weights `high=3, medium=1, low=0.4`; when `coverage < 1` the score is multiplied by `0.6 + 0.4 × coverage`. `passed` is `score >= threshold`.

## Status semantics

| status | when |
|---|---|
| `ok` | QA passed, every section has a note, no high-severity issue |
| `partial` | QA failed, sections missing, OCR used on some pages, encrypted or truncated source |
| `failed` | no readable material, no sections, or the reader raised |

`uncertainty` always explains a non-`ok` status in plain language; it is never a generic "some data may be missing" string.
