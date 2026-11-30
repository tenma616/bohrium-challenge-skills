# 06 · Evidence index: claim ↔ evidence ↔ test ↔ falsification

Every claim this submission makes about itself is listed with the artifact that proves it, the
test that guards it, and the observation that would falsify it. Tests live in
`tests/test_skill.py`; run them with `python3 -m pytest tests -q` (20 passed).

| # | Claim | Evidence | Test | Falsified if |
| --- | --- | --- | --- | --- |
| 1 | It reads every text material and classifies it | `result.json.sources` (9 entries with kind), CLI probe line `materials: N file(s)` | `test_cli_probe_reports_inventory`, `test_export_covers_every_contract_field` | a `.md`/`.yaml`/`.log` file in `/input` is absent from `sources` |
| 2 | It extracts the seven element categories with provenance | `demo/out/elements.json`, `coverage.svg` (7 rows) | `test_all_seven_element_categories_are_filled` | a category row has `required > 0` but no item with `file:line` while the material states it |
| 3 | It pulls argparse defaults out of code | `elements` params: `batch_size = 32` origin `code_default`, `train.py:19` | `test_argparse_defaults_are_extracted` | change `--batch-size` default in `train.py`; extraction must follow |
| 4 | It reports value conflicts with **both** sides | `methods.md` §Material conflicts C3: config 64 @`config.yaml:20`, code default 32 @`train.py:19`, draft 48 @`draft.md:6` | `test_value_conflict_reports_both_sides` | removing one side from `elements`/`conflicts` leaves the conflict intact or the remaining side unpinned |
| 5 | It detects train/test condition mixups | C1 (test result labelled validation, `draft.md:8` vs `metrics.csv:4`), C2 (checkpoint selected on test, `draft.md:7`) | `test_condition_mixup_is_detected` | a draft that says "we selected the checkpoint on test accuracy" yields no mixup |
| 6 | It flags numbers with no source | C4: `11.2M` @`draft.md:6` | `test_number_without_source_is_detected` | add `11.2M` to `DATASET.md`; the conflict must disappear |
| 7 | Every number in the output carries a marker | 172 markers, 0 uncited (C03/C04 pass) | `test_check_passes_on_the_fixture_package`, `test_check_fails_when_numbers_have_no_source` | insert `999 epochs` in `methods.md`; C03 must fail |
| 8 | The two sections are complete and filler-free | `demo/out/methods.md` (188 lines, 7 steps), `experiments.md` (54 lines), `filler_hits: []` | `test_compose_writes_two_sections_without_filler` | add "In recent years" to a section; `detect_filler` must catch it |
| 9 | Self-check score/`passed` follow the documented formula | `demo/out/self_check.md`: score 1.0, 11 checks, penalty 0 | `test_check_passes_on_the_fixture_package`, `test_check_fails_when_numbers_have_no_source` | a high-severity failure leaves `passed = True` |
| 10 | `result.json` answers every `output_contract` field | `output_contract.fields` all non-null, plus top-level keys | `test_export_covers_every_contract_field` | a field is present but null while its producer exists |
| 11 | Unknown contract fields are null and disclosed | `unmapped`, `uncertainty`, status `partial` | `test_export_marks_unknown_contract_field_null` | an unknown field silently disappears |
| 12 | Missing material degrades honestly | empty directory → exit 3, no crash | `test_cli_empty_input_exits_3`, `test_missing_materials_degrade_without_crashing` | an uncaught exception or a fabricated value on an empty package |
| 13 | CLI end-to-end works | `cli.py all` exit 0, 11 artifacts, 4 SVG, no `.jsonl` | `test_cli_all_end_to_end` | exit code != 0 or a missing artifact on the fixture package |
| 14 | Provenance beats a one-shot draft under the same checker | `demo/ab/benchmark.md`, citation ratio 100% vs 0% | `tools/benchmark.py` (rerun and diff) | the one-shot side scores >= the pipeline, or markers are added to the baseline and the score does not move |
| 15 | Output is deterministic | same input → same SVG heights/bytes; figure footer carries a source digest | manual: run `all` twice into two dirs and `diff -r` | any byte changes in `methods.md`, `experiments.md` or the SVG files (the `seconds` field is not part of the products) |
| 17 | Every grading criterion carries a parseable locator | `result.json.rubric_evidence`: 4 entries, `methods.md:157-168`, `methods.md:80`, `methods.md:112-118`, `gaps.md:5-16` | `test_rubric_evidence_locators_point_at_real_output` | a locator names an artifact that was not written or a line range outside it |
| 18 | `self_report.md` states the seven fill rates and the four-criteria assessment in one page | `demo/out/self_report.md`: 7 category rows + total, `## 3. Conflict adjudications`, `## 4. Four-criteria self-assessment` | `test_self_report_has_seven_category_rows_and_sections` | a category row or the total row disappears |
| 19 | Missing fields are never silently omitted | `completeness.missing` set equals `coverage.rows[*].missing_items`; each has a `Gxx` gap id and a backticked line in `methods.md` | `test_missing_list_matches_coverage_on_sparse_package` | a field is `missing` in coverage but absent from `completeness.missing` / `methods.md` |
| 20 | `self_check.md` cannot drift from `result.json` | `## Run facts` rows are generated from the same dict as `result.json.run_facts` | `test_self_check_run_facts_match_result_json` | an edited `result.json` number that does not change `self_check.md` |
| 16 | Reviewer can re-check each claim in minutes | `evidence_index.md` table: assertion → `file:line` → grep command | `07-reviewer-guide.md` walkthrough | a row in `evidence_index.md` cites a line that does not contain the value |

## What the evidence does **not** cover

- It does not prove the underlying science (whether the model works). It proves the writing is
  complete, traceable, reproducible from the stated materials, and bounded to the evidence.
- It does not verify a baseline that only exists in another paper; those rows are marked
  "reported, not rerun".
- `calc` numbers are verified against their input rows by formula, not by re-running training.
