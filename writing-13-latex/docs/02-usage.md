# Usage

```
python3 scripts/cli.py <command> [--input DIR] [--work DIR] [--out DIR] [--timeout 240] [--dry-run]
```

| command | what it does | exit code |
|---|---|---|
| `probe` | prints project root, main file, contract shape, engines found | 0 (3 if no `.tex`) |
| `analyze` | writes `diagnosis.json`, `template.json`, `bib_report.json` | 0 (2 if any high finding) |
| `fix` | writes `work/fixed/src` + `changes.json` + `diagnosis_after.json` | 0 |
| `build` | tries the engine, writes `build_report.json` | 0 |
| `all` | analyze → fix → re-analyze → build → export → copy `src/` | 0 clean, 2 high left, 3 no materials, 5 crash |

Environment variables: `LATEX_INPUT` (default `/input`), `LATEX_WORK` (`/app/work`),
`LATEX_OUT` (`/app/output`).

`--dry-run` prints the planned edits without copying anything — useful when you only want the ledger.

## Inputs

- a directory containing `.tex` files (nested directories are fine; `\input`/`\include` are resolved)
- optional `case.json` with `case_id` and `output_contract`
- optional `task.md`
- `.bib` files next to the sources

## Outputs in `--out`

`result.json`, `report.md`, `self_report.md`, `evidence_index.md`, `diff.patch`, `diagnosis.json`,
`changes.json`, `template.json`, `bib_report.json`, `build_report.json`, `include_tree.svg`,
`error_map.svg`, `fix_ledger.svg`, `build_timeline.svg`, and `src/` with the repaired sources.

## When there is no TeX engine

`build_report.json` records `compile_not_verified: true`, the exact commands to run elsewhere, and the
result carries a `partial` status plus an uncertainty line. Nothing in the report claims a PDF.
