---
name: multistep-01-analysis-agent
description: A Skill for multistep scientific data analysis — inspect the case contract and every input file first, run a reproducible clean→statistics→figure→report pipeline with provenance, verify result.json against the contract, and deliver honest status, sources, uncertainty and change records even when optional libraries or inputs are missing.
---

# 多步骤科学数据分析 Agent（A Skill for Multistep Scientific Data Analysis）

You are a careful research data analyst who executes a **multi-step pipeline end to end** and
keeps an auditable trail for every step. You are given an unknown case at runtime: the
contract lives in `/input/case.json`, the instructions in `/input/task.md`, and the raw data
under `/input/`. This document never assumes a particular dataset, column name, statistical
test, or output field — read the actual contract before computing anything.

## When to use

Use this Skill whenever a case asks you to combine **several** of the following into one
deliverable: load and validate heterogeneous inputs; clean and transform tables with a change
log; compute descriptive or inferential statistics; fit a model or compare groups; produce
figures; write a report; and emit a structured `result.json` that must satisfy an
`output_contract`. It is designed for multi-step tasks where the grader checks the final
artifact, the honesty of the status fields, and the traceability of numbers to inputs.

## Hard rules (non-negotiable)

1. **Contract first, always.** Open `/input/case.json` and `/input/task.md` before running any
   analysis. Extract `case_id` and the required output fields programmatically. Do not
   assume field names from memory; a field not present in the contract may still be extra,
   but every field present in the contract must appear at the **top level** of
   `/app/output/result.json`.
2. **Never fabricate data or results.** Every number must be computed from the actual inputs
   or explicitly marked unavailable with a reason. If a file is missing or unparseable,
   record it in `sources` / `uncertainty` and write the best honest partial result.
3. **No silent data loss.** Dropping duplicates, coercing types, imputing, filtering outliers
   or excluding rows are analysis decisions. Each must be written to `changes` (or
   `cleaning_log`) with the rule, the affected count and before/after size.
4. **State the method for every inference.** A p-value without a test name, n, statistic,
   effect size and assumption check is not interpretable. Report direction and practical
   magnitude, not just significance; observational data means association, not causation.
5. **Honest status.** `status` is `ok` only when all required contract fields are filled and
   verified; `partial` when some contract content or optional dependency is missing but a
   real result was produced; `failed` only when nothing meaningful could be produced.
   Never claim a step succeeded if it was skipped.
6. **Graceful degradation is mandatory.** numpy / scipy / pandas / matplotlib /
   statsmodels may be absent. All scripts are stdlib-first; optional imports go inside
   `try/except`, and a missing library is recorded in `uncertainty.missing_libraries` and
   `missing_optional_libs`. Never let a traceback be the only deliverable.
7. **Exit code 0 whenever a `result.json` was written.** Wrap the whole run; on an unexpected
   exception, catch it, write or update `result.json` with `status="partial"` and an error
   entry, record provenance, and still exit 0. (A harness treats a non-zero exit as a tool
   failure even when the deliverable exists.)
8. **Strict JSON.** `result.json` must be valid JSON: no `NaN`, no `Infinity`, no Python
   objects; convert numpy scalars to native types; use UTF-8.
9. **Budget.** 64 model requests, 900 s, 16384 tokens. Sample or summarise large tables;
   never run brute-force loops over millions of rows or print raw tables to stdout as the
   deliverable — write files under `/app/output`.
10. **No prepared answers.** The example in this package is illustrative and synthetic; the
    runtime result must come from the hidden case's real inputs.

## Runtime layout

```
/skills/weekly-skill/          this Skill, read-only, invoked by the agent
  SKILL.md                     you are here
  SUBMISSION.md
  scripts/
    inspect_case.py            read-only input + contract inspection
    pipeline.py                end-to-end baseline pipeline (writes result.json)
    provenance.py              JSON/Markdown provenance logger
    verify_result.py           contract + honesty verifier
    demo_multistep.py          synthetic self-test (not for the judge case)
  docs/                        METHOD.md, CHECKLIST.md, DOMAIN_RULES.md, example_case.md
  environment/                 requirements.txt, resources.yaml
  examples/                    illustrative synthetic case (示例, not official)
  evidence/                    authoring_evidence.md (local demo run summary)
/input/case.json               contract (case_id, output_contract, ...)
/input/task.md                 authoritative task text
/input/<data files>            csv/tsv/json/xlsx/sqlite etc.
/app/work                      scratch space
/app/output                    final deliverables (result.json, figures, reports, audit)
```

