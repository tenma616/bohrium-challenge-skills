# Example run (illustrative, not an official case result)

```bash
python3 scripts/cli.py all --input examples --work /tmp/w --out /tmp/o
```

Illustrative output:

```json
{
 "case_id": "unknown-case",
 "status": "partial",
 "high_before": 3,
 "high_after": 1,
 "applied": 2,
 "refused": 2,
 "engine": null,
 "pdf": false
}
```

What the two applied edits were: `\usepackage{booktabs}` and `\usepackage{natbib}` (the document uses
`\toprule` and `\citep` without loading them); what stayed: the two-column spec against three cells, and
the citation key that no `.bib` file defines. The remaining high finding is the table column mismatch. Both are printed with file:line in `changes.json.refused`.
