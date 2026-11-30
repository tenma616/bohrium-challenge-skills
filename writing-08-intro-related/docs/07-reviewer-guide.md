# Ten-minute review guide

You do not need to read the code to check the claims.  In order:

1. **Open `self_report.md`.**  It states what was produced, the counts, what is author
   judgement, and what could not be verified.  If the draft were overclaiming, this page would
   be where it shows.  One minute.
2. **Open `result.json` and read `rubric_evidence`.**  Four entries, one per 实际效果
   sub-criterion; each names the artifact and the locator that prove its value.  All four
   resolve in the files beside it (the test suite asserts this).  One minute.
3. **Open `matrix_svg.svg`.**  One row per work, one column per dimension.  If a row is wrong
   (a learned model in "data and benchmarks"), the grouping is wrong - and section 2 is wrong
   with it.  Two minutes.
4. **Open `gap_svg.svg`.**  Each gap names the records it came from; the right-hand column says
   which contribution answers it, or "no contribution yet".  Pick one gap, open the quoted
   sentence in `evidence_index.md`, and read its `why` in `decisions.gaps[]`.  One minute.
5. **Open `contribution_svg.svg`.**  Every contribution carries a pointer (blue = figure/table/
   results item, amber = section only, red = author judgment).  Pick the blue one and confirm
   the figure exists in the material.  One minute.
6. **Read `draft.md` §2.**  Look for the word "whereas".  A related-work section without a
   single comparison is a list, not a review.  Every comparison has its `why` in
   `decisions.comparisons[]`.  Two minutes.
7. **`grep` a number.**  Take any number in the draft and search the material; it must be
   there.  `check.py` already does this, but one manual sample is worth ten assertions.
8. **Run the checks yourself.**

   ```bash
   python3 scripts/cli.py check --input /input   # expect exit 0
   python -m pytest tests -q                     # expect 20 passed
   python tools/benchmark.py                     # the A/B table, re-measured
   ```

9. **Open `coverage_svg.svg`.**  Works the draft did not cite are visible as pale squares.  If
   the draft cites 3 of 12 records, that is a finding, not a rounding error.

## Five falsifiers (if any is true, the claim in the draft is wrong)

1. A gap says "no work in group X reports method" while a member's abstract states a method.
2. A contribution is labelled `mapped` but its `evidence[].id` does not exist in the paper.
3. A number in the draft is absent from both the paper and the cited records.
4. A related-work paragraph is a run of one-sentence summaries with no "whereas".
5. `result.json` says `status: ok` while `checks.summary.passed` is false, or
   `checks.summary.rubric_ready` is true while any of `rubric_evidence`, `self_report_markdown`,
   `decisions.comparisons`, evidenced gaps or pointed contributions is empty.

## What is deliberately not claimed

- The prose is not better English than a competent model's.  It is *traceable* English.
- Support is decided by title/venue/statement word overlap and regex-extracted dimensions, not
  by a semantic model; a correctly worded claim can still come out `section_only`.
- Gap derivation covers four signals; deep-reading gaps are out of scope.
- Metadata is copied from the export, never corrected.
