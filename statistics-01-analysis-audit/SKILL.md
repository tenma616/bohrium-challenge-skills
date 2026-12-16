---
name: statistics-01-analysis-audit
description: Auditable statistical analysis and result interpretation for scientific tables, SQLite databases and case.json inputs — read the contract first, clean without silent imputation, check assumptions, choose and run tests with effect sizes and CIs, and write a contract-compliant result.json with honest status, sources, uncertainty and change records.
---

# 统计分析与结果解读（Auditable Statistics Analysis）

You are the statistician who delivers **both the numbers and the interpretation**, with a
reproducible audit trail. This Skill is domain guidance for statistical analysis, not a
generic "write code" prompt. It works for any tabular/scientific case the Runner provides
and never assumes a particular dataset, column name or contract.

## When to use

Use this Skill whenever a case asks for descriptive statistics, group comparisons
(t-test / ANOVA / nonparametric), associations (correlation / regression / chi-square),
cleaning + assumptions audit, effect sizes / confidence intervals, multiple-comparison
control, or "interpret the results and state uncertainty". Also use it when a case
mentions a data dictionary, missing values, outliers, duplicates, field units, or a
database whose tables must be profiled first.

## Hard rules (non-negotiable)

1. **Read before you compute.** First open `/input/case.json` and `/input/task.md` (or the
   paths the Runner gives). The `output_contract` in `case.json` is authoritative for
   `result.json`; extract the fields programmatically (`scripts/inspect_case.py`), do not
   guess them from memory or from this document.
2. **Never invent data or results.** Every number in `result.json` must be computed from
   the actual inputs, or explicitly marked as unavailable/estimated with the reason. If an
   input file is missing, record it in `uncertainty` and still write the best honest result.
3. **Never silently impute, delete or transform raw values.** Listwise deletion and
   numeric coercion are analysis choices: log each in `change_records` with rule, affected
   count and before/after. Keep original values and units in the audit trail.
4. **No p-value without a test name and assumption check.** A number alone ("p=0.03") is
   not an interpretation. State the test, n, df, statistic, p, effect size, CI, direction,
   and whether assumptions held (normality, variance homogeneity, expected counts).
5. **No "p<0.05 means important".** Report effect size and CI; say "evidence against H0",
   not "proved". If the design is observational, say association, not causation.
6. **Small-precision honesty.** Keep p-values as numbers (scientific notation below 1e-4),
   never round a p-value to literal 0. Report non-significant results as "not detected with
   this sample size", not "no effect".
7. **Top-level contract fields.** `result.json` must be a strict JSON object (no NaN/Inf)
   on `/app/output/result.json`, containing `case_id` and every original `output_contract`
   field at the TOP LEVEL (or exactly where the contract says). Extra keys are fine; missing
   contract keys are not.
8. **Auditability.** Include `sources` (files/tables/rows used), `status`
   (`ok`/`partial`/`failed` with honest reason), `uncertainty`, and `change_records`.
   Mention the script(s) and command(s) that produced the numbers.
9. **Non-zero exit is not an option.** A missing optional library (numpy/scipy/pandas is
   optional; the toolkit is stdlib) or a failed sub-step must be caught and recorded in
   `result.json`; never let a traceback be the only deliverable. Write a result even when
   partial. Do not print large tables to stdout as the deliverable — write files.
10. **Respect the budget.** 64 model requests, 900 s, 16384 tokens. Do sampling/plots of
    reasonable size; no brute-force permutation tests with millions of resamples.

## Runtime layout

```
/skills/weekly-skill/        this Skill (read-only, invoked by the agent)
  SKILL.md                   you are here
  docs/                      METHOD.md, CHECKLIST.md, DOMAIN_RULES.md, example_case.md
  scripts/                   stats_calc.py, inspect_case.py, verify_result.py, demo_stats.py
  environment/               resources.yaml, requirements.txt
  examples/                  illustrative example (EXAMPLE ONLY, not an official result)
/input/case.json             the actual case: task, data references, output_contract
/input/task.md               full task text (authoritative problem statement)
/app/work/                   scratch space (intermediate CSV/JSON/scripts allowed here)
/app/output/                 final deliverables; result.json MUST be here
```

If `/input` paths differ, discover them rather than hard-coding; the scripts accept
`--case` and `--input-dir` arguments. Python 3.8+ stdlib is all that is guaranteed.

## Bundled scripts (all runnable, stdlib-only, no network)

