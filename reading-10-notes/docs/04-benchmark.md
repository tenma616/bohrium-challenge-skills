# Benchmark: pipeline vs one-shot summary

Reproduce with:

```bash
python3 tools/benchmark.py --out demo/ab
```

The script runs both arms on the bundled synthetic paper (`fixtures/syn_two_column.pdf`, 7 sections + references, 2 columns, a 4×3 table and a numbered equation), applies the *same* verifier to both, and writes `demo/ab/benchmark.json` + `.md`.

## Result (2026-11-28)

| signal | pipeline | baseline (one blob → one summary) |
|---|---|---|
| section coverage | **1.00** (8/8 sections noted) | 0.13 (1/8) |
| anchors | 22, all resolving | 0 |
| anchor validity | **1.00** | 0.00 |
| verifier score | **0.875** | 0.00 |
| field presence | 0.60 | 0.80 |
| template bias (flagged notes) | 0.00 | 0.00 |
| knowledge points / unique rate | 13 / 1.00 | 0 / 0.00 |
| model requests | 8 | 1 |
| deterministic stage time | < 0.1 s | < 0.1 s |

The baseline scores 0 not because it is badly written but because its output has the wrong shape: one summary of the whole paper cannot cover 8 sections, cannot attribute a number to a section, and cannot carry a page anchor. That is the failure mode this skill removes structurally.

## Where the single point of loss is

The pipeline's 0.875 (vs 1.0 in the CLI end-to-end run) comes from one field-presence shortfall in the synthetic answers, not from anchors or numbers: anchors 22/22 valid, 0 numeric issues, coverage 1.0. `cli check` therefore passes the 0.8 gate.

## Cost

| item | value |
|---|---|
| requests for a 7-section paper | 8 (one per section + one for the card) |
| requests with one retry per section | 15 |
| platform budget | 64 requests / 900 s |
| layout+segmentation+verification | < 0.1 s (no model, no network) |

A 40-page paper with 12 sections needs 13 requests, still inside budget.
