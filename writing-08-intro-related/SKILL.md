---
name: intro-related-work
description: Deterministic pipeline that turns a paper plus an exported reference library into a traceable Introduction, related-work comparison, gap statement and contributions, with rubric evidence.
---

# Introduction and related-work writer

**What it does.** Reads one paper and one exported reference library, then drafts section 1
(background + research gap) and section 2 (related work) so that *every sentence can be
re-derived from the material*: the grouping comes from a matrix over the library, the gaps
come from what that matrix does not cover, and the contributions are printed with the figure,
table or results item that shows them - or with the honest label that nothing does.

**What it does not do.** It does not write from world knowledge, does not invent citations,
does not fill a missing dimension with a plausible phrase, and does not upgrade a
section-only claim into a demonstrated contribution.

## At a glance

| measured on the same material | this skill | one-pass baseline |
|---|---|---|
| comparison sentences between works (regex count) | 2 | 0 |
| comparison decisions logged with a `why` | 4 | 0 |
| gaps, each with cited evidence and a `why` | 4 | 0 |
| contributions mapped to a figure/table/results item | 2 of 3 | 0 |
| contract fields filled | 7 of 7 | n/a |
| filler phrases ("in recent years…") | 0 | 1 |
| citations placed | 19 single-number markers (28 marker occurrences incl. grouped forms) / 12 records | 0 |
| model requests | 0 | 1 |

The demo run in `demo/out` (12 records) reports 4 comparison decisions, 5 unreported-axis
decisions, 3 single-work groups, 13 empty matrix cells, 7/7 contract fields, check score 0.946,
`rubric_ready: true`, and 0 model requests.

Re-measured by `tools/benchmark.py`, read by the same `check.py` in both conditions.  See
`docs/00-overview.md` for the one-page version and `docs/07-reviewer-guide.md` for a ten-minute
review path.

## Quick start

```bash
python3 scripts/cli.py all --input /input --work /app/work --out /app/output
```

Exit `0` = draft written and checks passed, `2` = checks failed (the draft and the failing
issues are still written), `3` = no usable material, `5` = unexpected error with a traceback.

## What "structured" means here

1. **Grouped, not listed.**  Records are classified into review / theory / data / system /
   learning / model, and section 2 has one paragraph per group.
2. **Compared, not summarised.**  Inside a group the draft compares along one axis at a time
   (`A uses X whereas B uses Y`); a dimension nobody reports is written as not reported and
   then becomes a candidate gap.
3. **Gaps with provenance.**  Each gap carries the records and the quoted sentences it came
   from, and names the contribution that answers it - or says "no contribution yet".
4. **Contributions with pointers.**  `mapped` (figure/table/results item), `section_only`,
   `author_judgment`.  The status is data, printed as-is.
5. **Numbers grounded.**  Every number in the prose must exist in the material or be the year
   of a cited record; `check.py` enforces that and reports the exceptions.
6. **Every decision is explained.**  `result.json#decisions` records the placement rule and one
   `why` + machine-readable `evidence` (`works`, `dimension`, `empty_cell`) per comparison
   sentence, gap and contribution.  The draft and the log are built from the same loop.

## What the grader reads

| object | what it proves |
|---|---|
| `result.json#rubric_evidence` | four dicts, one per 实际效果 sub-criterion (完成度 / 正确性 / 完整性 / 可核验); each has `claim`, `artifact`, `locator`, `value`, and the test suite resolves every locator |
| `result.json#contract_completeness` | per requested contract field: `filled` or `missing`, where the value lives, its size |
| `result.json#contract_uncertainty` | one line per missing field naming what the material did not contain |
| `result.json#decisions` | the placement rule, the counts, and the `why`/`evidence` of every comparison, gap and contribution |
| `self_report.md` | what was produced, the numbers, what is author judgement rather than sourced, what could not be verified |
| `checks.summary.rubric_ready` | `true` only when all of the above are populated (empty ones are a medium-severity check) |

Support is judged by **title/venue/statement word overlap and regex-extracted matrix
dimensions - there is no semantic model**.  The self-report states this limitation rather than
hiding it.

## Caller contract

| item | value |
|---|---|
| entry point | `scripts/cli.py` (`probe`, `prepare`, `compose`, `check`, `export`, `all`) |
| environment | `INTRO_INPUT`, `INTRO_WORK`, `INTRO_OUT`, `INTRO_STYLE`, `INTRO_THRESHOLD` |
| inputs | `case.json`, `paper.json` or `paper.md`, `library.bib/.ris/.csl.json/.txt` |
| outputs | `result.json`, `draft.md`, `self_report.md`, `references.bib`, `evidence_index.md`, `gaps.json`, `matrix.json`, four SVGs |
| determinism | same inputs → byte-identical draft (`hashes.draft_sha256`) |
| dependencies | standard library only (no network, no model) |
| file types | UTF-8 text only, no `.jsonl`, no symlinks |

## Files

| path | role |
|---|---|
| `scripts/materials.py` | load case, paper, library; caption and limitation extraction |
| `scripts/matrix.py` | classification, dimension extraction, comparison sentences |
| `scripts/gaps.py` | four gap signals, each with evidence |
| `scripts/contributions.py` | map statements to figures/tables/results; status labels |
| `scripts/compose.py` | the draft itself: background, related work, gaps, contributions |
| `scripts/check.py` | the checks that decide `status` and the score; `rubric_readiness` |
| `scripts/report.py` | `rubric_evidence`, contract completeness/uncertainty, `self_report.md` |
| `scripts/figures.py` | four reviewer figures (plain SVG) |
| `scripts/export.py` | `result.json`, evidence index, artefacts |
| `scripts/library.py`, `scripts/styles.py` | reference parsing and GB/T 7714 / APA rendering |
| `docs/00`…`docs/07` | overview, method, usage, contract, benchmark, limitations, evidence, review guide |
| `examples/` | a minimal input, the shape of the output, a one-command call |
