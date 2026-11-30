# Evidence index

| statement | evidence | how to falsify |
|---|---|---|
| markers are renumbered by first mention | `numbering.svg`, `result.json → references[].old_number` | any gap or repeat in the numbering |
| the list contains only cited works | `result.json → references`, `uncited` | an entry with no citing sentence |
| duplicates merge only under a named rule | `dedupe.svg`, `merges[].rules` | a merge without `rules`/`evidence` → QA fails |
| same-author-different-paper is not merged | `refused[]`, `dedupe.svg` dashed pair | two works with different DOIs merged |
| citations are placed at the claim clause | `citation_map.svg`, `changes.insertions[].placement` | a marker at a paragraph end |
| support is judged per sentence | `verification.verdicts` | a supported verdict whose title shares no term |
| protected spans survive the rewrite | `qa_report.json` (`protected_span_lost`) | a lost `Fig. 1`/DOI/URL |
| every criterion is backed by a locatable record | `result.json → rubric_evidence` | a locator that does not resolve in its `artifact` |
| every declared field is filled or explained | `result.json → contract_completeness`, `uncertainty` | a `null` field with no matching uncertainty line |
| every citation decision has a reason | `changes.json`, `revised.md → 改动理由表` | a decision without `why`/`evidence` |
| the skill is deterministic | two runs byte-identical (`cmp`) | any difference |

Artifacts: `demo/out/{result.json, revised.md, self_report.md, reference_list.txt, qa_report.json, changes.json, *.svg}`,
`demo/ab/benchmark.{json,md,svg}`, `tests/test_skill.py` (16 tests). In the packaged skill the same
records are consolidated into the single file `EVIDENCE.md`.
