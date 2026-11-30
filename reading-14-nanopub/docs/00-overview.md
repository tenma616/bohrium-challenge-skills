# Overview — one page

## The problem

A normal reading answer is a paragraph of conclusions: "the paper shows that temperature-aware
compensation reduces GNSS drift." A reviewer cannot tell which sentence supports which half of
that sentence, whether the number 4.7 m is in the paper at all, or what the claim would look like
if it were wrong. Everything is fused into prose, and prose cannot be marked true or false
sentence by sentence.

This skill replaces the paragraph with a list of **atomic assertions**. Each claim is one
sentence-sized statement with its own subject, relation and object; each claim carries the exact
sentence that supports it and the page / block / character span where that sentence lives; each
claim becomes one four-graph nanopublication. A reviewer can accept or reject any single line
without reading the whole report.

## Four things a reviewer can actually check

| check | mechanism | where to see it |
|---|---|---|
| **Split fine** (atomicity) | one sentence = one claim; `;`, `whereas`, `while`, `and also` and claims over ~45 tokens are flagged `compound_assertion`; the relation must come from a 13-item controlled list | `claims.svg` (how many, how granular), `qa_report.json` → `summary.atomicity_rate` |
| **Lines up** (verbatim) | the quote is searched in the unit text after whitespace/unicode normalisation; every number in the claim must also appear in the quote; a run below 0.9 verbatim can never be `ok` | `result.json` → `claims[].evidence.verbatim`, `assertions.md` details |
| **Traceable** (locator) | every claim records `page`, `block_id`, `unit_id`, `section`, `char_start`, `char_end`; the offsets index the whitespace-collapsed unit text | `assertions.md` table, `evidence_index.md` grouped by page |
| **Readable** (report) | a table first, then one block per claim; two figures carry the structure before any table; low-confidence claims stay visible instead of being filtered | `nanopub.svg`, `claims.svg`, `assertions.md` |

## A/B numbers (from `demo/ab/benchmark.json`)

Baseline = one deterministic pass: each paragraph becomes one "claim", no locator, no
verification, no export. Numbers are a real run on `demo/input/paper.pdf` (2 pages).

| metric | this skill | single pass |
|---|---|---|
| claims | 19 | 16 |
| atomicity rate | 0.947 | 0.812 |
| evidence verbatim rate | 1.000 | 0.000 |
| locator completeness | 1.000 | 0.000 |
| machine-readable export | yes (912 quads) | no (0) |
| QA score | 0.982 | — |
| model requests | 2 | 1 |

The shipped benchmark row is `demo/input/paper.pdf` only; `tools/benchmark.py` accepts several
materials and writes one row per material, so a reviewer can add their own. The baseline is not a
straw man: it keeps whole paragraphs, so each of its claims covers more text — it just cannot point
at where any of that text came from.

## Three commands (repo root, PowerShell)

```powershell
.\.venv\Scripts\python.exe skill\scripts\cli.py prepare --input demo\input --work tmp\demo_w --out tmp\demo_o
.\.venv\Scripts\python.exe tools\simulate_claims.py --work tmp\demo_w
.\.venv\Scripts\python.exe skill\scripts\cli.py all --input demo\input --work tmp\demo_w --out tmp\demo_o
```

The middle command replaces the model with the recorded fixture answers, so the whole demo is
reproducible offline. `all` re-applies `tmp\demo_w\answers\*.json`, verifies, and writes every
artefact (the two SVGs included) to `tmp\demo_o`.

## Artefacts (in the output directory)

| file | content |
|---|---|
| `nanopub.svg` | paper → three claims → the four graphs of one nanopublication, with run totals |
| `claims.svg` | one row per claim: text, confidence bar, section/paragraph/block |
| `assertions.md` | claims as a table, then one block per claim with quote and locator |
| `assertions.json` / `result.json` | machine-readable claims; `result.json` is the full contract, including `rubric_evidence`, `contract_completeness`, `decisions` and `quality` |
| `self_report.md` | promised versus delivered, with counts and every artefact |
| `report.md` | reviewer summary: totals, the four rubric criteria, the decisions ledger |
| `evidence_index.md` | the same evidence grouped by page, for line-by-line review |
| `nanopubs.trig` / `nanopubs.nq` | one four-graph nanopublication per claim |
| `qa_report.json` | score, issue counts, every issue with severity |
| `run_manifest.json` | document hash, request count, nanopub ids — the audit trail |

`demo/ab/` additionally holds `benchmark.json`, `benchmark.md` and `benchmark.svg`.
