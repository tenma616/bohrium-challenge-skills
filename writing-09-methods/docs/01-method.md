# 01 · Method

## Pipeline

```
/input ──► materials.load ──► elements.extract ──► conflicts.detect ──► gaps.detect
                │                   │                    │                 │
             inventory          typed facts         contradictions      questions
                └───────────────────┴──────────── compose.compose ◄─────┘
                                              │
                                       check.run (11 checks)
                                              │
                                    export.export ──► /app/output/*
```

Eight modules, each with one job:

| module | responsibility | key output |
| --- | --- | --- |
| `materials.py` | read every text file under `/input`, classify it, parse JSON/CSV/minimal-YAML, keep notes and issues | `{case, case_id, contract, files, texts, kinds, issues}` |
| `yamlish.py` | 200-line YAML subset: nested maps, sequences, inline lists, quotes, block scalars, line numbers per key | `(data, path_lines)` |
| `elements.py` | seven element categories with provenance on every value; coverage matrix | `{categories, param_groups, raw}` |
| `conflicts.py` | three contradiction types, both sides always listed | `{conflicts, counts, claims}` |
| `gaps.py` | missing item → question (what / why it hurts reproduction / where to look) | `{gaps, counts}` |
| `rubric.py` | task requirement → output mapping, element→source→judgment table, `rubric_evidence`, `self_report.md` | `{completeness, rubric_evidence, run_facts}` |
| `compose.py` | render Methods + Experiments markdown from the typed graph | two strings + `param_table` |
| `check.py` | 11 checks, weighted score, `passed = score ≥ 0.8 and no high` | `{summary, checks}` |
| `figures.py` + `svgkit.py` | four deterministic SVG figures, layout computed from data | 4 `.svg` |
| `export.py` | `result.json` + 7 markdown/json products + figures | artifact list |
| `cli.py` | `probe / prepare / compose / check / export / all`, exit codes 0/2/3/5 | state in `work/state.json` |

## Why the result is deterministic

1. **No model call, no network, no random source.** The only inputs are the material bytes.
2. **Ordering is stable.** Files are walked in sorted order; dicts keep insertion order; JSON is
   written with fixed key order; figures sort by first appearance, never by hash order.
3. **Every number is copied, never computed in prose.** Numbers in the sections come either from a
   material line (marked `^[src:file:line]`) or from an explicit aggregation over cited rows
   (marked `^[calc:file]` with the formula stated inline). There is no third source.
4. **Layout is computed, not guessed.** Figure heights are sums of measured text line counts
   (`common.text_width`, CJK-aware), so the same input produces the same canvas size.

The skill therefore satisfies the "做得着" criterion mechanically: a reviewer can re-run the same
command on the same input and diff the output. Concretely, two runs with the same input bytes and
the same `--out` directory produce byte-identical files (verified by `sha256`); the only field that
varies when `--out` changes is the absolute `artifacts[].path` strings in `result.json`, which echo
the output directory by design (verified: 16 tests + a two-run diff in `docs/06-evidence-index.md`).

## Provenance model

Three marker kinds are explained at the top of `methods.md`:

| marker | meaning | example |
| --- | --- | --- |
| `^[src:file:line]` | the value is copied from that material line | `0.8412 ^[src:run.log:11]` |
| `^[calc:file]` | the value is computed from rows of that file; formula is in the sentence | `mean=0.8391 (mean/std computed from the per-seed rows of the metrics file)^[calc:metrics.csv]` |
| `^[conflict:Cn]` | the value is one side of a reported contradiction | `batch_size = 48 ^[conflict:C3]` |

`check.py` C03 counts numbers without a marker, C04 verifies every number exists in the materials
(or is a `calc` number backed by rows), and C09 verifies the convention is documented in the text.

## Conflict taxonomy

| type | trigger in the material | severity |
| --- | --- | --- |
| `value_conflict` | the same parameter has different values in config / run log / code default / draft | high for seed, seeds, batch_size, learning_rate, epochs; medium otherwise |
| `condition_mixup` | a test-split result is presented as validation (or vice versa), or the checkpoint/HPO is selected on the test split | always high |
| `number_without_source` | a number in the draft/prose does not occur in any evidence text | medium |

Conflicts are **reported, never resolved**: the sections keep every side with its own citation and
add a `Material conflicts` section plus `why it matters`. `gaps.py` converts each conflict into a
follow-up question, because only the author can decide which value is authoritative.

## Coverage and self-check formulas

- A required field is `filled` when a material states it, `needs follow-up` when a conflict makes
  the value uncertain (half credit), `missing` when nothing states it. Coverage =
  (filled + 0.5·follow-up) / required, per category and overall.
- `score = 1 − penalty / (3 × checks)`, penalty = Σ severity weight (high 3, medium 1, low 0.4),
  `passed = score ≥ threshold(0.8) and high == 0`.
- On the fixture package: 11 checks, penalty 0, score 1.0. The number is not hard-coded; it is the
  result of scanning the produced text, not the input.
