# A/B on the same material

Both sides read the same paper and the same library; both are measured by `skill/scripts/check.py`. The baseline is a careful one-pass agent: one sentence per record, generic gap sentence, contributions copied verbatim.

| measured | this skill | single-shot baseline |
|---|---|---|
| comparison sentences | 2 | 0 |
| groups compared | 4 | 4 |
| gaps | 4 | 0 |
| gaps with evidence | 4 | 0 |
| contributions | 3 | 0 |
| contributions mapped | 2 | 0 |
| filler phrases | 0 | 1 |
| uncited claims | 0 | 0 |
| citations | 19 | 0 |
| model requests | 0 | 1 |
| seconds | 0.003 | 0.0 |

`model_requests` counts model calls the pipeline itself makes; the skill is deterministic and makes none.

```text
open demo/ab/benchmark.svg
```
