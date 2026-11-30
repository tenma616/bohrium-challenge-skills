# Benchmark: notes builder vs one-shot summary

| metric | pipeline | baseline |
|---|---|---|
| section_coverage | 1.0 | 0.125 |
| anchor_validity | 1.0 | 0.0 |
| anchors | 22 | 0 |
| issues | 1 | 17 |
| score | 0.875 | 0.0 |
| field_presence | 0.6 | 0.8 |
| template_bias | 0.0 | 0.0 |
| knowledge_items | 13 | 0 |
| kp_unique_rate | 1.0 | 0.0 |
| requests | 8 | 1 |
| seconds | 0.0 | 0.0 |

- section_coverage: share of paper sections that got a note
- anchor_validity: share of `[page section | block]` anchors that resolve to real text
- field_presence: share of note fields filled with content (not `not reported`)
- template_bias: share of notes carrying generic template phrasing (lower is better)
- requests: model calls needed; the pipeline spends one per chunk, the baseline one for everything
