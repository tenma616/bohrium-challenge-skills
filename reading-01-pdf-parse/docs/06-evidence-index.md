# Evidence index

Where each claim in this submission can be checked. Every row names a file and,
where it exists, the check that fails if the claim stops being true. The
`EVIDENCE.md` at the bundle root is the short version of this page: it carries the
four `rubric_evidence` rows, the contract completeness numbers and the benchmark
figures copied from the demo run.

## 瀹為檯鏁堟灉 / Effect

| claim | evidence | fails if |
| --- | --- | --- |
| full text in correct multi-column order | `docs/04-benchmark.md`, `tools/benchmark.py`, `tests/test_skill.py::test_two_column_reading_order` (and f02/f09/f10 variants) | LCS drops below 0.99 |
| headings, captions, footnotes, references are separated from body | `layout.assign_roles`, `tests/test_skill.py::test_furniture_does_not_leak`, `test_captions_and_footnotes` | a running head appears inside a paragraph |
| tables keep rows/cells and merged cells stay empty | `tables.py`, `tests/test_skill.py::test_merged_cell_not_invented`, `test_cross_page_table_merge` | a merged cell is filled by guessing |
| formulas keep superscript/subscript and Greek letters | `formulas.py`, `tests/test_skill.py::test_formula_scripts_and_greek` | `^{}`/`_{}` lost or Greek chars replaced |
| every unit is traceable to page + block | `assemble.py` anchors, `selfcheck.check_evidence`, `blocks.jsonl` | an anchor does not resolve |
| the reading order is visible, not just asserted | `render.layout_svg` 鈫?`demo/out/layout_p1.svg` (badges = `order`, dashed = furniture), `reading_order.md` (Mermaid chain) | badges interleave the two columns by row |
| unreadable content is reported, not invented | `ocr.py`, `docs/05-limitations.md`, `tests/test_skill.py::test_scanned_page_reports_honestly` | `status` says ok while a page is blank |
| each judged criterion has a located claim | `result.json.rubric_evidence` (exactly four entries, `artifact` + resolvable `locator` + numeric `value`); `tests/test_skill.py::test_rubric_evidence_locators_resolve_in_artifacts` | a locator does not resolve in the shipped artifacts |
| the contract was answered field by field | `result.json.contract_completeness` (`filled` / `missing` per field) + one `uncertainty` line per missing field; `test_contract_completeness_lists_every_contract_field` | a contract field is silently absent |
| the run reports what it parsed and what it missed | `result.json.self_report_markdown` = `demo/out/self_report.md`; `test_self_report_contains_the_run_numbers` | the numbers in the report disagree with `stats` |

## 浣跨敤澧炵泭 / Gain over the baseline agent

| claim | evidence | fails if |
| --- | --- | --- |
| better reading order than `get_text("text")` | benchmark table: mean 0.967 vs 0.442 | the delta disappears |
| better than "sort words by y then x" | same table, sorted baseline column | 鈥?|
| cheaper than doing it by hand | 240-page PDF in ~1 s; 22-page real PDF in 5.3 s (`outputs/robustness_report.md`) | parse time approaches the 900 s budget |
| the gain is verifiable | `tools/benchmark.py` regenerates the table from the fixtures; `demo/ab/benchmark.json` is the raw run; `demo/ab/benchmark.svg` is the same data as a chart | the JSON no longer matches the table |
| the run is cheaper because it stops when it should | `test_empty_input_still_writes_result_and_report`: no PDF 鈫?`result.json` + `report.md` in one pass, exit 0 | the CLI exits non-zero with no artifacts |

## 鍒涙柊澧炵泭 / Novelty

| claim | evidence |
| --- | --- |
| occupancy-profile gutter detection survives spanning titles | `layout._occupancy_profile`, `_choose_gutters` (low-occupancy threshold `max(1, 0.22*peak)`), three-column fixture |
| band separators fix cross-column reading order | `layout.fragment_page`, band-order regression noted in the commit history |
| block-level (not line-level) formula detection | `formulas._visual_rows`; f05 fixture where a line-level approach splits `E = mc^2` |
| OCR blocks are re-inserted before layout, so scans get column order | `ocr._blocks_from_lines` produces `p####_o###` blocks consumed by `layout.fragment_page` |
| page-level fallback keeps the same document model | `extract_basic.py` (pdftotext XHTML -> pages/blocks/lines/spans) |
| the evidence layer is derived, not hand-written | `report.py` computes all four rubric entries from `sources`/`tables`/`formulas`/`stats`; `report.failure_result` emits the same shape with zeros when nothing was parsed |

## 鍙潬浣撻獙 / Reliability

| claim | evidence |
| --- | --- |
| deterministic | no sampling, no network, no model at run time; same input bytes -> same outputs |
| degrades instead of crashing | encrypted, truncated, rotated, scanned fixtures; each has a test |
| failures are explicit | `status` 鈭?ok/partial/failed means delivery; `quality.unresolved` names the document gaps; `audit` exits 2 below 0.8 |
| bad input still produces artifacts | `cli._write_failure` + `cli._demote_exit`: empty input 鈫?`result.json` + `report.md`, exit 0; `SKILL_STRICT_EXIT=1` restores code 3 |
| callable in one command | `SKILL.md` quick start (`all`, or `parse` = `export`); `examples/minimal_call.md` |

## 鐢熸€佽础鐚?/ Ecosystem

| claim | evidence |
| --- | --- |
| documentation | `SKILL.md` + `docs/00`鈥揱docs/07` + `environment/resources.yaml`; `docs/07-reviewer-guide.md` is the ten-minute check; `EVIDENCE.md` is the one-page index |
| reusable resources | the bundle is plain text only (`.md .py .json .yaml .yml .svg .txt .bib`), no binaries; exact file count and byte size are in `EVIDENCE.md` |
| shareable | flat layout: `SKILL.md` + `scripts/` + `docs/` + `environment/` + `examples/` + `evidence/`, so it can be copied into any agent's skill directory |

## Reproducing the numbers

```bash
python -m pytest tests -q                  # 26 tests, includes the evidence-layer and bad-input tests
python tools/benchmark.py --json demo/ab/benchmark.json --md demo/ab/benchmark.md --svg demo/ab/benchmark.svg
python skill/scripts/cli.py all --input demo/input --work demo/work --out demo/out
```
