# Evidence index

Which claim in `SKILL.md` is backed by which artefact, and how to re-check it. Every row is
reproducible on this machine from the repository root (command examples in PowerShell).

## Claims → evidence

| claim (SKILL.md) | evidence | how to re-check |
|---|---|---|
| "Nothing is asserted without a quote" | `result.json → claims[*].evidence.quote`, `evidence[]`, `qa.evidence_verbatim_rate = 1.0` | `cli.py export --work tmp\demo_w --out tmp\x`, inspect `qa` |
| quotes are character-for-character | verifier `check_evidence` returns `evidence_not_verbatim` for a mutated quote; test `test_verifier_rejects_non_verbatim_quote` | `.venv\Scripts\python.exe -m pytest tests -q -k verbatim` |
| locators point into the page | `claims[*].provenance.locator` = page + `block_id` (`p0001_b014#f12`) + char offsets; `evidence_index.md` repeats `unit <id>` + `char <start>-<end>` per row | open `demo/out/evidence_index.md` next to `demo/input/paper.pdf` p1 |
| export is valid RDF | `nanopublications.roundtrip_ok: true`, 912 quads; test `test_trig_roundtrip_and_rdflib_agreement` cross-checks with rdflib | `.venv\Scripts\python.exe -m pytest tests -q -k trig` |
| one nanopublication per claim, four graphs | `nanopubs.trig` (each subject carries `head` / `assertion` / `provenance` / `pubinfo` graphs), `nanopublications.graphs_per_nanopub: 4` | `.venv\Scripts\python.exe -m pytest tests -q -k trig` |
| claims stay atomic | `qa.atomicity_rate`; a compound claim is flagged `compound_assertion`, not hidden | `test_verifier_flags_unsupported_number_and_compound_claim`; `qa_report.json → issues` |
| numbers are grounded | verifier `check_numbers` (`number_unsupported`); test `test_verifier_flags_unsupported_number_and_compound_claim` | `.venv\Scripts\python.exe -m pytest tests -q -k number` |
| hedges survive | verifier `check_hedge` (`hedge_dropped`); test `test_hedge_detection_catches_dropped_claim_hedge` | `.venv\Scripts\python.exe -m pytest tests -q -k hedge` |
| controlled relations | `prompts.RELATIONS` (13 values); verifier `unknown_relation`; `decisions[kind=relation_choice].evidence.in_vocabulary` | `.venv\Scripts\python.exe -c "import sys;sys.path.insert(0,'skill/scripts');import prompts;print(len(prompts.RELATIONS))"` |
| honest partial results | `status: partial` + `status_reason` + `quality.unresolved` + `uncertainty`; tests `test_unresolved_items_become_quality_not_silent_partial`, `test_cli_surfaces_failed_verification` | `python tools\simulate_claims.py --work tmp\w --sabotage drop_quote` then `cli.py check --work tmp\w` |
| an empty input still produces artefacts | `result.json` + `report.md` + `self_report.md` with `status: partial` and `uncertainty[kind=no_material]`; tests `test_empty_input_reports_no_materials`, `test_broken_material_still_emits_result_json` | `cli.py all --input <empty dir> --work tmp\w --out tmp\o` → exit 0 |
| rubric evidence resolves in shipped files | `result.json → rubric_evidence`: four entries, locators `result.json:counts`, `evidence_index.md:unit u0005 char 0-103`, `result.json:contract.values`, `nanopubs.trig:<hash16>/Head`; test `test_rubric_evidence_has_four_resolvable_locators` | open `demo/out/result.json`, copy each locator, check the named token is in the named file |
| the contract is covered, field by field | `contract_completeness` (`present` / `total` / `complete` / `unmapped[]`), `contract_uncertainty`; test `test_contract_completeness_covers_every_contract_field` | `result.json → contract_completeness` vs `input/case.json → output_contract` |
| decisions carry machine-readable evidence | `decisions`: `claim_split` (2), `evidence_binding` (19), `relation_choice` (19), each with `why` + payload | `demo/out/result.json → decisions` |
| the self report counts what the run says | `self_report.md` table vs `counts`; test `test_self_report_counts_match_result` | open `demo/out/self_report.md` next to `result.json → counts` |
| survives image-only pages | fixture `fixtures/scan_two_column.pdf`; `text_layer: ocr` | `cli.py probe --input fixtures` (needs the PDF fixture shipped) |
| beats single-pass extraction | `docs/04-benchmark.md`, `demo/ab/benchmark.json` (verbatim 1.0 vs 0.0, locator 1.0 vs 0.0) | `.venv\Scripts\python.exe tools\benchmark.py --materials demo\input\paper.pdf --out demo\ab` |
| resumable, budgeted | `run_manifest.json → budget.model_requests_used`; `state.json`; `--max-chunks` | `cli.py prepare` then `cli.py next` twice (same prompt) |

## Artefact map

| artefact | produced by | contains |
|---|---|---|
| `demo/out/result.json` | `cli.py export` (`export.build_result` + `report.finalise`) | the full contract, `rubric_evidence`, `contract_completeness`, `decisions`, `quality` |
| `demo/out/self_report.md` | `report.self_report` | promised vs delivered: claims, evidence, quads, contract fields, every artefact |
| `demo/out/report.md` | `report.report_markdown` | reviewer-facing summary: totals, the four rubric criteria, the decisions ledger |
| `demo/out/assertions.md` | `export.build_assertions_md` | claims as a table plus one block each |
| `demo/out/evidence_index.md` | `export.build_evidence_index` | evidence grouped by page, `unit` + `char` on every row |
| `demo/out/nanopubs.trig` / `.nq` | `provenance.build_all` + `trig.write_*` | four graphs per claim |
| `demo/out/qa_report.json` | verifier | score, counts, every issue |
| `demo/ab/benchmark.json` / `.md` / `.svg` | `tools/benchmark.py` | the A/B table |

## What would falsify these claims

- A quote that cannot be located in the source but passes as `verbatim: true` → run
  `cli.py check` on a sabotaged answer; `evidence_not_verbatim` must appear
  (`test_verifier_rejects_non_verbatim_quote`).
- A TriG file that rdflib parses to a different triple set → `test_trig_roundtrip_and_rdflib_agreement`
  fails.
- A run that reports `status: ok` with `evidence_verbatim_rate < 0.9` → `verify.run`'s `passed`
  predicate would be violated; `test_cli_end_to_end_on_markdown` asserts it does not happen.
- A `rubric_evidence` locator that points at a non-existent file or token → the locator test fails.
- A `status: ok` run whose `quality.unresolved` is non-empty → `report.finalise` would be violated;
  `test_unresolved_items_become_quality_not_silent_partial` asserts the opposite.
