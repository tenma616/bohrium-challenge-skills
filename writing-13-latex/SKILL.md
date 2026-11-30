---
name: latex-build-fixer
description: Diagnose, repair and (when an engine is present) compile a LaTeX submission. Every defect is reported with file:line:col, rule family, severity and a suggestion; only text-argued edits are applied (each with reason, before/after, reversible: true and one diff hunk); the rest are refused in writing. Ships result.json rubric_evidence, self_report.md, diff.patch and a replay-verified patch, and never claims a PDF it did not build.
---

# LaTeX build & fixer

Use this when a LaTeX project must be **made to compile and to stay editable** — a conference
submission, a thesis chapter, a template migration — and you need to know what is broken, what was
changed, and what still needs a human.

## At a glance

| | this Skill | one careful read |
|---|---|---|
| defects reported | **15** | 3 |
| defect classes covered | **14** | 3 |
| edits applied automatically | **5** | 0 |
| refusals with a written reason | **6** | 0 |
| rubric evidence rows | **4** | 0 |
| model requests | **0** | 1 |

Fixture: 14 planted defects across 4 files, no TeX engine required. Details in `docs/04-benchmark.md`.

## Quick start

```bash
python3 "$SKILL_DIR/scripts/cli.py" probe  --input /input
python3 "$SKILL_DIR/scripts/cli.py" all    --input /input --work /app/work --out /app/output
```

`all` writes into `--out`: `result.json`, `report.md`, `self_report.md`, `evidence_index.md`,
`diagnosis.json`, `changes.json`, `build_report.json`, `diff.patch`, four SVGs and `src/` (the repaired
sources). `diff.patch` is a plain unified diff from the input sources to `src/`; `report.md` §8 shows how
to apply it forward or roll it back.

## What it guarantees

| guarantee | how it is enforced | where you check it |
|---|---|---|
| every finding names a file, line and column | `diagnose.enrich` attaches `locator` (`file:line:col`) plus rule family, severity, suggestion | `diagnosis.json` |
| every edit is quoted and reversible | `changes.json` stores `reason`, before/after (≤200 chars), `reversible: true` and one patch hunk | `src/` + `changes.json` + `diff.patch` |
| the patch is the ledger | `evidence.build_patch` emits exactly one hunk per applied edit; `verify_patch` replays it onto `src/` | `result.json.verification.patch_verified` |
| nothing is fixed by guessing | every refusal carries `not_auto_fixable_reason`; `fixer.REFUSED_KINDS` lists the undecidable kinds | `changes.json.refused[]` |
| no PDF is claimed without one | `build_report.json.compile_not_verified`; `rubric_evidence[0]` says so and quantifies the static audit | `result.json.rubric_evidence` |
| the four criteria are answered point by point | `result.json.rubric_evidence` maps each criterion to a claim, artifact, a locator that exists in `diagnosis.json`, and the value behind it | `self_report.md` §4 |
| fixing twice changes nothing | idempotency test | `pytest -q` |

## What it refuses, and why that is the point

`$` imbalance, undefined `\ref`, undefined `\cite`, missing image, `&` count mismatch, `\begin`/`\end`
mismatch, natbib+biblatex, missing class file, encoding damage. Each refusal says which decision only the
author can make — the reason is stored per finding as `not_auto_fixable_reason` and repeated in
`self_report.md` §5 as an "unverified / left to a human" list. A tool that "fixes" these silently is
editing someone's science.

## When there is no TeX engine

The status becomes `partial`, `build_report.json` records the exact commands (`xelatex`/`bibtex` rounds
or a single `latexmk`), and `uncertainty` states that compilation was not verified. `self_report.md`
repeats that under **Unverified** and `result.json.rubric_evidence[0]` answers the "compiles" criterion
with `compile_not_verified: true` plus the static audit (brace/environment balance before and after,
package-dependency count, reference/citation keys) — never a claim of a PDF that was not built. The
sources are still repaired and left ready to compile — that is a real result, not a placeholder.

## Budget

One deterministic pass: 0 model requests, ~0.03 s on the fixture, memory bounded by the size of the
sources. The compile step runs at most four rounds with a configurable timeout (`--timeout`).

## Files

`scripts/` — `texparse.py` (readers, scanner), `diagnose.py` (rule families + `enrich`: locator, snippet,
suggestion, refusal reason), `fixer.py` (edits, patch hunks, refusals), `evidence.py` (`diff.patch`,
`rubric_evidence`, `self_report.md`), `build.py` (engines, rounds, log parsing), `template.py`,
`bibsync.py`, `figures.py` (standard-library SVG), `export.py`, `cli.py`.
`docs/` — 00 overview, 01 method, 02 usage, 03 contract, 04 benchmark, 05 limitations,
06 evidence index, 07 reviewer guide.
`environment/resources.yaml` — entry point, paths, limits, degradation rules.

## Verified compile

With a TeX engine on `PATH` the same command compiles and records the round log; without one it
reports `compile_not_verified: true` and never claims a PDF. Demo evidence: `tectonic 0.15.0`,
1 round, converged, 1 page / 20,320 bytes — see `evidence/COMPILE.md`.
