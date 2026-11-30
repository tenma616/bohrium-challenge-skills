# Benchmark

One material, two conditions, the same verifier. The baseline is what an honest single-pass agent
does: one request for the whole paper, every paragraph turned into one "claim", no quote, no locator,
no verification. The skill condition uses the pipeline in this repository.

## Numbers

| material | condition | claims | atomicity | verbatim evidence | locator | export valid | quads | requests | seconds | QA score |
|---|---|---|---|---|---|---|---|---|---|---|
| `paper.pdf` (2 pages, two columns) | skill | 19 | 0.947 | 1.000 | 1.000 | yes | 912 | 2 | 4.93 | 0.982 |
| `paper.pdf` | baseline | 16 | 0.812 | 0.000 | 0.000 | no | 0 | 1 | — | — |

- **atomicity** — share of claims that are single propositions (the verifier's own
  `compound_assertion` check, applied identically to both conditions).
- **verbatim evidence / locator** — share of claims whose quote is found character-for-character in
  the source and whose page/block/offset is recorded. The baseline is 0 by construction: it never
  asks for a quote.
- **export valid** — TriG written, re-parsed and canonically equal (round-trip).
- **requests** — model calls. The skill spends one per ~1200 characters of candidate text.

The benchmark regenerates its answers with `tools/simulate_claims.py`, so it measures what the
pipeline enforces, not how a particular model writes. That is why its atomicity is `0.947` while the
shipped `demo/out` run (curated answers) is `1.0`: the simulator leaves one sentence compound and the
verifier flags it instead of hiding it.

## What the pipeline buys, concretely

1. **Quotes that exist.** On the two-page paper, 19/19 claims have a verbatim quote and a locator;
   the single-pass condition has none. This is the difference between "reviewable" and "trust me".
2. **Fewer compound assertions.** 0.947 vs 0.812 atomicity. The remaining compound claim in the
   skill run (`We evaluate 12 receivers … and propose …`) comes from the *simulator* used to
   generate benchmark answers, and the verifier flags it instead of hiding it.
3. **A serialisation that parses.** 912 quads, round-trip clean, cross-checked with rdflib in the
   test suite. The baseline has no RDF at all.
4. **Honest failure.** The verifier reports hedge drops, ungrounded numbers and duplicate
   assertions; the baseline cannot, because it has no per-claim structure to check.
5. **A report that explains itself.** The skill condition writes `rubric_evidence`,
   `contract_completeness` and 40 `decisions` for the demo run; the baseline has nothing to explain,
   because it never recorded a decision.

## Reproduce

```powershell
# A/B on the shipped material (writes demo/ab/benchmark.json, .md and .svg)
.\.venv\Scripts\python.exe tools\benchmark.py --materials demo\input\paper.pdf --out demo\ab

# verifier behaviour on injected defects (drop a quote, compound sentence, missing relation)
.\.venv\Scripts\python.exe tools\simulate_claims.py --work tmp\w --sabotage drop_quote
.\.venv\Scripts\python.exe skill\scripts\cli.py check --work tmp\w
```

Add more paths after `--materials` to benchmark other papers; each one adds a row.

## Caveats

- The answers in both conditions come from `tools/simulate_claims.py`, a deterministic stand-in for
  a language model. It is deliberately mechanical: it splits sentences and copies them as quotes.
  The comparison therefore measures **what the pipeline enforces**, not how well a particular model
  writes. A weaker model would produce more `hedge_dropped` and `compound_assertion` issues — which
  the verifier would report, and the baseline would not.
- Timings are from this workstation (Windows 11, Python 3.12.14); they are indicative, not a
  service-level claim.
- The material is a synthetic paper written for this portfolio (same generator as the other reading
  skills), so the numbers are reproducible by anyone running the command above.
