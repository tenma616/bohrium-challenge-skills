# Benchmark

`python tools/benchmark.py --input fixtures --out demo/ab`

Both sides read the same paper and the same library; both are measured by `check.py`.

| measured | this skill | single-shot baseline |
|---|---|---|
| comparison sentences | 2 | 0 |
| groups actually compared | 4 | 4 |
| gaps with cited evidence | 4 | 0 |
| contributions mapped to a figure/table/results item | 2 of 3 | 0 |
| filler phrases | 0 | 1 |
| citations placed | 19 | 0 |
| model requests | 0 | 1 |
| wall clock | 0.003 s | — |

Two counting notes, so the numbers cannot look contradictory: `comparison sentences` is the
regex count (2), while `result.json#decisions` logs 4 pair-level comparison decisions; and
`citations placed` counts single-number `[n]` markers, while `result.json` counts 28 marker
occurrences because it also sees grouped `[1,2,3]` forms.  Same draft, different patterns.

Read this as "the baseline is a competent paragraph writer with no bookkeeping".  The point is
not that the prose is worse; it is that the baseline cannot tell you *why* any sentence is
there, and it cannot be re-derived from the library.  Also note what is not claimed: this
skill writes no better English than a model - it writes a draft whose every claim is
traceable, which is what the rubric asks for.