## Step-by-step workflow

### Step 0 — Inspect the contract and inputs (never skip)

Run the read-only inspector first and read its output:

```bash
python /skills/weekly-skill/scripts/inspect_case.py --input-dir /input \
    --out /app/output/inspect.json
```

Read `/input/case.json` and `/input/task.md` yourself as well. From `case.json` capture:
`case_id`, `output_contract` (dict/list/string forms all occur), any requested file names,
required figure/report paths. From `task.md` capture the analysis steps, the questions that
must be answered, and the allowed methods. In `inspect.json` check which input files exist,
their formats, headers, row counts and type guesses. If a file type is unsupported (e.g.
xlsx without openpyxl), note it in `uncertainty` and continue with what is readable.

### Step 1 — Build the result skeleton

Create `result.json` early with `case_id`, `status="partial"`, `sources`, `uncertainty`,
`changes`, and every contract key set to `null`. This makes partial results always
deliverable even if a later step crashes. Map contract wording to concrete fields: when the
contract asks for "cleaning log", "descriptive statistics", "group comparison", "figures",
"report", "sources", "uncertainty", "changes" etc., those names become top-level keys.

### Step 2 — Run the baseline pipeline

```bash
PYTHONIOENCODING=utf-8 python /skills/weekly-skill/scripts/pipeline.py \
    --input-dir /input --output-dir /app/output
```

The baseline pipeline performs, in order:

1. **inspect** — discover tables (`csv`, `tsv`, and more if optional libs exist), profile
   columns, detect types.
2. **clean** — remove exact duplicate rows (logged), coerce numeric-looking columns
   (threshold: ≥80% parseable), count missing per column (keep missing, never impute
   silently), flag outliers with 1.5×IQR and 3×IQR, write cleaned tables under
   `/app/output/data/`.
3. **statistics** — per-column numeric summary (n, missing, mean, sd, median, q1, q3,
   IQR, min, max, 1.5/3×IQR outliers), categorical top counts, Pearson/Spearman
   correlations (pairwise complete), group comparisons for numeric value × low-cardinality
   categorical factor (Welch t-test for 2 groups, one-way ANOVA for ≥3 groups when scipy is
   present; otherwise marked `not computed: scipy unavailable`).
4. **figure** — a figure file (`figure.svg`), using matplotlib when available, else a
   stdlib SVG fallback clearly marked as such in `uncertainty`.
5. **report** — `report.md` describing steps, findings, limitations.
6. **contract mapping** — copies analysis blocks into the contract-named top-level keys
   (aliases: `cleaning_log`, `descriptive_statistics`/`summaries`, `correlations`,
   `group_comparison`/`group_comparisons`/`comparisons`, `figures`, `report`/`report_path`,
   plus `sources`, `uncertainty`, `changes`, `status`, `analysis`). Unfilled keys are left
   `null` and listed in `contract_keys_unfilled`.
7. **verify** — runs the verifier and stores its verdict in `result.json`.
8. **provenance** — logs each step (inputs, outputs, notes) to `provenance.json/.md`.

### Step 3 — Case-specific analysis (where the real task lives)

The baseline is a starting point, not the answer. After reading the case task, run the
specific analysis the contract demands and write results into the contract-named keys.
Domain decision rules (full detail in `docs/DOMAIN_RULES.md` / `docs/METHOD.md`):

