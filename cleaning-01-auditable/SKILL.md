---
name: research-data-cleaning-auditable
description: Clean published scientific aggregate tables under an explicit data dictionary, per-metric unit/QC rules, and a cleaning workorder. Covers encoding/whitespace repair, lossless unit conversion, missing/invalid value handling WITHOUT imputation, duplicate detection by true keys, out-of-range flagging, and a field-level quality report whose numbers are recomputed from the final table. Use when the task provides case.json with tables, dictionary, rules/workorder, and an output_contract asking for case_id, cleaned tables, quality reports, change records, evidence, and uncertainty.
---

# Research Data Cleaning with an Audit Trail

A Skill for cleaning and QC-ing tabulated scientific data **without silently changing, dropping or
inventing values**. Every change is rule-driven, logged cell by cell, and every reported number is
recomputed from the table actually written to disk.

## When to use this Skill

Use when the case gives you real input files (typically `/input/case.json`, sometimes `/input/task.md`)
containing one or more tables plus a data **dictionary**, **per-metric unit/QC rules**, and an explicit
**cleaning workorder**, and asks for a structured `result.json` with a `case_id`, cleaned table(s),
quality report, change records, evidence and uncertainties.

Do **not** use it to:
- model populations, run hypothesis tests, produce publication figures, or design experiments;
- impute missing/invalid source values (see hard rules below);
- rewrite or overwrite raw inputs.

## Hard rules (read first)

1. **Read the actual case files before doing anything.** Do not assume table names, column names,
   units, missing tokens, keys or `output_contract` fields from labels or from this Skill's examples.
   Extract them from `/input/case.json` (and `/input/task.md`, `/input/*`). Real values always win.
2. **The workorder and dictionary govern.** If a field-level rule conflicts with a generic habit,
   the rule wins. If two rules conflict or a field is undefined, do not guess silently: pick the
   most conservative action (keep raw value, mark null/unresolved), log it, and add an entry to
   `uncertainty`.
3. **This benchmark uses published aggregate-table transcriptions with injected storage/encoding
   faults — not raw experiments.** Therefore:
   - **Do NOT infer population statistics** from the table.
   - **Do NOT impute missing or invalid source values** (no mean/median/mode/zero filling, no
     regression imputation) unless the case's explicit instruction requires it. Missing → `null`,
     documented and counted; never convert "not detected"/below-detection-limit/missing into `0`.
   - "Missing code" (> `-999`, `ND`, blank, etc.) is missing, not a number.
4. **Never overwrite or delete raw inputs.** Snapshot them first (bytes + sha256) under the output
   evidence directory. All edits happen in memory and are written to new files.
5. **Every cell change is logged:** table, row index, column, raw value, cleaned value, operation,
   rule id/reference, reason. Dropped duplicate rows and flagged invalid values are recorded too.
6. **Lossless conversion.** Parse and convert numbers with decimal arithmetic (`decimal.Decimal`),
   never binary float rounding. If the rule specifies decimal places, apply exactly that; otherwise
   keep full precision. Unit conversion must be dimensionally valid; log the factor and formula.
7. **Report numbers are computed, never typed by hand.** The quality report is recomputed from the
   rows that are written to disk, in the same script run, after cleaning. The report must
   reconcile with the final table (n_present + n_missing == n_rows per column, counts of flags,
   duplicate groups, etc.).
8. **Honest status.** If something cannot be done (unparseable unit, ambiguous key, corrupted
   file, unknown encoding), keep raw data, mark null/unresolved, and say so in `uncertainty` and
   `status`. A partial result with clear limits is acceptable; fabricated data is not.
9. **Output structure.** `result.json` must contain `case_id` and **all fields named by the
   original `output_contract`** at the top level (unless the contract itself specifies nesting).
   Also include `status`, `sources`, `evidence`/`evidence_manifest` and `uncertainty` per the
   task's deliverable table.
