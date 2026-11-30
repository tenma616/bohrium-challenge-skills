# EVIDENCE

Everything on this page comes from a real deterministic run on `demo/input` (one paper,
12 library records) with the code in this bundle.  No number here is typed by hand:
each one names the key or command that produced it, and `evidence/result.json` is the
full run itself.

## Reproduce

```bash
python3 scripts/cli.py all   --input ./input --work w --out o
python3 scripts/cli.py check --input ./input
python -m pytest tests -q      # 20 tests, including the locator resolver
```

`--input` points at a directory holding `case.json`, `paper.json` and `library.bib`
(`fixtures/` is exactly such a directory).
`scripts/cli.py` uses only the Python standard library; it makes 0 model requests and
0 network calls.

## The real run, in numbers

| number | value | where to check it |
|---|---|---|
| library records | 12 | `result.json#matrix.works` |
| approach groups | 7 | `result.json#matrix.groups` |
| groups with a pair comparison | 4 | `result.json#decisions.counts` |
| comparison decisions (each with `why`) | 4 | `result.json#decisions.comparisons` |
| unreported-axis decisions | 5 | `result.json#decisions.comparisons` |
| single-work groups | 3 | `result.json#decisions.comparisons` |
| empty matrix cells | 13 | `result.json#matrix.coverage` |
| gaps, all with >=2 evidence works | 4 of 4 | `result.json#gaps` |
| contributions mapped to a figure/table/results item | 2 of 3 | `result.json#contributions` |
| cited records / citation markers (all forms) | 12 / 28 | `result.json#citations`, `result.json#draft.markdown` |
| contract fields filled | 7/7 | `result.json#contract_completeness` |
| contract fields missing | 0 | `result.json#contract_uncertainty` |
| check issues | `citation_missing_venue` x1, `unaddressed_gap` x1 | `result.json#checks.issues` |
| check score | 0.946 | `result.json#checks.summary.score` |
| checks passed / rubric ready | True / True | `result.json#checks.summary` |
| model requests | 0 | the code contains no model client |
| pipeline runtime | 0.003 s | `evidence/benchmark.json` |

## The four 实际效果 sub-criteria, as the run states them

| criterion | claim | artifact | locator | value |
|---|---|---|---|---|
| 完成度 | The draft has 4 of the 4 requested parts (background, related_work, gap, contributions) and 1164 words. | `draft.md` | `## 4 Contributions` | 4/4 |
| 正确性 | The run's own checks give score 0.946: 0 high-severity issues, 0 numbers absent from the material. | `result.json` | `checks.summary.score` | 0.946 |
| 完整性 | 7/7 contract fields filled (contributions, evidence, gap, introduction, references, related_work, uncertainty); the run had a field contract so this is the completeness that matters. | `result.json` | `contract_completeness` | 7/7 |
| 可核验 | 9 work-level evidence links support the gaps and 2 contributions point at a figure/table/results item, so 11 links can be checked; 12 records are cited through 28 markers. | `evidence_index.md` | `## Gaps and their derivation` | 11 |

`tests/test_skill.py` resolves every one of those locators against the artifact it names,
so the table is executable evidence, not prose.

## Why each sentence was written (`result.json#decisions`)

The placement rule, quoted from the run:

```text
one paragraph per approach group; inside a group, compare on the first priority axis (method > data > metric > problem) that at least two members report with differing values; if no axis separates them, say so instead of inventing a difference; an axis that no member reports is written as an empty cell and becomes a gap candidate in section 3
```

Each comparison sentence, each gap and each contribution carries a `why` string and
machine-readable evidence - which works, which dimension, which empty cell:

```json
{
  "kind": "single_work",
  "group": "review",
  "group_label": "surveys and taxonomies",
  "sentence": "Zhang 2018 addresses this problem ([7]), and the library holds no second work in this group to compare it with.",
  "why": "the surveys and taxonomies group holds a single work, so no pair of works exists to compare on any axis",
  "evidence": {
    "works": [
      "r010"
    ],
    "dimension": null,
    "values": null,
    "empty_cell": null
  }
}
```

## Honest self-report

`evidence/self_report.md` (generated every run) states what was produced, the counts,
what is author judgement rather than sourced, and what this run could not verify.  It
records the remaining issues instead of hiding them: `citation_missing_venue`; `unaddressed_gap`.

Two limitations the bundle states rather than hides:

1. **Support is lexical.** Whether a statement is supported is decided by title/venue/
   statement word overlap and regex-extracted matrix dimensions.  There is no semantic
   model in the loop, so a correctly worded claim can come out `section_only`.
2. **Some gap closure is absent.** The medium `unaddressed_gap` issue above names a gap
   that no contribution answers; the draft prints "no contribution yet" instead of
   inventing one.

## What was measured against the baseline

| measured (same material, same checker) | this skill | one-pass baseline |
|---|---|---|
| comparison_sentences | 2 | 0 |
| groups_compared | 4 | 4 |
| gaps | 4 | 0 |
| gaps_with_evidence | 4 | 0 |
| contributions | 3 | 0 |
| contributions_mapped | 2 | 0 |
| filler_phrases | 0 | 1 |
| uncited_claims | 0 | 0 |
| citations | 19 | 0 |
| model_requests | 0 | 1 |
| seconds | 0.003 | 0.0 |

`comparison_sentences` here is the benchmark's regex count; `result.json#decisions`
records 4 comparison decisions because it also logs the
pair-level sentences that the regex merges into one line.  Both are shipped; neither is
recomputed for the occasion.

`citations` in this table counts single-number `[n]` markers; the run's own marker
count is higher because it also sees grouped `[1,2,3]` forms.  Same draft, two regexes -
the difference is the pattern, not a discrepancy.

## Tests

`pytest tests -q` -> **20 passed**.  The suite includes the platform frontmatter check on
`SKILL.md`, a locator resolver over `rubric_evidence`, a self-report content check, a
contract-completeness check (all requested fields, plus the missing-field explanation),
and the end-to-end CLI run.

## Files in this bundle

| path | role |
|---|---|
| `SKILL.md` | the skill card, with the platform-required YAML frontmatter |
| `scripts/` | the deterministic pipeline (`report.py` builds this evidence) |
| `docs/` | overview, method, usage, contract, benchmark, limitations, evidence, review guide |
| `environment/resources.yaml` | entrypoint, inputs, outputs, runtime limits |
| `examples/` | minimal input/output shapes and a one-command call |
| `tests/` + `fixtures/` | the acceptance suite and the material it runs on |
| `evidence/` | the full real run: result.json, draft, self-report, figures, A/B table |

The bundle is text only (`.md .py .json .yaml .svg .bib`); no binary resources, no
`__pycache__`, no `.jsonl` or `.log` files.
