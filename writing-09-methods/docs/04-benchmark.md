# 04 · Benchmark: pipeline vs one-shot draft

**What is compared.** The same 8-file material package (`demo/input`), the same `check.run`
(C01–C11), two writers:

- **pipeline**: `compose.py` renders both sections from the extracted element graph.
- **one-shot**: a plausible single generation pass, the control for "fluent prose without
  provenance". It copies the draft's numbers in (batch size 48, 11.2M parameters, 84.12% called
  "validation") and reports no contradictions.

Reproduce with:

```bash
python3 tools/benchmark.py --input fixtures --out demo/ab
```

## Results (`demo/ab/benchmark.json`)

| metric | pipeline | one-shot | better |
| --- | ---: | ---: | --- |
| Element coverage (of 7 categories) | **7** | 4 | pipeline |
| Numbers with a source marker | **129** | 0 | pipeline |
| Citation ratio | **100%** | 0% | pipeline |
| Fabricated numbers (not in materials) | 0 | 0 | tie |
| Uncited numbers | **0** | 8 | pipeline |
| Conflicts reported | **4** | 0 | pipeline |
| Follow-up questions | **10** | 0 | pipeline |
| Self-check score | **1.0000** | 0.7576 | pipeline |
| High-severity failures | **0** | 2 | pipeline |
| Wall clock | 0.0015 s | 0.0000 s | one-shot |

Wall clock is machine-dependent and includes both sides' analysis of the same materials; the
pipeline costs a few milliseconds and the one-shot side is pre-written text, so this row only
shows that the method is cheap — it is not a quality signal.

Note on "fabricated numbers": both sides are 0, because the one-shot's numbers (48, 0.0003,
11.2M, 84.12%, 0.7901) all occur somewhere in the materials — they are wrong or mislabelled, but
not invented. The honest discriminator is **uncited numbers**: 0 vs 8. That is why both rows are
in the table. A benchmark that only reported "fabricated" would flatter both sides.

## One-shot failures (same checker)

- C03 high: 8 numbers without a marker, e.g. `84.12%`, `0.0003`, `48`, `11.2M`, `0.7901`.
- C08 high: filler phrase ("In recent years…" style) and overclaim ("outperforms").
- Score 0.7576 < threshold 0.8, `passed = False`.

## Why the pipeline wins without writing better prose

The pipeline never generates a sentence from a language model. It copies values out of the
materials into typed slots, renders templated sentences around them, and appends the
`file:line` of each value. The gap in the table is a **provenance gap**, not a writing-quality
gap: the one-shot text is arguably more readable, and it is exactly as readable as it is
unverifiable.

## Falsifiers for this benchmark

1. Change `ONE_SHOT_EXPERIMENTS` to add `^[src:run.log:11]` markers by hand. If the one-shot score
   does not rise, the score is not measuring provenance — benchmark falsified.
2. Delete the marker note from `methods.md` (the paragraph explaining `^[src:…]`). C09 must fail.
3. Replace `check._scan_numbers` corpus with an empty set. Citation ratio must drop to 0 while
   uncited numbers rise — the metric must move with the input, not be a constant.
4. Run `benchmark.py` twice and diff `benchmark.json`: it must be byte-identical apart from the
   `seconds` field.