10. **Runtime constraints.** stdlib-only Python (3.8+; tested 3.9.10). Do not write `__pycache__`
    or `.pyc` into the submission (set `PYTHONDONTWRITEBYTECODE=1` when running). Do not create
    symlinks. Do not include credentials.

## Runtime layout

- Skill home: `/skills/weekly-skill` (used by the evaluator; derive dynamically if different:
  `SKILL_DIR=$(cd "$(dirname SKILL.md)" && pwd)`).
- Scripts: `<SKILL_DIR>/scripts/` — helpers listed below.
- Inputs: `/input/case.json`, `/input/task.md` (read both when present).
- Work dir: `/app/work` (scratch: schema, rules, diagnosis, draft outputs).
- Output dir: `/app/output` (`result.json`, cleaned tables, quality report, change record,
  evidence, logs). Create dirs as needed.

## Scripts in this Skill

All pure Python standard library.

| Script | Purpose |
|---|---|
| `scripts/dataclean.py` | Library + self-test: exact JSON load (Decimal), sha256, mojibake repair, text cleaning, number/unit parsing, dimensional conversion, change log, quality statistics. |
| `scripts/snapshot.py` | Copy raw inputs byte-identically to `evidence/raw/` and write `evidence/input_manifest.json` (size, sha256, encoding sniff, timestamp). |
| `scripts/inspect_case.py` | Print a structural map of `case.json`: tables (path, rows, columns), key-path hints, narrative dumps; saves `work/schema.txt` / `schema.json`. |
| `scripts/quality_report.py` | Recompute a field-level quality report from a persisted table file and rules JSON. |
| `scripts/verify.py` | Self-check: `result.json` strictness, `case_id`, all `output_contract` top-level fields, strict parse of all JSON artifacts, evidence hashes. Prints `VERDICT: PASS/FAIL`. Always exits 0 unless `--strict`. |
| `scripts/run_example.py` | Runnable **EXAMPLE ONLY** pipeline on `examples/example_case.json` (synthetic toy table). Use it as the wiring template for the real case. |

Run from the Skill dir. If `python3` is absent try `python`; in an evaluator container Python 3
with standard library is expected. Always invoke with `PYTHONDONTWRITEBYTECODE=1`.

```bash
export PYTHONDONTWRITEBYTECODE=1
SKILL_DIR=/skills/weekly-skill          # adjust if mounted elsewhere
python3 "$SKILL_DIR/scripts/snapshot.py" \
    --out /app/output/evidence \
    --input /input/case.json /input/task.md
python3 "$SKILL_DIR/scripts/inspect_case.py" \
    --case /input/case.json --out /app/work
python3 "$SKILL_DIR/scripts/dataclean.py"         # optional self-test
python3 "$SKILL_DIR/scripts/run_example.py" \
    --out /app/work/example_run                  # optional wiring demo (EXAMPLE ONLY)
```

## Mandatory workflow

### Step 0 — Inventory & snapshot (do first)

1. `ls -la /input /app` and read `/input/case.json` fully, plus `/input/task.md` if present. Do not
   rely on the map alone: read the narrative fields (dictionary, workorder, QC rules,
   `output_contract`) in full.
2. Snapshot the raw inputs to `/app/output/evidence/raw/` with `snapshot.py`. If additional input
   files exist, pass them after `--input`.
3. Run `inspect_case.py` to see every table path and column. Record the map in `/app/work/schema.txt`.

### Step 1 — Extract contract and rules

From `case.json` (adapt to actual key names; they may differ):

- **case_id**: top-level `case_id` / `caseId` / `id`; copy it verbatim into `result.json`.
- **output_contract**: list of required output field names, or a dict whose keys are those fields,
  or a dict using `required`/`fields`. Write them to `/app/work/contract.json` as an ordered list.
  `verify.py` does this automatically and reports `required_top_level_fields`.
