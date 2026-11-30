# Self-report - demo-intro-lowcost-gnss

Deterministic run: no model request, standard library only. Every number below is
read from this run's own objects; the `where` column names the key it came from in
`result.json`, so a reviewer can recompute it.

## What was produced

| artifact | content |
|---|---|
| `draft.md` | 1164 words; parts: background, related_work, gap, contributions |
| `result.json` | this file; 4 gaps, 3 contributions, 12 cited records |
| `matrix_svg.svg`, `gap_svg.svg`, `contribution_svg.svg`, `coverage_svg.svg` | four reviewer figures, plain SVG |
| `evidence_index.md` | one line per gap/contribution/record to check, 10 artifacts listed |
| `self_report.md` | this page |

## The numbers

| number | value | where |
|---|---|---|
| works in the library | 12 | result.json#matrix.works |
| approach groups | 7 | result.json#matrix.groups |
| gaps | 4 | result.json#gaps |
| gaps with >=2 evidence works | 4 | result.json#gaps[].evidence |
| contributions | 3 | result.json#contributions |
| contributions mapped / section_only / author_judgment | 2 / 1 / 0 | result.json#contributions[].status |
| cited records | 12 | result.json#citations |
| comparison decisions | 4 | result.json#decisions.comparisons |
| unreported-axis decisions | 5 | result.json#decisions.comparisons |
| contract fields filled | 7/7 | result.json#contract_completeness |
| check score | 0.946 | result.json#checks.summary.score |
| check issues (high / medium / low) | 0 / 1 / 1 | result.json#checks.issues |

## Author judgement rather than sourced

- `c01` (section_only): We propose a two-stage thermal drift compensation that first estimates the chamber response and then corrects the field residual. - a section pointer exists, but no figure, table or results item overlaps the statement.
- Whether a statement is supported is decided by word overlap between the statement text
  and a figure caption, table caption, results item or section text - plus the matrix
  dimensions extracted by regex from titles/abstracts. There is no semantic model, so a
  correctly worded claim can be labelled `section_only`, and coincidental shared words
  can look like support. Treat the status as a pointer, not as a semantic verdict.
- Gap wording is generated from the matrix and the quoted abstracts; it is accurate about
  what the library reports, not a substitute for reading the two papers.

## What could not be verified

- Check issues that remain in this run: citation_missing_venue x1, unaddressed_gap x1 (details in `result.json#checks.issues`).
- External truth: the pipeline verifies that a quoted sentence exists in the record it
  is attached to; it cannot verify that the record's finding is correct.
- Metadata: pages, volumes and DOIs are copied from the export, never looked up or fixed.
- Coverage: a topic absent from the supplied library is absent from the draft; the run
  cannot know what it was not given.
- Verdict recorded above: `passed` (score 0.946, rubric-ready: True).
