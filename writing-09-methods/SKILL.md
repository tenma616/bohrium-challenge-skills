---
name: methods-experiments-writer
description: Turn a messy ML experiment package into a Methods and Experiments section where every number carries a file:line source, every contradiction is reported, and every missing reproduction detail becomes a follow-up question.
---

# methods-experiments-writer

A deterministic, standard-library-only agent skill for the "方法与实验章节写作" task. It reads the
material package under `/input`, extracts the seven element categories with provenance, reports
contradictions instead of resolving them, asks for the missing reproduction details, and writes
`Methods` + `Experiments` sections plus a self-check — in one command.

## At a glance

| | |
| --- | --- |
| input | `/input` (case.json, task.md, config, run log, metrics CSV, dataset card, code, draft) |
| output | `/app/output/result.json` + methods.md + experiments.md + elements.json + gaps.md + evidence_index.md + self_report.md + self_check.md + 4 SVG |
| runtime | Python ≥ 3.9, standard library only; no network, no model call |
| budget | ~1.5 s on the demo package (Harbor budget: 64 requests / 900 s) |
| determinism | same input bytes + same `--out` dir → byte-identical outputs (artifact paths echo the output dir; figures carry a source digest) |
| self-check | 11 checks, `score = 1 − penalty/(3×11)`, `passed = score ≥ 0.8 and no high` |

## Quick start

```bash
python3 "$SKILL_DIR/scripts/cli.py" all --input /input --work /app/work --out /app/output
```

Exit codes: `0` written and self-check passed · `2` written but self-check failed · `3` no usable
materials · `5` unexpected exception. `probe / prepare / compose / check / export / all` run one
stage at a time; state is kept in `$METH_WORK/state.json`. See `docs/02-usage.md`.

## Four hard guarantees

1. **Every number is traceable.** Each value in the two sections carries `^[src:file:line]` (copied
   from that material line), `^[calc:file]` (computed from cited rows, formula stated inline), or
   `^[conflict:Cn]` (one side of a reported contradiction). The marker convention is explained in
   the section itself; C03/C04 re-scan the output and fail if a number is untraceable.
2. **Contradictions are reported, never resolved.** `config` vs `run log` vs `code default` vs
   `draft` disagreements (`value_conflict`), a test split used as validation or for checkpoint
   selection (`condition_mixup`), and draft numbers absent from the materials
   (`number_without_source`) keep every side with its own citation. Choosing the "right" value is
   the author's call, so it becomes a follow-up question.
3. **Reproduction is spelled out or explicitly missing.** Version, environment, commands, seed
   list, repeat count, split procedure, preprocessing fit scope, metric formula and evaluation
   data are extracted with sources; anything absent becomes a ranked follow-up row in `gaps.md`
   ("what is missing / why it hurts reproduction / where to look").
4. **Claims stay inside the evidence.** Limitations are tied to concrete failure scenarios;
   C07 rejects boilerplate and C08 rejects filler and overclaim ("proves", "causal", "state of the
   art"). If a statement cannot be cited, it is rendered as "not stated in the materials".
5. **The four grading criteria are machine-checkable.** `result.json["rubric_evidence"]` carries one
   `{criterion, claim, artifact, locator, value}` record per criterion (写得全 / 写得准 / 做得着 /
   说得住); every locator is `artifact:start-end` and points at text that exists in this run's own
   output. `self_report.md` is the same evidence on one page, and `self_check.md` repeats
   `result.json["run_facts"]` so the numbers cannot drift.

## What it does not do

- It does not train, evaluate, download or fetch anything; it writes about the given materials.
- It does not invent numbers, versions, commands or results. A missing value is a gap, not a guess.
- It does not replace the author's voice: the sections are a complete, cited draft, not final prose.
- It does not parse PDF/binary documents; material must be UTF-8 text (see `docs/05-limitations.md`).
- It does not submit itself; packaging and submission are the caller's step.

## Files

| path | role |
| --- | --- |
| `scripts/cli.py` | entrypoint: `probe / prepare / compose / check / export / all`, exit codes 0/2/3/5 |
| `scripts/materials.py` | read + classify every material file, parse JSON/CSV, collect issues |
| `scripts/yamlish.py` | minimal YAML subset parser (nested maps, lists, quotes, block scalars, line numbers) |
| `scripts/elements.py` | seven element categories with provenance; coverage matrix |
| `scripts/conflicts.py` | three conflict types, both sides always listed |
| `scripts/gaps.py` | missing item → follow-up question (what / why / where) |
| `scripts/rubric.py` | completeness matrix, element→source→judgment table, `rubric_evidence`, `self_report.md` |
| `scripts/compose.py` | render Methods + Experiments with source markers |
| `scripts/check.py` | 11 checks, weighted score, `passed` rule |
| `scripts/svgkit.py` · `scripts/figures.py` | four deterministic SVG figures |
| `scripts/export.py` | `result.json` + side products + contract field mapping; writes `rubric_evidence`, `run_facts`, `self_report.md` |
| `environment/resources.yaml` | entrypoint, runtime, degradation, limits |
| `docs/00-overview.md` … `docs/07-reviewer-guide.md` | one-page overview, method, usage, contract, benchmark, limitations, evidence index, reviewer path |
| `examples/` | a minimal input and an example-marked output excerpt |

## When the material is thinner than expected

The pipeline is built for partial packages: missing config/log/metrics/dataset card/draft/code each
turn into a material issue, a `missing` coverage field and a gap, never an exception. An empty
`/input` exits 3 with a message instead of writing a fabricated report. If a figure cannot be
rendered, a 200 px "figure unavailable" SVG replaces it and the rest is unaffected.
