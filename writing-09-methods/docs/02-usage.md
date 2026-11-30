# 02 · Usage

## Quick start (Harbor)

```bash
python3 "$SKILL_DIR/scripts/cli.py" all --input /input --work /app/work --out /app/output
```

`all` = `prepare` → `compose` → `check` → `export`. Exit code 0 means the products were written
**and** the self-check passed.

## Commands

| command | what it does | writes |
| --- | --- | --- |
| `probe` | inventory only: file count and kinds, case id, contract fields, material issues | `work/state.json` |
| `prepare` | extract seven element categories, detect conflicts, build the gap list | `work/state.json` |
| `compose` | render Methods + Experiments | `work/state.json`, `work/methods.md`, `work/experiments.md` |
| `check` | run C01–C11 on the composed text | `work/state.json` |
| `export` | write the deliverable set | `/app/output/*` |
| `all` | all of the above in order | both |

`analyze` is accepted as an alias of `prepare` (the same stage, kept for the original contract).

## Flags

| flag | default | meaning |
| --- | --- | --- |
| `--input DIR` | `$METH_INPUT`, else `/input` | material directory (case.json, task.md, config, log, metrics, dataset card, code, draft) |
| `--work DIR` | `$METH_WORK`, else `/app/work` | state directory (`state.json`, intermediate markdown) |
| `--out DIR` | `$METH_OUT`, else `/app/output` | deliverable directory |
| `--threshold F` | `0.8` | minimum self-check score for `passed = true` |

Environment variables are read only when the flag is absent. Relative paths resolve against the
current working directory.

## Exit codes

| code | meaning | typical cause |
| ---: | --- | --- |
| 0 | the requested stages ran; self-check passed | normal |
| 2 | products written, self-check did not pass | a number without a marker, filler, overclaim, uncovered field, unrecognised contract field |
| 3 | no usable material directory | path missing, empty, or no readable text file |
| 5 | unexpected exception | printed to stderr with a short traceback; nothing swallowed |

`export` and `all` write their artifacts even when they return 2 — a failed self-check must not
destroy the report; the failure is also recorded in `result.json["status"]` and `unresolved`.

## Input layout (any subset; missing kinds degrade honestly)

```
/input/
  case.json      case_id, language, task, output_contract.fields, status_values
  task.md        the assignment and deliverable list
  config.yaml    seed, seeds, training.*, evaluation.*, hardware.*, baselines[]
  run.log        environment, GPU, git commit, commands, splits, per-seed metrics, aggregates
  metrics.csv    seed,dataset,split,metric,value  (per-seed rows and baseline rows)
  DATASET.md     name, version, size, split, preprocessing, license, provenance
  train.py       argparse defaults, seeds, data paths, checkpoint-selection code
  draft.md/tex   an existing partial section (its numbers are checked against the materials)
```

`case.json` `output_contract.fields` may be a list of strings or a list of `{name, description}`
objects; both are normalised. `ground_truth.json`, `answer_key.*`, `gold.*` are treated as
annotations, never as evidence, so a benchmark package cannot leak answers into the corpus.

## Output layout

```
/app/output/
  result.json         machine-readable answer (all contract fields + case_id + status)
  methods.md          Methods section with source/calc/conflict markers
  experiments.md      Experiments section
  elements.json       seven element categories with provenance
  gaps.md             follow-up checklist
  evidence_index.md   assertion → evidence → re-check command, plus element → source → judgment
  self_report.md      one page: fill rates, number sources, conflict adjudications, criteria self-assessment
  self_check.md       the 11 checks, score, failures, and the run facts repeated from result.json
  figures/
    pipeline.svg coverage.svg provenance.svg design.svg
```

## Degradation policy

| condition | behaviour |
| --- | --- |
| `case.json` missing | `case_id` empty; status `partial`; material issue recorded |
| no config file | params from code defaults/log only; missing fields become follow-up gaps |
| no run log | hardware, versions, commands and aggregate metrics become gaps; tests metrics may fill per-seed rows |
| no metrics CSV | aggregates come from log only or become `not stated`; no invented numbers |
| no draft | nothing to check for contradictions; sections still generated from materials |
| no code | code-default sides of conflicts are absent; reproduction gets a "code not provided" gap |
| figure render raises | a 200 px "figure unavailable" SVG replaces it; export continues |
| output dir not writable | `export` fails loudly with exit 5 (never silently drops the deliverable) |