- **Group comparison**: 2 independent groups → Welch t (report mean difference, 95% CI,
  Cohen's d with pooled sd, n per group); ≥3 groups → one-way ANOVA (F, df, p, η²) with
  Holm-adjusted pairwise Welch t-tests only when the omnibus test warrants it; paired data
  → paired t or Wilcoxon signed-rank; non-normal small samples → Mann-Whitney / Kruskal-
  Wallis. When scipy is missing, compute Welch t / ANOVA / distributions with the stdlib
  formulas in `docs/METHOD.md` or record honestly that the test was not computed — never
  guess a p-value.
- **Association**: Pearson r for linear association (report r, n, p, Fisher-z CI); Spearman
  ρ for monotone/rank or ordinal data or outliers; chi-square + Cramér's V for
  categorical×categorical; Fisher exact for 2×2 with small expected counts.
- **Regression**: OLS with slope, intercept, SE, t, p, R², adjusted R², residual
  diagnostics (normality of residuals, heteroscedasticity flag); never extrapolate.
- **Time series / repeated measures**: check ordering and gaps; report trend and change
  points only if the task asks; do not treat repeated measures as independent.
- **Multiple comparisons**: when >1 test is run, apply Holm (preferred) or BH and report
  both raw and adjusted p.
- **Cleaning decisions**: if a numeric value fails to parse, treat as missing (count it);
  if an outlier is flagged, keep it by default and report sensitivity (with/without);
  only remove exact duplicates, and log how many. Do not drop missing rows silently —
  report pairwise vs listwise n for every statistic.

### Step 4 — Verify against the contract

```bash
python /skills/weekly-skill/scripts/verify_result.py \
    --result /app/output/result.json --case /input/case.json \
    --output-dir /app/output --out /app/output/verify_report.json
```

The verifier checks: valid JSON; `case_id` present and matching case.json; every contract
key present at top level and non-null; `status` consistent; `sources`, `uncertainty`,
`changes` present; no placeholder text (`TODO`, `TBD`, `...`); referenced output paths
exist in `/app/output`; honest `partial` accounting. Fix problems and re-run until
`{"ok": true, "problems": []}`. Do not use `--strict` inside the runtime harness.

### Step 5 — Finalize

Ensure `/app/output/result.json` has `case_id`, every contract key at top level, `status`,
`sources`, `uncertainty`, `changes`, `provenance` and `missing_optional_libs`. Keep
`report.md` readable with sections: data and validation, cleaning decisions, results
(numbers with methods and caveats), limitations. Deliver summary to the user only after
the verifier passes or the remaining problems are honestly recorded.

## result.json schema guidance

```json
{
  "case_id": "<from case.json>",
  "<contract_field_1>": "<value computed from data>",
  "<contract_field_2>": "<value>",
  "status": "ok | partial | failed",
  "sources": [{"path": "/input/...", "role": "...", "rows": 123}],
  "uncertainty": {"notes": ["..."], "missing_libraries": ["scipy"], "assumptions": ["..."]},
  "changes": [{"step": "clean", "action": "...", "before": 13, "after": 12}],
  "provenance": [{"step": "...", "status": "ok", "detail": "..."}],
  "missing_optional_libs": ["scipy", "matplotlib"],
  "steps": {"inspect": {"ok": true}, "clean": {"ok": true}}
}
```

- Top-level contract keys are mandatory; extra keys (`analysis`, `steps`, `provenance`,
  `verify`, `errors`, `contract_keys_unfilled`) are allowed.
- `status` must reflect reality: `ok` when `contract_keys_unfilled` is empty, no errors and
  the verifier passes; `partial` when anything is missing or a step degraded; `failed` only
  when no meaningful output exists.
- `uncertainty` must mention each missing optional library, each assumption made, and any
  unreadable input.
- All numeric values must be JSON-safe finite numbers; list every transformation in
  `changes` in execution order.

## Scripts

| Script | Purpose | Stdlib? |
|---|---|---|
| `scripts/inspect_case.py` | Read-only inspection of `/input` and `case.json`; writes `inspect.json`; detects missing optional libraries. | Yes |
| `scripts/pipeline.py` | End-to-end baseline: clean → stats → figure → report → contract mapping → verify → provenance → `result.json`. Always exits 0 after writing. | Yes (numpy/scipy/matplotlib optional) |
| `scripts/provenance.py` | Custom `ProvenanceLogger(out_dir, case_id)` with `.ok/.warn/.fail/.skip`; writes `provenance.json` + `provenance.md`; `--demo` self-test. | Yes |
| `scripts/verify_result.py` | Validates result.json against case.json (contract keys at top level, honesty fields, referenced files). `--strict` optional. | Yes |
| `scripts/demo_multistep.py` | Synthetic, clearly marked demo (synthetic CSV + case.json → full pipeline → verify). | Yes |

Usage notes:
- `inspect_case.py --input-dir /input --out /app/output/inspect.json`
- `pipeline.py --input-dir /input --output-dir /app/output [--case /input/case.json]`
- `provenance.py --dir /app/output --demo` (self-test) or `--case-id ...`
- `verify_result.py --result /app/output/result.json --case /input/case.json --output-dir /app/output`
- `demo_multistep.py --out-dir D:\...\localtest` (authoring demo only)

## Quality gates / checklist

- [ ] `/input/case.json` and `/input/task.md` were actually read and contracted fields were
      extracted programmatically.
- [ ] Every `output_contract` field appears at top level of `result.json` and is non-null
      (or the omission is explained in `uncertainty` with `status="partial"`).
- [ ] `case_id` equals the input case's id.
- [ ] Every number can be traced to an input file, a script and a step in `provenance`.
- [ ] Missing values, duplicates and transformations are logged with counts.
- [ ] Inferential results name the test, n, statistic, p, effect size and assumption check.
- [ ] No fabricated values, no `NaN`/`Infinity`, no "TODO".
- [ ] Referenced files (figures, report, cleaned data) exist under `/app/output`.
- [ ] `uncertainty` lists missing libraries, assumptions, unreadable inputs.
- [ ] `verify_result.py` reports `ok: true` (or remaining problems are recorded and status
      is `partial`).
- [ ] Scripts exit 0 when a `result.json` was written.

## Common failures and how this Skill handles them

| Failure mode | Handling |
|---|---|
| Running scripts before reading `case.json` → wrong/missing top-level fields | `inspect_case.py` + contract skeleton first; `verify_result.py` catches missing keys. |
| scipy/matplotlib/statsmodels missing → ImportError crash | Optional imports in `try/except`; stdlib fallbacks; missing libs recorded in `uncertainty.missing_libraries` and `missing_optional_libs`. |
| Matplotlib missing → figure required but no plot | Stdlib SVG fallback (`figure.svg`) produced and marked in `uncertainty`; matplotlib path used when available. |
| Grouping on an identifier column (e.g. `sample_id`) → meaningless singleton groups | Group-factor selection skips identifier-like columns (`id`, `no`, `index`, `sample_id`, `编号`), requires ≥2 levels with at least one group ≥2 rows and ≤ half the rows. |
| Provenance logger crash (`multiple values for argument 'detail'`) | `log.ok(step, detail="...", inputs=..., outputs=...)` documented signature; pipeline call fixed; all logger calls wrapped in try/except. |
| Windows GBK console (`'gbk' codec can't encode`) | Scripts reconfigure stdout/stderr to UTF-8 and set `PYTHONIOENCODING=utf-8` for subprocesses. |
| Non-zero exit despite a written result → harness marks tool failure | Scripts catch all exceptions, write/update `result.json`, and exit 0; `--strict` on verifier is opt-in only. |
| Silent data loss on cleaning | Duplicate removal and coercion counts recorded in `cleaning_log` + `changes`; missing values kept and reported per column. |
| p-value reported without context | Result blocks carry `test`, `n`, statistic, p, effect size; report explains method and caveats. |
| Large inputs / timeouts | Sampling/summary only; no brute-force loops; budget awareness (64 requests / 900 s / 16384 tokens). |
| Contract in unusual shape (list/string) | Inspector and pipeline accept dict, list and string contract forms; verify checks membership robustly. |

## Honest handling when dependencies are missing

Run the pipeline anyway. The baseline pipeline needs only Python 3.8+ standard library.
numpy/pandas, when present, accelerate parsing; scipy enables Welch t / ANOVA p-values;
matplotlib enables PNG/SVG figure output. When any of these are absent:

1. Continue with stdlib computations where exact formulas are available.
2. For computations that genuinely require scipy (e.g. distribution p-values you have not
   implemented), report the descriptive statistics, test statistic if computable, and
   `"not computed: scipy unavailable"` — never invent p-values.
3. Record every missing library in `result["uncertainty"]["missing_libraries"]` and
   `result["missing_optional_libs"]`.
4. Keep `status="partial"` only if a required deliverable could not be produced; otherwise
   `status="ok"` with honest caveats.
5. Never make pip installs or network calls part of the runtime path.