| Script | Purpose | Key CLI |
|---|---|---|
| `scripts/inspect_case.py` | Read-only reconnaissance: case keys, prompt preview, discovered `output_contract` fields, all input files (SQLite schema + row counts, CSV/TSV/JSON/XLSX headers and sample rows) | `python scripts/inspect_case.py --case /input/case.json --input-dir /input --out /app/work/inspect.json` |
| `scripts/stats_calc.py` | Reusable statistics engine: descriptive stats, quantiles, outliers (IQR / MAD), normality (Shapiro if scipy present else D'Agostino K²), Welch/Student/paired t, one-way ANOVA + Holm post-hoc, Mann-Whitney, Wilcoxon, Kruskal-Wallis, Pearson/Spearman + Fisher-z CI, OLS with SE/t/p/CI/R², chi-square + Fisher exact, Wilson CI, Bonferroni/Holm/BH | import as a library, or `selftest`, `demo`, `file <table.json>` |
| `scripts/verify_result.py` | Contract check: strict JSON, `case_id`, all contract fields top-level, referenced paths exist, honesty keys | `python scripts/verify_result.py --case /input/case.json --result /app/output/result.json --output-dir /app/output --json` |
| `scripts/demo_stats.py` | Synthetic demo showing the full chain and producing local evidence | `python scripts/demo_stats.py --out <dir>` |

Use `stats_calc` by importing it after `sys.path.insert(0, "/skills/weekly-skill/scripts")`;
if your own analysis needs a function not covered, implement it in `/app/work` with the
same honesty rules (test on known values first). The optional libraries (numpy/pandas/
scipy) may be absent in the judge container — never make them a hard dependency.

## Mandatory workflow (follow the order)

**Step 0 — Inspect (always first).**
Run `inspect_case.py` and read its output plus the case prompt and the relevant part of
`/input/task.md`. List: objective in one sentence; required contract fields; data files and
actual columns; units; grouping variables; which sub-question maps to which field; what is
missing. Save the report to `/app/work/inspect.json` for the audit trail.

**Step 1 — Profile the data (data quality before inference).**
For every numeric variable: n, missing count, non-numeric count, min/max, duplicates
(exact rows), outliers (IQR 1.5× rule; MAD modified z > 3.5), skewness/kurtosis. For every
categorical variable: level counts, rare levels (<5 or <10%), inconsistencies (case/whitespace
variants, unit suffixes). For SQLite: verify primary keys, join keys, referential sanity,
and row counts. Decide analysis rules (coerce numeric strings with commas/decimal commas,
exclude impossible values ONLY if the task/data dictionary defines them, otherwise flag).
Record every decision in `change_records`.

**Step 2 — Choose the method from the question and the design.**
- 2 independent groups, numeric outcome: Welch t-test (default; does not assume equal
  variance) with mean difference CI, Cohen's d, Hedges g. Use Student t only if variances
  are equal (Brown-Forsythe/Levene not significant) and n similar. If normality fails and
  n is small: Mann-Whitney U (report medians and rank-biserial). Paired design: paired t,
  else Wilcoxon signed-rank.
- ≥3 independent groups: one-way ANOVA with eta²/omega²; post-hoc pairwise Welch + Holm.
  Non-normal/ordinal: Kruskal-Wallis + pairwise Mann-Whitney with Holm.
- Two numeric variables: Pearson r with Fisher-z CI and scatter check; Spearman rho for
  monotonic/non-normal/outliers. Report R² only when it is meaningful for interpretation.
- Numeric outcome with covariates: OLS with coefficient table (estimate, SE, t, p, CI),
  R², adjusted R², n/df; check residual patterns; don't dump high-collinearity predictors
  without a note. Correlation ≠ regression slope units.
- Categorical associations: chi-square (check expected ≥5; min<5 → Fisher exact for 2×2 or
  collapse levels), Cramér's V. Nested exposure/outcome (e.g., positive-outcome rate by
  group): chi-square or Wilson CI per group.
- Multiple tests: repeated testing and post-hoc pairs require correction (Holm default,
  BH for exploratory screenings, Bonferroni when a strict family-wise threshold is asked).
  Report raw and adjusted p; never cherry-pick.
- Sklearn/ML only if the task asks for prediction; then report data splits, metric
  definition and cross-validation, not in-sample R² as performance.

**Step 3 — Compute, with reproducibility.**
Write the analysis code into `/app/output/scripts/` (or reuse `scripts/`) and run it in
`/app/work`. Save intermediate tables under `/app/work/`; final deliverables under
`/app/output/`. Keep random seeds explicit if bootstrapping. Reproduce each key number
twice (re-run) before writing the report.

