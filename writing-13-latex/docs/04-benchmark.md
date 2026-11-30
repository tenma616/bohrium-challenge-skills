# A/B

Same broken fixture (14 planted defects), deterministic, no TeX engine, no model on either side.
Baseline = a single careful read: one problem per file, no cross-file view, no repairs.

| metric | this Skill | one careful read |
|---|---|---|
| defects reported | 15 | 3 |
| defect classes covered | 14 | 3 |
| high-severity left | 5 | 3 |
| edits applied automatically | 5 | 0 |
| refusals with a written reason | 6 | 0 |
| rubric evidence rows | 4 | 0 |
| model requests | 0 | 1 |
| seconds | 0.03 | 0.005 |

`demo/ab/benchmark.svg` is the same table as a chart (bars are scaled per row; the numbers are the
values). Reproduce with:

```bash
.venv/Scripts/python tools/benchmark.py
```

The five remaining high findings are exactly the ones the tool refuses to guess: a bibliography entry
that must be added with real metadata, a reference to a figure that does not exist, an environment
mismatch, unclosed inline math and a missing image. A tool that "fixed" those would be editing
someone's science.
