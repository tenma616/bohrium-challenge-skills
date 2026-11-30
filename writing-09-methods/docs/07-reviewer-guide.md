# 07 · Reviewer guide: ten minutes, five falsifiers

You do not need to read the source to review this. Read in this order.

## The ten-minute path

| minute | open | look for |
| --- | --- | --- |
| 0–1 | `demo/out/result.json` | `case_id`, `status: ok`, every contract field present; `rubric_evidence` has 4 entries with `artifact:line-range` locators; `uncertainty` lists the 4 conflicts and 10 gaps |
| 1–2 | `demo/out/self_report.md` | one page: 7 fill-rate rows, where the numbers come from, the 4 conflict adjudications, the four-criteria self-assessment |
| 2–3 | `demo/out/methods.md` | §Completeness matrix (task requirement → output), §Material conflicts C1–C4: both sides with `file:line`; no silent choice |
| 3–4 | `demo/out/experiments.md` | evaluation protocol, metric formula, per-seed table, aggregate with `n`; "what the numbers support" |
| 4–5 | `demo/out/gaps.md` | each row: what is missing / why it hurts reproduction / where to look |
| 5–6 | `demo/out/figures/*.svg` (`*.png` are screenshots) | steps with inputs/outputs; coverage 3-colour matrix; provenance arrows; dataset × split × seeds |
| 6–7 | `demo/out/self_check.md` | score 1.0, 11 checks, no high failure; the formula is printed at the top |
| 7–8 | `demo/out/evidence_index.md` | pick two rows, `grep` the cited `file:line`; the value must be there |
| 8–9 | `demo/ab/benchmark.md` | citation ratio 100% vs 0%, same checker both sides |
| 9–10 | `skill/docs/05-limitations.md` | 14 concrete failure modes; no "may fail in some cases" |

Then, if you want the mechanical proof:

```bash
python3 -m pytest tests -q                     # 20 passed
python3 skill/scripts/cli.py all --input demo/input --work demo/work --out demo/out
```

## Five falsifiers (each takes under two minutes)

1. **Break provenance.** Delete `run.log` from a copy of `demo/input` and run `all` again. The
   per-seed results, hardware and git commit must disappear from `experiments.md`, become gaps in
   `gaps.md`, and status must stay honest (`partial` or a lower score — never invented values).
2. **Break the conflict.** Change `--batch-size` default from `32` to `64` in a copy of `train.py`
   and rerun. C3 (batch size conflict) must collapse to a single value; if it still reports three
   sides, extraction is stale.
3. **Break the number trace.** Add a sentence `We use 777 hidden units.` to a copy of `draft.md` and
   rerun. A `number_without_source` conflict for `777` must appear; if it does not, C04 tracing is
   decorative.
4. **Break the contract.** Add `{"name": "video"}` to `output_contract.fields` in a copy of
   `case.json` and rerun. `result.json["video"]` must be `null`, `output_contract.unmapped` must
   contain `video`, status must be `partial`, and `uncertainty` must say why.
5. **Break determinism.** Run `all` twice into `outA/` and `outB/` and `diff -r outA outB`. The
   products (markdown, JSON, SVG) must be byte-identical. If they differ, the "deterministic"
   claim in `00-overview.md` is false.

If none of the five fires, the four review criteria are supported by mechanical behaviour, not by
prose: complete (coverage + gaps), accurate (markers + conflict sides), reproducible (commands,
seeds, splits, metric definitions), defensible (concrete limits, no overclaim).

## Where to be sceptical

- The skill scores the *writing*, not the science. A package whose experiment is wrong can still
  score 1.0 if the materials consistently state the wrong thing; the `evidence_index.md` row
  "coverage measures presence, not truth" is the honest caveat.
- `gaps.md` is generated from absence; a reviewer may disagree with the priority. Severity is
  high/medium/low, decision support, not a truth claim.
- The one-shot baseline in `04-benchmark.md` was written for this benchmark. It is a control, not
  a claim about any particular model's output quality.
