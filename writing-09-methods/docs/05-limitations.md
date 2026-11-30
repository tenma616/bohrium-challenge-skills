# 05 · Limitations (concrete, not "may fail in some cases")

These are the known failure modes of this skill. Each line names the scenario, the consequence,
and what a reviewer should do when they hit it.

1. **Extraction is line/regex based, not a parser.** Config in TOML, Hydra composition, JSON-lines,
   or shell-export style will be partially or wholly missed. Consequence: a parameter that exists
   only in an unsupported format shows up as `missing` and a gap is raised (never invented).
2. **Draft claim patterns are a fixed phrase list** (English: "batch size of N", "N epochs",
   "learning rate X"; a few Chinese forms). A paraphrase such as "we optimized with a step size of
   three tenths of a milli-unit" is not matched, so a contradiction phrased that way is not
   reported. Consequence: false negatives, never false positives.
3. **Condition-mixup detection covers two families only**: checkpoint/HPO selection on the test
   split, and a test-split metric presented as validation (or the reverse). A different mixup —
   e.g. preprocessing fitted on the test set — is out of scope. Consequence: the checker can pass a
   paper that has a subtler leakage.
4. **Number tracing is exact canonical-value matching.** `two thousand` / `8k` in prose vs `8000`
   in a log can mismatch (`k` is normalised, English words are not). Consequence: a
   `number_without_source` false positive is possible; it is reported, not silently resolved, so a
   reviewer can dismiss it after one glance.
5. **Text files only.** PDF, DOCX, images, notebooks (`.ipynb` is read as JSON text but cells are
   not executed) and binary logs are not parsed. Consequence: a number that exists only in a
   figure or a PDF is treated as unsourced.
6. **Figures are fixed-width (1100 px) and text-laid-out.** Very long parameter/file names are
   wrapped to at most three lines and then clipped with no ellipsis in a few crowded cards.
   Consequence: readability, not correctness; the same data is always in `elements.json`.
7. **The sections are templated**, in English or Chinese (chosen from `case.json.language`). They
   are a correct, source-carrying draft, not final authorial prose. Consequence: the author must
   rewrite voice and transitions; the facts and citations should survive the rewrite.
8. **The pipeline cannot compute statistics** (confidence intervals, significance tests, per-class
   metrics) because it never sees predictions. It can only report that they are absent and ask for
   them. Consequence: `gaps.md` will contain a "no statistical comparison" item on almost every
   package, correctly.
9. **Baselines quoted from another paper cannot be verified.** They are rendered with
   "reported, not rerun" and with `same_budget: false` if the config says so. Consequence: a
   reviewer must not read the comparison as like-for-like.
10. **Coverage measures presence, not truth.** A field is `filled` when some material states a
    value; a consistently wrong split ratio is reported as stated (with `file:line`), not
    corrected. Consequence: the reviewer still has to sanity-check the values against the domain.
11. **`calc` numbers are recomputed from per-seed rows at 4 significant digits.** A different
    Python version could print a different trailing digit in an extreme case; the method and the
    input rows are stated next to the value, so the formula can always be re-checked by hand.
12. **The self-check score is a proxy, not ground truth.** A fluent, fully cited section could
    still be scientifically wrong; the score only proves the four mechanical criteria (complete,
    traceable, reproducible, defensible wording).
13. **Bounded input size.** At most 400 files are read and each file is read whole; a 500 MB log
    would be slow. The Harbor budget (64 requests / 900 s) is met with a wide margin on the demo
    package (~1.5 s), but a pathological package could hit the wall clock.
14. **Language coverage is English + Chinese templates; the case language comes from
    `case.json.language`.** Other languages fall back to English, which may not match the author's
    expected section style.