- **tables**: locate every table; record its path and columns. Do not assume a single table.
- **dictionary**: field meanings, canonical units, key columns, allowed values, missing tokens,
  special semantics (ND/BLOD/not measured/zero, date formats, etc.).
- **rules/workorder**: per-metric units, min/max/QC limits, dedup key and keep policy, encoding
  instructions, actions for missing/invalid/out-of-range, output precision.

Write the normalized rule table to `/app/work/rules.json` (machine-readable, one entry per rule with
its source location), so it can be included in evidence and reused by `quality_report.py`.

### Step 2 — Diagnose the raw data (before cleaning)

For each table and column, compute (scripted, not by eye):

- row count, dtype profile, n_empty, counts of every suspicious token (`ND`, `-999`, `NA`, `N/A`,
  `<LOD`, `*`, whitespace, etc. — take the rule's `missing_tokens` and also list frequent unseen
  non-numeric tokens);
- numeric parse rate, min/max after parsing, values outside QC limits, thousands separators,
  scientific notation, full-width digits;
- mojibake candidates (strings that change under `repair_mojibake`), leading/trailing spaces,
  non-breaking spaces, case variants;
- unit column variants and their frequencies; convertibility to the canonical unit;
- duplicate groups by candidate true keys **after** planned normalization (trim → encoding repair →
  unit canonicalization → rule-specified key rules), not by exact raw rows.

Save `/app/work/diagnosis.json` and include its path in result evidence/uncertainty if useful.
This is how you catch what the case says the faults are (encoding/storage) instead of assuming.

### Step 3 — Choose actions (five required classes)

| Class | Default action (unless case rule says otherwise) | Evidence to record |
|---|---|---|
| Missing / invalid | Tokens in rule/dictionary → `null`; never impute (revision2 rule). Distinguish "not detected"/BLOD/not measured/true zero only as the dictionary defines; do not force zeros. Unparseable non-missing text → `null` + `mark_invalid` + uncertainty entry. | `change_record` entry per cell, counts in quality report (`n_missing`, `n_invalid`), raw token preserved. |
| Outliers | Compare against explicit physical/QC limits from rules; keep the value, flag (`below_qc_min`/`above_qc_max`), count in report. Never drop or cap silently; only do so if workorder explicitly says and log every affected row. Do not infer distribution-based outliers from aggregate data. | parsed min/max, `n_below_min`, `n_above_max`, flags list, rules source. |
| Duplicates | Group by true key columns from rules (usually sample id / timestamp / subject), after normalization. Keep per rule policy (default: first occurrence in raw order). Report duplicate groups and dropped row indexes; never delete without log. If key is ambiguous/missing, note uncertainty. | duplicate groups (key, row indexes), count dropped, change log `drop_duplicate`. |
| Formats & units | Encoding: repair mojibake only when round-trip evidence exists (latin-1/cp1252 ↔ utf-8, incl. repeated); strip whitespace; normalize numeric formats (commas, unicode minus, full-width digits). Units: parse dimensionally, convert to the canonical unit with `Decimal` factor; log raw→new and factor; unknown/incompatible units → keep raw in audit, set value null in cleaned table, add uncertainty. Dates: keep as ISO-8601 strings if specified; never convert to epoch silently. | `change_record` entries for every transformed cell; conversion factors; list of unresolved units. |
| Quality report | Recompute from the FINAL persisted rows. Per column: `n_rows`, `n_present`, `n_missing`, `pct_missing`, `n_invalid`, `n_below_min`, `n_above_max`, `min_observed`, `max_observed`; plus duplicates (`n_duplicate_groups`, `n_rows_dropped`, groups) and totals. Include raw-vs-final counts for comparison. | report JSON computed by `quality_stats()`; script prints self-check that recomputation from written table equals report. |

Do not do anything beyond what the task asks (no population-statistics inference, no hypothesis
tests). If the case adds columns (e.g. QC flags), include them consistently in every row and
document in the dictionary/evidence — but keep the contract's canonical schema satisfied.