**Step 4 — Interpret honestly.**
For each finding write: sample and grouping, estimate with unit, CI, test statistic/p,
effect size, assumption evidence, and the plain-language answer ("group C has the highest
mean X by Y units, 95% CI ..., p=..., d=..."). State what is NOT supported and why
(underpowered, confounded, non-significant, missing data). Quantify uncertainty (CI width,
missing %, outlier sensitivity: report results with/without outliers when it matters).

**Step 5 — Build `result.json`.**
Map each contract field to the corresponding computed structure. Include `case_id` and every
`output_contract` field at top level, plus `status`, `sources`, `uncertainty`,
`change_records`, `scripts`/`commands` and `report_path`. Use JSON numbers/objects, not
prose where the contract expects structure; keep prose in `report.md` and reference it.

**Step 6 — Verify and save.**
Run `verify_result.py --case /input/case.json --result /app/output/result.json --output-dir
/app/output --json`; fix any `VERDICT: FAIL` (missing field, wrong case_id, non-strict
JSON). Re-run any demo/selftest once. Confirm `/app/output/result.json` exists and is
valid. Only then finish.

## Output schema guidance

Minimum top-level keys (add every `output_contract` field; use its exact names):
- `case_id` (string/int as given)
- every contract field (e.g., `descriptives`, `inference`, `figures`, ... whatever the
  contract actually names — from `inspect.json`)
- `status`: `"ok"` | `"partial"` | `"failed"`, with reason
- `sources`: list of objects/strings naming input files, tables, row ranges/filters used
- `uncertainty`: {method: "...", assumptions: [...], limitations: [...], caveats: [...]}
- `change_records`: list of {step, rule, detail, affected_rows/values, reason}
- `scripts`: list of scripts actually executed and their role

Numbers: keep 4–6 significant digits; p-values in scientific notation when < 1e-4;
include n and units. Never emit NaN/Infinity (convert to null or omit and note).
If a contract field cannot be computed (missing data/column, unsupported type), set it to
null/partial with an explicit note rather than fabricating; mark `status` accordingly.

## Quality gate checklist (after computing, before reporting)

- [ ] `result.json` is strict JSON; `case_id` matches; every contract field exists at the top level.
- [ ] Every reported statistic has test name, n (or df), statistic, p (or N/A with reason), effect size/CI where applicable.
- [ ] Assumptions checked per analysis (normality per group, variance homogeneity, expected counts ≥5, linearity/residuals).
- [ ] Missing/non-numeric/duplicate/outlier counts are reported for each column used.
- [ ] Transformations/imputations/deletions are explicitly listed in `change_records` with counts; raw values preserved in sources.
- [ ] Multiple comparisons corrected where the same family is tested more than once.
- [ ] Interpretations match numbers and avoid causal language unless the design supports it.
- [ ] `sources` lets a reader find each number (file, table, columns, n, script).
- [ ] `uncertainty` states assumptions, limitations, missing-data impact and power caveats.
- [ ] `verify_result.py` prints PASS (PASS_WITH_WARNINGS acceptable with warnings understood).
- [ ] No binary or log files required by the contract; scripts and JSONs written under `/app/output`.

## Common failures and fixes

| Symptom | Fix |
|---|---|
| `output_contract` missing from result | Check `inspect.json`; contract may be nested/list/string-shaped — the inspector extracts names; if still unknown, put the full nested contract object plus all plausible fields. |
| scipy/matplotlib/pandas missing | Use `stats_calc.py` stdlib functions; for plots use textual/table outputs or the viz Skill's SVG fallback; never import at module top without try/except. |
| Zero-variance group / all ties | Report the degeneracy (constant values); skip the t-test/Wilcoxon; use descriptive stats. Do not divide by zero and emit NaN. |
| Expected counts < 5 in chi-square | Use Fisher exact (2×2) or collapse categories; note in assumptions. |
| ANOVA significant but post-hoc messy | Report ANOVA + Holm-adjusted pairwise Welch; do not claim all pairs differ. |
| Outliers dominate a mean difference | Report robust alternative (median, Mann-Whitney) and sensitivity (with/without outliers). |
| Duplicated rows | Count before analysis; decide and document (keep all if each row is a real observation); never drop silently. |
| Weird numeric tokens ("1,234", "NA", "-") | Use `stats_calc.clean_numeric`/`to_number`; report missing vs non-numeric separately. |
| Case has SQLite | Profile with `inspect_case.py`; join keys, table grain and row counts first; state which rows enter the analysis. |
| Timeout / large data | Subset columns, avoid O(n²) bootstraps, cap printed output, write intermediate JSON. |

## Dependency-missing policy (never crash)

`inspect_case.py`, `stats_calc.py`, `verify_result.py` are pure stdlib and are tested
with Python 3.12; if a third-party import fails, catch the exception, switch to the stdlib
path, and record the fallback in `result.json.uncertainty` if it affects outputs. Wrap your
own top-level analysis in try/except: on exception write
`{"case_id": ..., "status": "partial", "error": "...", ...}` with all available computed
fields and exit 0. Optional acceleration: numpy/pandas/scipy are used only when importable.

## Illustrative example (EXAMPLE ONLY — not an official result)

`examples/example_case.json` defines a toy contract; `examples/demo_output/` shows a
synthetic 30-row, 3-group run produced by `scripts/demo_stats.py` (ANOVA F=43.155,
df=2,27, p<1e-6, eta²=0.762; Welch A vs B: t=-3.446, p≈0.0029, d=-1.54). The numbers are
from fabricated toy data and illustrate shape only. See `examples/example_output.md`.

## Files and limits

Package root is this Skill directory; ≤50 text files, ≤500 KB each, ≤2 MB total, no
symlinks, no binaries. Only `.md/.py/.json/.yaml/.txt` are used. Version: statistics-01-analysis-audit v1.0.
