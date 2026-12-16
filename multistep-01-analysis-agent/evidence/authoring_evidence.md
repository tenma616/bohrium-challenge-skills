# Authoring evidence — multistep-01-analysis-agent (agent-6aefb2fd)

All checks below were run locally on Windows (pwsh) with the bundled Python
`C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`
(Python 3.12.14). Local environment has **no** scipy / matplotlib / statsmodels.
Results are from a synthetic demo dataset only; no hidden fixed cases exist locally
and no benchmark scores are claimed.

## 1. Environment probe
- Python 3.12.14 (stdlib available).
- Installed: numpy, pandas, Pillow.
- Missing: scipy, statsmodels, matplotlib → exercises the stdlib-only degradation path.

## 2. End-to-end demo run
Command:
```
python scripts/demo_multistep.py --out-dir D:\DSH-work\视频点击脚本\agent-6aefb2fd\localtest
```
Synthetic dataset: 13 rows, columns `sample_id, group, score`; 1 exact duplicate row,
1 missing `score`, 1 outlier `score=42`. `case.json` has `case_id=demo-multistep-001`
and 8 output_contract keys (dict form).

Sub-runs (all returncode 0):
1. `inspect_case.py --input-dir <demo_input> --case <demo_input/case.json> --out inspect.json`
   → `case_id=demo-multistep-001 files=3 tables=2 missing_libs=scipy,matplotlib,statsmodels`
2. `pipeline.py --input-dir <demo_input> --case <demo_input/case.json> --output-dir <demo_output>`
   → `pipeline done: case_id=demo-multistep-001 tables=1 status=ok errors=0`
3. `verify_result.py --result result.json --case case.json --output-dir <demo_output> --out verify_report.json`
   → `{"ok": true, "problems": [], "warnings": []}`

`demo_summary.json` summary:
- `result_status`: `ok`; `contract_keys_unfilled`: `[]`; `provenance_events`: 25; exit codes all 0.
- Outputs produced: `result.json`, `report.md`, `figure.svg` (717 B, stdlib-SVG fallback),
  `inspect.json`, `provenance.json`, `provenance.md`, `verify.json`, `verify_report.json`,
  `data/cleaned_demo_data.csv` (13→12 rows).

Key demo numbers (from `demo_output/result.json` / `report.md`):
- Duplicate rows removed: 1; rows_in=13, rows_out=12, cols=3.
- `score`: n=11, mean=15.68, sd=8.986, median=14.1, IQR=[11.15, 15.05], min=9.8,
  max=42, outliers_1.5IQR=1 (outlier kept, not deleted).
- `sample_id` is treated as identifier and excluded from group comparison; only
  `score` by `group` is compared.
- With scipy missing, Welch/ANOVA p-values are reported as "not computed: scipy
  unavailable" and recorded under uncertainty, rather than fabricated.

## 3. Issues found and fixed during authoring
- `pipeline.py` contract step called `log.ok("contract", "...", inputs=..., outputs=..., detail="...")`
  with both a positional `detail` and a `detail=` keyword → `TypeError:
  ProvenanceLogger.ok() got multiple values for argument 'detail'`, which made the
  first demo run `status=partial` with `errors=["contract step failed: ..."]`. Fixed
  to a single `detail=` keyword argument; rerun gives `status=ok, errors=0`.
- Group comparison initially included `sample_id` (12 unique singletons). Fixed to
  skip identifier-like columns and require 2..min(12, n//2) groups with max group
  size ≥ 2. Result: only `score` grouped by `group`.
- `verify_result.py` path detection: improved to look up referenced files by known
  path keys and require a separator for extension-based refs (avoids false positives).

## 4. Honest limitations
- No scipy/statsmodels on the authoring machine, so scipy-enabled branches (Welch t
  p-values, ANOVA, normality, OLS diagnostics, matplotlib figures) were not executed;
  they are optional upgrade paths, and missing libraries are reported honestly.
- The scripts were not run against the three hidden fixed cases (performed by the
  platform after submission).
- `docs/example_case.md` and `examples/` use synthetic demo data only and are marked
  as illustrative (示例), not official results.
