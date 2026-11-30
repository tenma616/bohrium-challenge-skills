# Usage

```bash
python3 scripts/cli.py all --input /input --work /app/work --out /app/output
```

| flag | default | meaning |
|---|---|---|
| `--input` | `/input` | directory with `case.json`, the paper material and the library |
| `--work` | `/app/work` | scratch directory (intermediate JSON) |
| `--out` | `/app/output` | where `result.json` and the artefacts are written |
| `--style` | `gbt7714` | reference style, `gbt7714` or `apa7` |
| `--strict` | off | make `export` fail when the checks fail |

Commands: `probe` (what is in the input), `prepare` (matrix + gaps JSON), `compose` (draft to
stdout), `check` (run the checks, exit 2 when they fail), `export`, `all`.

Exit codes: `0` ok, `2` checks failed, `3` no usable material, `5` unexpected error (traceback
printed, nothing swallowed).

Input layout:

```
input/
  case.json            # case_id + output_contract
  paper.json|paper.md  # title, abstract, sections, figure/table captions, limitations
  library.bib|.ris|.csl.json|.txt
```

Output layout:

```
out/
  result.json  draft.md  references.bib  evidence_index.md
  gaps.json  matrix.json
  matrix_svg.svg  gap_svg.svg  contribution_svg.svg  coverage_svg.svg
```

Environment overrides: `INTRO_INPUT`, `INTRO_WORK`, `INTRO_OUT`, `INTRO_STYLE`,
`INTRO_THRESHOLD`.