### Step 4 — Write the cleaning script (adapt `run_example.py`)

Create `/app/work/clean.py` modeled on `scripts/run_example.py`:

1. Load case with `load_json_exact`; locate tables and rules programmatically (do not hardcode toy
   names like `toy_aggregate_table`).
2. Iterate rows in raw order. For each row:
   - text fields → `clean_text` (logs `mojibake_repair`, `trim`, etc.);
   - missing tokens (rule/dictionary) → `null` with `mark_missing`;
   - parse number (`parse_number`) with `Decimal`; convert units if unit ≠ canonical via `convert_unit`;
     log `unit_convert` with formula/factor and `normalize_number` where format changed;
   - handle out-of-range per rule/Step 3 (default: flag & keep);
   - deduplicate by cleaned key tuple (default keep first; log dropped rows);
   - set `qc_flags` if you include them; keep raw fields only in the change log, not in the cleaned
     row unless the contract asks for them.
3. Write intermediate/final artifacts to `/app/output/`:
   - `tables/<name>.json` (or contract-specified path),
   - `quality/<name>.json` computed by `quality_stats(final_rows, rules)` from the in-memory final
     rows, then assert equality after reloading the written file,
   - `change_record.json` (ChangeLog dict with case_id, rules_version, changes list with raw slice,
     size, sha256, counts),
   - `evidence/rules.json` (copied rule table), `evidence/diagnosis.json`, `evidence/run.log`
     (your commands, versions, timestamps, counts), `evidence/schema.txt`,
   - `evidence/input_manifest.json` (from Step 0).
4. Build `result.json` with `case_id` first, then every `output_contract` field **at top level**,
   in contract order (do not drop any contract key; do not nest it under another key unless the
   contract says so). Recommended extra keys: `status` ("ok" or "partial" — say why), `sources`
   (input path + sha256, rule source locations, dictionary page/field), `uncertainty` (list of
   strings), `evidence_manifest` ({path, sha256, bytes} for key artifacts), `change_record` (or
   whatever field name the contract uses).
5. If an intermediate result can be produced early, write a valid partial `result.json` first, then
   overwrite with the final version at the end. Never leave a half-written JSON.

### Step 5 — Verify (do not skip)

```bash
export PYTHONDONTWRITEBYTECODE=1
python3 "$SKILL_DIR/scripts/verify.py" \
    --case /input/case.json --result /app/output/result.json --output-dir /app/output
```

- `VERDICT: PASS` requires: `result.json` is strict JSON, `case_id` matches, all required contract
  fields exist at top level, every JSON artifact parses strictly, and any hashes listed in
  manifests match. Fix failures and re-run.
- Warnings (e.g. missing input manifest or missing evidence artifact) must be resolved or explained
  in `uncertainty`.
- Do not report success if verify says FAIL. If something is genuinely impossible (e.g. a missing
  input file), write `result.json` with honest `status`/`uncertainty` describing the limit and
  still pass structural checks where possible.

### Step 6 — Report back

Keep the final message short and factual: case_id, tables cleaned, per-column key counts (rows,
missing, invalid, below/above range, duplicates), units/encoding conversions, any unresolved
items, `status`, and where artifacts/evidence live. Always state uncertainty explicitly. No
fabricated numbers — copy them from `result.json`/report.

## Handling `output_contract` variants

`output_contract` may be shaped as:

- a list of field names, e.g. `["cleaned_table", "quality_report", ...]`;
- a dict whose keys are the required field names, values describing each field;
- a dict with explicit `required` or `fields` lists.

In all cases place the named fields at the **top level** of `result.json` together with `case_id`.
If the contract describes the **content shape** of a field (e.g. "list of cleaned rows"), follow it
literally. Never rename the contract's keys. If a contract field is a path rather than inline
content, write the file at that path (relative to `/app/output`) and keep the key present.

