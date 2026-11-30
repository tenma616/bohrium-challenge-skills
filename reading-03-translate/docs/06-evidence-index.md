# Evidence index (criterion → artifact)

This is the one-page map from the four scoring criteria to the files that prove them.
Every claim below is computed by `scripts/report.py` from a live run and written into
`result.json` as `rubric_evidence`; the numbers quoted are the ones in `demo/out/result.json`
(demo case `demo-en-to-zh`: 9 units, 22 protected spans, 6 locked terms).

| Criterion | `rubric_evidence` locator (demo) | Artifact | What to check there | Demo value |
| --- | --- | --- | --- | --- |
| 任务完成度 | `document.md:u0001` | `document.md` + `units.json` | every source unit has an anchored translation; `status` is `ok`/`partial`/`failed` | 9/9 units translated (100%), status `ok` |
| 结果正确性 | `qa_report.json:placeholders_missing` | `qa_report.json` | protected spans restored exactly once, glossary enforced | spans 22/22, `placeholders_missing` 0, glossary violations 0, score 0.956 |
| 完整性 | `document.md:## Terminology used` | `document.md` + `contract_completeness` | contract fields 4/4 covered; all glossary terms and all units present | 4/4 fields, 6 terms, 9 units |
| 可核验性 | `units.json:u0001` | `units.json` + anchors | every unit has page, span ids and `source_sha256`; every paragraph in `document.md` ends with `[p<page> <unit_id> | <spans>]` | 9 units with page + spans + sha256, 9 anchored units |

## Re-resolve a locator mechanically

A locator is `artifact:needle`. It resolves when the artifact exists under the output
directory and contains the needle:

```bash
$env:PYTHONPATH="$PWD/skill/scripts"
.\.venv\Scripts\python.exe -c @"
import json, report
out = 'demo/out'
result = json.load(open(out + '/result.json', encoding='utf-8'))
ok, rows = report.verify_rubric_evidence(result, out)
print('all locators resolve:', ok)
for row in rows: print(row['criterion'], row['locator'], row['resolves'])
"@
```

The same call is asserted by `tests/test_skill.py::test_rubric_evidence_has_four_resolving_locators`.
`report.resolve_locator(locator, root)` refuses paths that escape the output directory, so the
evidence can never point at something that is not shipped.

## Contract coverage

`contract_completeness` has one row per field declared in the case's `output_contract.fields`
(`field`, `present`, `value_type`, `locator: result.json:<field>`). An empty list counts as
present — an honest empty `uncertainty` is delivered, not missing. Declared fields with no
artifact mapping land in `missing` and in `contract_uncertainty`, and are copied into the
top-level `uncertainty`. `demo/out`: 4/4 required, `complete: true`.

## Decisions

`decisions` explains every machine choice, so nothing is silent:

* `glossary_locks` — one per locked term: `why`, `evidence.locked_at`, `evidence_units`,
  `variants`, `locator` (`result.json:glossary`). Demo: 6.
* `insertions` — per chunk when chunk metadata is available (`chunk_id`, units, accepted /
  missing counts), per unit otherwise; `position` is the slot in `document.md`. Demo: 2 chunks.
* `placeholder_restorations` — per restored token: `kind`, `raw`, `occurrences_in_answer`,
  and `raw_present_in_target` (does the raw number/citation actually appear in the final
  target?). Demo: 22.

## Quality and status

`status` is only about delivery: `ok` = all units translated, `partial` = units missing,
`failed` = no translation. Warnings live in `quality`: `verdict` (`clean`/`attention`/
`incomplete`/`failed`), `unresolved[]`, missing units, placeholder accounting, glossary gaps,
contract gaps. The `quality.unresolved` lines are also appended to `uncertainty`, so
`uncertainty` is never used as a quiet dumping ground. Demo: `verdict: clean`,
`unresolved: []`.

## Self-report

`self_report_markdown` in `result.json` is byte-identical to `self_report.md` (the prose
version with Outcome / Contract coverage / Rubric evidence / Quality / Decisions / Evidence
files / Reproduce tables), and `report.md` is the short run report. Both are regenerated on
every `finalize`, including the empty-input path, where `report.md` names the directories and
extensions that were searched and `searched_materials` records them.

## Reproduce offline

```bash
$env:PYTHONIOENCODING='utf-8'
.\.venv\Scripts\python.exe skill\scripts\cli.py finalize --work tmp\demo3 --out demo\out \
  --case-id demo-en-to-zh --title "Electro-optic Modulation in Thin-Film Lithium Niobate"
.\.venv\Scripts\python.exe tools\benchmark.py --work tmp\demo3 --out demo\ab
.\.venv\Scripts\python.exe -m pytest tests -q     # 25 tests
```

`tmp/demo3` is the prepared-and-translated work directory shipped for reproduction; it is not
part of the submission, and `finalize` alone rebuilds every file in `demo/out/` from it.
