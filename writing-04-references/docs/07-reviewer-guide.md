# Ten-minute review path

1. **Look at `citation_map.svg`.** Blue = the sentence's citation supports it; pale blue = weak;
   orange = a claim sentence with no source; grey = no claim. If orange is high, the skill failed
   the first criterion and you can stop there.
2. **Look at `dedupe.svg`.** Three merges, each labelled with the rule, and one red dashed pair that
   was deliberately kept apart. Open `result.json → refused[0]` and read the reason.
3. **Look at `numbering.svg`.** Every number move is drawn; a missing arrow means that entry did not
   move, which is also a claim you can check.
4. **Spot-check one citation end to end.** Pick a verdict in `result.json → verification.verdicts`,
   find that sentence in `revised.md`, then find the quoted source in `reference_list.txt`.
5. **Read `self_report.md`.** One page: what the run did, one row per declared `output_contract`
   field (`filled` / `empty` / `not_produced`), and one paragraph per criterion carrying this run's
   own counts. Cross-check it against `result.json → rubric_evidence`.
6. **Run the tests.** `python -m pytest tests -q` — sixteen tests, one per claim in this folder.
7. **Run the A/B.** `python tools/benchmark.py --input fixtures --out demo/ab`, then compare with
   `demo/ab/benchmark.md`.
8. **Attack it.** Delete a marker from `manuscript.md`: QA must drop below threshold (exit 2).
   Change a DOI to `10.9999/x`: `verify` must report `doi_malformed`. Duplicate a library record:
   `dedupe` must merge it and say `D1-doi`. Delete a `rubric_evidence` locator: a test must fail.

## Falsifiers

- If a marker in `revised.md` has no entry in the list → contract broken.
- If the list has an entry no sentence cites → contract broken.
- If `refused` contains a pair with the same DOI → D1 wrongly refused.
- If `supported` counts a sentence whose cited title shares no term → support scoring is broken.
- If two runs over the same inputs differ → determinism broken.

Reproduce everything: `python scripts/cli.py all --input fixtures --work /tmp/w --out /tmp/o`.
