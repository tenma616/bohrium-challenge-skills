# Example output (not a submission)

This folder shows what the skill produces for `skill/examples/minimal-input`,
which is **deliberately incomplete** (no run log, no metrics table, no dataset
card, no training code, no draft). The run therefore ends with
`status = "partial"` and `exit code 2`.

`EXAMPLE.md` (this file) explains the excerpt. `result_excerpt.json` is the top
of `result.json` with the two long markdown bodies replaced by the excerpt
files. `methods_excerpt.md` is the first part of `methods.md` verbatim.

Regenerate with:

```
python3 "$SKILL_DIR/scripts/cli.py" all \
  --input "$SKILL_DIR/examples/minimal-input" --work /tmp/example-work --out /tmp/example-out
```

Expected numbers for this input: coverage 15/35 required fields (0.432),
0 material conflicts, 29 gaps (13 high), self-check score 0.8182, not passed
(two high-severity coverage failures) — which is exactly why `status` is
`partial` and the missing items are listed as follow-up questions.
