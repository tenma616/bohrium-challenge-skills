# Reviewer guide — ten minutes

Read this page instead of the whole skill if you want to **falsify** it, not admire it. Every step
below runs offline against files in this repo.

## 0. The claim you are testing

> Each exported claim is one sentence-sized assertion, bound to a quote that exists character for
> character in the PDF, with a locator that lands on that quote, and an RDF export that re-parses.

If any claim below fails, the skill fails. Nothing else in the documentation matters.

## 1. Two pictures before any table (2 min)

Open `demo/out/nanopub.svg` and check four things left to right:

- the paper node shows the title, `Alice Chen, Bob Li`, `2019`, and `doi: not reported` (honest,
  not a fake DOI);
- the middle shows the **first 3 of 19** claims, each with its `S` / `R` / `O` and confidence;
- the right panel has exactly four boxes — `head`, `assertion`, `provenance`, `pubinfo` — joined by
  arrows labelled `np:hasAssertion`, `np:hasProvenance`, `np:hasPublicationInfo`;
- the footer reads `claims=19 · quads=912 · roundtrip=ok · verbatim=1.00`. Those four numbers must
  equal `result.json` → `counts.claims`, `counts.quads`, `nanopublications.roundtrip_ok`,
  `qa.evidence_verbatim_rate`. If a figure disagrees with the JSON, the figure is lying.

Open `demo/out/claims.svg`: 19 rows sorted by confidence, claim text on the left, a 0–1 bar in the
middle, `S<section>-P<paragraph> · <page>_<block>` on the tail. Ask: is each row one sentence, and
does the tail identify a real place? (Here every confidence is `0.60` because the fixture harness
writes a fixed confidence — the strip shows the floor, not a model's self-assessment. It still
proves the ordering and locator plumbing.)

`demo/ab/benchmark.svg` is the same idea for the A/B run; every bar label must match
`demo/ab/benchmark.json`.

## 2. Spot-check two claims against the PDF (3 min)

Open `demo/out/assertions.md`, pick two very different claims, then open `demo/input/paper.pdf`:

| claim | what to check |
|---|---|
| `a0001` — "Low-cost GNSS receivers drift with temperature, which limits their use in centimetre-level positioning." | locator `p1 / p0001_b006#f4 / u0005 / 0:103`. Ctrl+F the first eight words on page 1: the sentence must be there **verbatim**, including the hyphen in "centimetre-level". |
| `a0010` — "Across all 12 receivers, the 95th percentile drift fell from 4.7 m to 1.2 m, a 74% reduction." | locator `p1 / p0001_b017#f15 / u0016 / 0:93`. Check that **4.7**, **1.2** and **74%** all appear in the quoted sentence — the number check only allows numbers that are in the quote. |

Two cheap invariants over the whole file:

```powershell
# every quote is exactly as long as the span it claims (offsets index the collapsed unit text)
.\.venv\Scripts\python.exe -c "import json;d=json.load(open('demo/out/result.json',encoding='utf-8'));print([c['claim_id'] for c in d['claims'] if len(c['evidence']['quote'])!=c['evidence']['char_end']-c['evidence']['char_start']])"
# every claim has exactly one nanopublication and one verbatim quote
.\.venv\Scripts\python.exe -c "import json;d=json.load(open('demo/out/result.json',encoding='utf-8'));print(d['counts'])"
```

The first must print `[]`; the second must print
`{'claims': 19, 'with_verbatim_evidence': 19, 'nanopublications': 19, 'quads': 912, 'graphs': 76}`.

## 3. Run the machinery (3 min)

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe tools\benchmark.py --materials demo\input\paper.pdf --out demo\ab
```

Expected: **17 tests pass** (round-trip with rdflib, TriG escaping, offsets, non-verbatim rejection,
unsupported numbers, compound claims, hedges, duplicates/conflicts, CLI end-to-end, failed
verification, empty input, two figure tests, plus five grading-hook tests:
`test_rubric_evidence_has_four_resolvable_locators`, `test_self_report_counts_match_result`,
`test_contract_completeness_covers_every_contract_field`, `test_broken_material_still_emits_result_json`,
and `test_unresolved_items_become_quality_not_silent_partial`). The benchmark reproduces `19 / 16`,
`0.947 / 0.812`, `1.0 / 0.0` (runtime seconds vary). There is no trace-validation step in this
skill: the audit trail is `run_manifest.json` + `decisions`, not a trace file.

## 3b. Check the four grading hooks against the shipped files (2 min)

`result.json` is graded mostly on whether it *explains itself*. Read these four blocks and re-resolve
one locator from each:

| key | what to do |
|---|---|
| `rubric_evidence` | four entries (`任务完成度`, `结果正确性`, `完整性`, `可核验性`). For the second one, open `demo/out/evidence_index.md` and confirm the line contains both `unit u0005` and `char 0-103`. For the fourth, confirm `<hash16>/Head` occurs in `demo/out/nanopubs.trig`. |
| `contract_completeness` | `present` / `total` must equal the field count in `demo/input/case.json` → `output_contract.fields`; `unmapped` must be `[]` here. |
| `decisions` | 40 entries for the demo (2 splits + 19 bindings + 19 relations). Recompute one binding: take `evidence.quote_sha256` and compare with the quote at `char_start`/`char_end` in `evidence_index.md`. |
| `quality` | all seven `checks` true, `missing_artifacts: []`, `unresolved: []`, `requires_attention: false` — otherwise `status` must not be `ok`. |

Then a negative control (30 s): point the CLI at an empty directory and confirm it still emits
`result.json`, `report.md` and `self_report.md` with `status: partial` and exits 0:

```powershell
New-Item -ItemType Directory -Force tmp\empty_in | Out-Null
.\.venv\Scripts\python.exe skill\scripts\cli.py all --input tmp\empty_in --work tmp\empty_w --out tmp\empty_o
```

`SKILL_STRICT_EXIT=1` restores the strict non-zero exit for that same run — try it once and compare.


## 4. Falsification checklist (2 min)

| if you see this | the claim that breaks |
|---|---|
| a quote you cannot Ctrl+F in `paper.pdf` | evidence is not in the source — the verbatim gate is not running |
| a quote that differs from the PDF by punctuation, case or a hyphen | "character for character" is false |
| `char_end − char_start ≠ len(quote)` for any claim | the locator does not land on its own quote |
| a claim containing a number absent from its quote, while status is `ok` | `number_unsupported` was bypassed |
| a claim joining two statements with `;` / "and" / "whereas", while atomicity is 1.0 | the atomicity check is not running |
| a relation outside the 13-item list, unaccepted by `qa_report.json` | the vocabulary is not enforced |
| `nanopubs.trig` fails to parse, or quads ≠ 912 | the RDF export is broken |
| the SVG footer disagrees with `result.json` counts | the figure is decorative, not evidence |
| a hedged source sentence ("may", "suggests") exported as a flat fact, with no issue | the hedge check was skipped |
| `status: ok` while `quality.unresolved` is non-empty, or `requires_attention` is true | the status no longer means "delivered what it promised" |
| a `rubric_evidence` locator whose file or token does not exist in the output directory | the rubric block is decorative, not checkable |
| `self_report.md` counts differ from `result.json → counts` | the report is not generated from live data |
| an empty/broken input that leaves no `result.json` behind | the always-emit guarantee is broken |

A single row hitting means: reject the run, not just the claim — every other number in the report
came from the same code path.
