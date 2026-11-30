# Using it

```bash
python3 scripts/cli.py prepare --input /input --work /app/work
python3 scripts/cli.py rewrite --input /input --work /app/work --out /app/output
python3 scripts/cli.py check   --work /app/work --threshold 0.9
python3 scripts/cli.py all     --input /input --work /app/work --out /app/output --style gbt7714
```

| flag | meaning |
|---|---|
| `--input` | directory holding `manuscript.md` (or `.txt`/`.docx`) and the library export |
| `--work` | scratch directory; intermediate JSON lives here |
| `--out` | where the deliverables are written |
| `--style` | `gbt7714` (default) or `apa7` |
| `--threshold` | QA pass mark, default 0.8 |
| `--online` | also resolve DOIs against `doi.org` (needs network; skipped offline) |

## Inputs it looks for

Any of `manuscript.md`, `manuscript.txt`, `manuscript.docx`; any of `library.bib`, `library.ris`,
`library.csl.json`, `references.txt`. If `case.json` exists it is read for `case_id` and
`output_contract`.

## Outputs

| file | what it is |
|---|---|
| `result.json` | machine-readable answer: works, merges, refusals, numbering, verification, QA, uncertainty, `rubric_evidence`, `contract_completeness` |
| `revised.md` | the manuscript with renumbered markers, a rebuilt reference list, and the change-rationale table at the end |
| `self_report.md` | one page: what the run did, field-by-field contract coverage, one paragraph per criterion with this run's numbers |
| `reference_list.txt` | the new list, one entry per line, in GB/T 7714 or APA 7 |
| `qa_report.json` | every invariant checked, with severity |
| `citation_map.svg` / `dedupe.svg` / `numbering.svg` | the three figures |
| `evidence_index.md` | where each statement in the report can be re-checked |

## Exit codes

`0` all checks passed · `2` QA below threshold (report written anyway) · `3` no manuscript found ·
`5` unexpected error. Nothing is deleted from the input directory.
