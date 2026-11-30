# Translation skill: measured evidence

Every number below is produced by `python tools/benchmark.py` on the checked-in demo (`demo/input/paper.md`, 9 units, 22 protected spans) and reproduces offline.

## 1. Guarantee coverage

| Metric | Value |
| --- | --- |
| Units with source anchors | 9 / 9 |
| Protected spans, each present exactly once | 22 / 22 |

## 2. Verification recall (injected defects)

| Defect | Detected | Check | Evidence |
| --- | --- | --- | --- |
| rounded_number | yes | audit + glossary | number '2.3' occurs 1 time(s) in the source but fewer times in the tra |
| dropped_citation | yes | audit + glossary | number '12' occurs 1 time(s) in the source but fewer times in the tran |
| dropped_figure_ref | yes | audit + glossary | number '1' occurs 1 time(s) in the source but fewer times in the trans |
| term_swap | yes | audit + glossary |  |
| dropped_placeholder | yes | restore/placeholder accounting | protected quantity '100 GHz' is absent from the translation |

Detected **5 / 5** injected defects; a plain model translation with no checks detects 0 of them.

## 3. Budget feasibility

| Metric | Value |
| --- | --- |
| Units / chunks | 9 / 2 |
| Model requests per pass (one retry allowed) | 4 |
| Inside the 64-request budget | yes |
| Deterministic stage time | 0.0 s |
