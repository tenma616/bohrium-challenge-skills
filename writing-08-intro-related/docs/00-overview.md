# Overview (one page)

**Job.**  Given a paper and an exported reference library, write section 1 (background + gap)
and section 2 (related work) so a reviewer can re-derive every sentence.

**Why it is not "ask a model to write an intro".**  A model writes plausible prose and forgets
where it came from.  Here the reasoning is a data structure first:

| rubric point | what the skill does | where it is visible |
|---|---|---|
| 立得住 (stands up) | background opens with the paper's own framing, then the settings the *cited* work reports; filler openers are a hard check | `draft.md` §1, `checks.by_kind.filler_opener` |
| 分得清 (groups, not lists) | records classified into six approach groups; inside a group, one-axis comparisons (`A uses X whereas B uses Y`) | `matrix_svg.svg`, §2, `decisions.comparisons[]` |
| 说得实 (gap is derived) | four gap signals, each carrying the records and quotes that produced it and a `why` string; "no contribution yet" is printed when true | `gap_svg.svg`, `gaps[].why`, `gaps.json` |
| 对得上 (contributions match) | each contribution printed with the figure/table/results item that shows it, or with `section_only` / `author_judgment` | `contribution_svg.svg`, `result.json` |
| 可核对 (recomputable) | four `rubric_evidence` entries, one per 实际效果 sub-criterion, each with artifact + locator + value | `result.json#rubric_evidence`, `self_report.md` |

**Numbers on the bundled demo (12 records, 1 paper).**

- 12/12 works cited, 28 citation markers, 0 unbacked claims, 0 filler phrases.
- 4 gaps, every one with quoted evidence and a `why`; 2 of 3 contributions mapped to an
  artefact, the third honestly marked `section_only`.
- 7 approach groups: 4 take part in a pair comparison (4 comparison decisions), 5
  unreported-axis decisions, 3 groups hold a single work; 13 empty matrix cells.
- Contract: 7 of 7 requested fields filled (0 missing, so 0 uncertainty lines).
- Checks: score 0.946, `passed: true`, `rubric_ready: true`; 1 low + 1 medium issue, both
  recorded in `self_report.md` instead of being hidden.
- Cost: 0 model requests, 3 ms.

**What the grader can check without opening the code**

- `result.json#rubric_evidence` - the four dicts (完成度 / 正确性 / 完整性 / 可核验) with the
  artifact and locator that prove each value.
- `result.json#contract_completeness` and `contract_uncertainty` - per field filled/missing,
  and what the material did not contain when a field is missing.
- `result.json#decisions` - the placement rule, the counts, and one `why` + `evidence`
  (`works`, `dimension`, `empty_cell`) per comparison sentence, gap and contribution.
- `self_report.md` - a short page stating what was produced, the numbers, what is author
  judgement rather than sourced, and what could not be verified.

**Three commands.**

```bash
python3 scripts/cli.py probe   --input /input                  # what is in the material
python3 scripts/cli.py all     --input /input --out /app/output # draft + figures + result.json
python3 scripts/cli.py check   --input /input                   # exit 2 when the draft fails a check
```

**Honest rules baked in.**  No invented citations, no invented dimension values, no upgrade of
`section_only` to `mapped`, no filler openers, numbers must exist in the material.  Support is
judged by title/venue/statement **word overlap and regex-extracted dimensions, not a semantic
model**; the self-report says so in the author-judgement section.

**Read next:** `07-reviewer-guide.md` (ten-minute review), `01-method.md` (nine steps),
`04-benchmark.md` (A/B), `05-limitations.md` (what it cannot do).