## Fault & edge-case policy

- **Empty table**: emit empty cleaned table, report with zeros; `status` ok if that is the real
  content; do not invent rows.
- **All values missing in a column**: all `null`; quality report `pct_missing = 100%`; do not drop
  the column unless rules say so.
- **Unreadable/mojibake text that does not round-trip**: keep original, do not "fix" by guessing;
  record in uncertainty.
- **Unknown or incompatible unit**: do not convert numerically; leave cleaned value `null` and log
  `unit_unresolved` with the raw unit; flag and add uncertainty (unless rules define a course).
- **Key collision/duplicate group**: keep per policy (default first), log all dropped rows.
- **Primary key absent/empty**: treat the row as non-dedupable (do not collapse multiple blanks);
  note uncertainty.
- **Mixed numeric/text**: parse with `parse_number`; keep raw in change log; mark unparseable as
  `null`/`mark_invalid`.
- **Missing file / unreadable input**: write a result that states the failure honestly in `status`
  and `uncertainty`; do not fabricate a successful table.
- **Contract missing entirely**: still deliver a sensible structured result (`case_id`,
  `cleaned_tables`, `quality_report`, `change_record`, `evidence`, `uncertainty`, `status`), and
  note that no explicit contract was found.

## Example (EXAMPLE ONLY — not a real case, not an answer)

`examples/example_case.json` is a **synthetic toy** table invented for documentation
(`case_id: EXAMPLE-ONLY-toy-001`). It injects: a duplicated sample after trimming, `ND`/`-999`/
empty as missing, mojibake unit `Âµg/mL`/`Î¼g/mL`, a values-above-QC-limit case, and thousands
separators. `scripts/run_example.py` cleans it end-to-end and writes
`examples/demo_output/` (all clearly labelled EXAMPLE):

- 8 raw rows → 7 cleaned rows (one duplicate removed);
- 3 missing values → `null` (never imputed); 2 values flagged above QC max 10 mg/L;
- unit values canonicalized to `mg/L`; `2.500 µg/mL → 2.5 mg/L`, `1,000.5 µg/mL → 1000.5 mg/L`;
- 14 cell changes logged; `quality_report` recomputed from the written table and asserted equal;
- `result.json` contains `case_id` + all four contract fields (`cleaned_table`,
  `quality_report`, `change_record`, `uncertainty`).

Run locally to see the wiring:

```bash
python3 scripts/run_example.py
python3 scripts/verify.py --case examples/example_case.json \
    --result examples/demo_output/result.json --output-dir examples/demo_output
```

A deliberately naive baseline (trim + exact-row dedup + mean-fill blanks; no encoding/unit repair)
keeps `ND`/`-999`, keeps mojibake units, and leaves out-of-range values unflagged; the comparison is
in `examples/demo_output/comparison_baseline_vs_skill.json` (synthetic numbers, EXAMPLE only).
See `SUBMISSION.md` and `docs/` for details.

## Files and limits

- `scripts/` — helpers (Python stdlib only).
- `docs/` — `FIELD_RULES.md` (rule semantics and defaults, how to override), `METHOD.md` (pipeline
  and why), `CHECKLIST.md` (final verification list), `example_case.md` (example walkthrough).
- `examples/` — synthetic toy case, demo output, reference result.
- `environment/` — runtime requirements and resource list (`resources.yaml`) for transparency.
- `evidence/` — static authoring evidence only; real runtime evidence is generated per case.

Version: 1.0.0 (2026-12). Tested in authoring workspace with Python 3.9.10, stdlib only.
Limitations: tabular JSON/CSV in `case.json` only (no PDF/OCR extraction); no imputation by design;
no statistical inference; functions cover common metric unit dimensions (mass, volume, mole, time,
length, temperature, ratio, dimensionless) — unknown dimensions are left unresolved and logged.
