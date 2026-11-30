# Minimal call

```bash
# Draft section 1-2 for the material in ./input, then check it.
python3 scripts/cli.py all   --input ./input --work ./work --out ./output
python3 scripts/cli.py check --input ./input --work ./work
```

`--input` is a directory holding `case.json`, `paper.json` or `paper.md`, and
`library.bib` / `library.ris` / `library.csl.json`.  The same commands run from the
repository layout (`python3 skill/scripts/cli.py ...`) and from the flat bundle
(`python3 scripts/cli.py ...`).
