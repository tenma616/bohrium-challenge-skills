# Reviewer guide — ten minutes

1. **Open `demo/out/report.md`.** The first table is the number that matters: high findings before
   → after. Everything else in the report supports it.
2. **Look at `fix_ledger.svg`.** Left: the five edits, each with the line it touched. Right: the six
   refusals with the reason written out. A tool that claims to fix everything is lying; this one shows
   what it declined.
3. **Check one edit by hand.** `changes.json` gives the file, the line, `reason`, before and after text
   (≤200 chars) and `reversible: true`. `diff.patch` is the same ledger as a unified diff — apply it with
   `patch -p1 -R` to get back the input.
4. **Spot-check one finding.** Pick any entry in `diagnosis.json`, open the file at `line`, confirm the
   defect is really there; the entry also carries `col`, `locator`, rule family and a suggestion.
5. **Read `self_report.md`.** One page: defect totals by family, what was fixed vs left to a human,
   before/after numbers, the four criteria self-assessed, and the **Unverified** list.
6. **Check `result.json.rubric_evidence`.** Four groups; each `locator` is a real `diagnosis.json`
   finding — the test `test_rubric_evidence_locators_resolve_to_findings` enforces it.
7. **Look at `build_timeline.svg`.** With no engine it lists the exact commands; on an evaluation image
   with TeX it shows each round's exit code and log errors.
8. **Run the tests.** `21 passed` in under a second, including the honest-degradation test, the patch
   replay test and the idempotency test.
9. **Try to break it.** Delete a `\label`; add a stray `}`; rename a figure file; add `\usepackage{natbib}`
   next to `biblatex`. The first three should be reported, the last refused.

## What this deliberately does not do

- It does not invent content to make the document compile.
- It does not reword the author's prose.
- It does not claim a PDF it never built.
- It does not merge bibliography entries, only proposes the merge.
