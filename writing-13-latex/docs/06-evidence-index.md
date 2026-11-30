# Evidence index

| claim in the report | evidence | how a reviewer falsifies it |
|---|---|---|
| "15 findings across 4 files" | `diagnosis.json.findings` | count them; each has `file:line:col`, rule family, severity and a suggestion |
| "9 high before, 5 after" | `diagnosis.json.summary`, `diagnosis_after.json.summary` | diff the two summaries |
| "5 edits applied" | `changes.json.changes` with `reason`, before/after ≤200 chars, `reversible: true` | apply the ledger by hand to `src/` |
| "6 refusals, each with a reason" | `changes.json.refused[].reason` + `diagnosis.json.findings[].not_auto_fixable_reason` | check the reason names a decision only the author can make |
| "the patch is exactly the applied ledger" | `diff.patch` (5 hunks) and `result.json.verification.patch_verified` | count `^@@` lines; `patch -p1 -R` on `src/` returns the input |
| "the four criteria are answered" | `result.json.rubric_evidence` (4 × 5 keys, every `locator` present in `diagnosis.json`) | look up each locator; `test_rubric_evidence_locators_resolve_to_findings` does it |
| "what is not verified is named" | `self_report.md` §5 "Unverified (未验证)", `result.json.uncertainty` | diff the two lists |
| "cleveref moved behind hyperref" | `changes.json` + `src/main.tex` preamble order | grep the two line numbers |
| "duplicate label renamed, first target kept" | `changes.json` + both `\label` lines | `grep -n "sec:intro"` |
| "brace closed inside the body" | `changes.json` + `src/main.tex` | check the `}` sits before `\end{document}` |
| "no PDF was claimed" | `build_report.json.compile_not_verified`, `rubric_evidence[0].claim` | open the file; `pdf` is null |
| "the commands would work elsewhere" | `build_report.json.commands` | run them on a TeX-enabled machine |
| "duplicate DOI found" | `bib_report.json.duplicates[].rule == "same_doi"` | compare the two entries |
| "template class missing" | `template.json` (`fixtures/migrate`) | look for `template.cls`; it is absent |
| "fixing twice changes nothing" | `tests/test_skill.py::test_fixing_twice_changes_nothing_the_second_time` | run the test |
| "the patch hunks equal the applied edits" | `tests/test_skill.py::test_diff_patch_hunks_match_applied_edits` | run the test |

Reproduce everything:

```bash
.venv/Scripts/python -m pytest tests -q
.venv/Scripts/python skill/scripts/cli.py all --input fixtures/project --work tmp/w --out tmp/o
.venv/Scripts/python tools/benchmark.py
```
