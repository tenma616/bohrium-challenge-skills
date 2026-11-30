# Output contract

`result.json` is the machine-readable answer; the rest are for a human reviewer.

| key | content |
|---|---|
| `case_id` | copied from the case |
| `status` | `ok` (checks passed) or `partial` (checks failed; the draft still exists) |
| `draft.markdown` / `draft.sections` | the draft, and the same text split into the four parts |
| `matrix.groups` / `matrix.works` / `matrix.coverage` | the comparison matrix the draft was written from |
| `gaps[]` | `gap_id`, `kind`, `statement`, `derivation`, `why`, `evidence[]` (rid + label + quote), `addressed_by[]` |
| `contributions[]` | `cid`, `text`, `status`, `evidence[]`, `numbers[]`, `scope[]`, `addresses_gaps[]` |
| `citations[]` | one entry per `[n]` marker: rid, label, where it was used |
| `references.list` | the back matter, rendered |
| `evidence.cited_works` / `uncited_works` | what the draft used, and what it deliberately did not |
| `checks` | the full check report (`summary` + `issues`), plus `checks.rubric_readiness` |
| `contract_fields` | contract field names that collide with analytical keys; the values are the same objects |
| `hashes` | sha256 of the draft and of the records |
| `decisions` | the *why* of the draft (see below) |
| `rubric_evidence[]` | exactly four dicts, one per 实际效果 sub-criterion |
| `contract_completeness` | per contract field: `status` (`filled` / `missing`), `where`, `size` |
| `contract_uncertainty[]` | one line per non-filled field, naming what the material lacked |
| `self_report_markdown` | the same text as `self_report.md` |

## `decisions` - why each sentence exists

```json
{
  "placement_rule": "one paragraph per approach group; inside a group, compare on the first
                     priority axis (method > data > metric > problem) that at least two
                     members report with differing values; ...",
  "counts": {"groups": 7, "groups_compared": 4, "comparison_sentences": 4,
             "unreported_axis_statements": 5, "single_work_groups": 3,
             "no_axis_groups": 0, "empty_cells": 13, "gaps": 4,
             "gaps_with_2plus_evidence": 4, "contributions": 3,
             "contributions_mapped": 2, "contract_fields": 7},
  "comparisons": [{"kind": "comparison", "sentence": "...", "why": "...",
                   "evidence": {"works": ["r006", "r007"], "dimension": "data",
                                "values": ["...", "..."], "empty_cell": null}}],
  "gaps": [{"gap_id": "g01", "kind": "unreported_axis", "why": "...",
            "evidence": {"works": ["r006", "r007"], "dimension": "method",
                         "dimension_kind": "matrix_dimension",
                         "empty_cell": {"group": "data", "axis": "method"}}}],
  "contributions": [{"cid": "c02", "status": "mapped", "why": "...",
                     "evidence": {"works": [], "dimension": null, "empty_cell": null,
                                  "pointers": [{"kind": "table", "id": "table-1"}]}}]
}
```

`decisions.comparisons[].kind` is one of `comparison` (two works differ on an axis),
`unreported_axis` (no member reports the axis, so the empty cell becomes a gap),
`single_work` (no second work to compare), `no_axis` (shared values, nothing to separate).
The draft is generated from the same loop that writes these entries, so the text and the log
cannot drift apart.

## `rubric_evidence` - four dicts, one per 实际效果 sub-criterion

Each entry is `{"criterion", "claim", "artifact", "locator", "value"}` and every number is
computed from the current run's own structures.  The four locators are `draft.md`
(`## 4 Contributions`), `result.json#checks.summary.score`, `result.json#contract_completeness`
and `evidence_index.md` (`## Gaps and their derivation`), so each value can be recomputed or
falsified in one step.

`status: partial` is honest reporting, not a failure mode: the checks say exactly which
statement could not be traced.  A caller can gate on `checks.summary.passed`; a grader can gate
on `checks.summary.rubric_ready`, which is true only when all five grader-facing objects are
populated.
