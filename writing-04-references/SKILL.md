---
name: citation-manager
description: Manage citations and the reference list of a manuscript — place markers at the claim that needs support, renumber by first mention, rebuild the list, merge duplicate library records under named rules, convert between BibTeX/RIS/CSL-JSON and GB/T 7714-2015 or APA 7, and report which sentences the cited work actually supports.
---

# citation-manager

Four invariants, four ways to check them. Everything except candidate ranking is deterministic; the
demo and the A/B run with **zero model requests**.

## At a glance

| | this skill | one-pass baseline (same inputs) |
|---|---|---|
| claim sentences supported by their citation | 3/8 | 1/8 |
| citations dropped at a paragraph end | 0 | 3 |
| duplicate records merged under a named rule | 3 | 0 |
| list entries (library holds 13 records) | 8 | 3 |

## Quick start

```bash
python3 scripts/cli.py all --input /input --work /app/work --out /app/output
```

`/input` holds the manuscript plus a library export; `/app/output` receives `result.json`,
`revised.md`, `self_report.md`, `reference_list.txt`, `qa_report.json` and three SVG figures.
Exit 0 = QA passed, 2 = below threshold (report still written), 3 = no manuscript, 5 = unexpected
error. `result.json` additionally carries `rubric_evidence` (one array per criterion, each entry
locating a real artefact of this run), `contract_completeness` (one row per declared output field)
and, at the end of `revised.md`, a change-rationale table.

## The four things it guarantees

1. **挂得对 / anchored** — every citation sits on the sentence that needs support; when a sentence
   has several clauses the marker goes before the clause's punctuation, not at the paragraph end.
   Each insertion is logged with its placement evidence (`P1` lexical candidate or `P2` section
   prior) in `changes.json` and in the rationale table of `revised.md`.
2. **编得顺 / in sync** — markers renumbered by first mention, list rebuilt from the same work ids,
   every old → new move drawn in `numbering.svg` and justified by the first-mention sentence that
   fixes the rank.
3. **收得净 / deduped** — D1 DOI, D2 preprint↔published, D3 title similarity (Chinese bigram aware),
   D4 bilingual title. Each merge names its rule and the fields it kept; pairs it refuses are listed
   with a reason (`same author, different work`).
4. **对得上 / supported** — per-sentence verdict `supported / weakly_supported / unsupported`,
   scored on title and venue terms, reported honestly including the weak ones; every cited sentence
   has a verdict row and `verification.summary` counts them.
5. **Nowhere to hide / contract** — every declared `output_contract` field gets a status
   (`filled / empty / not_produced`); a field that cannot be filled is named in `uncertainty` with
   what material is missing instead of being passed as a silent null.

## What it will not do

Invent a source, rewrite your prose, merge two records without a stated rule, or claim support it
cannot measure. See `docs/05-limitations.md` for the full list.

## Files

| file | what it is |
|---|---|
| `docs/00-overview.md` | the four criteria mapped to artefacts |
| `docs/01-method.md` | pipeline, identity ladder, numbering plan |
| `docs/02-usage.md` | flags, inputs, outputs, exit codes |
| `docs/03-contract.md` | `result.json` contract, rubric evidence and field mapping |
| `docs/04-benchmark.md` | A/B numbers and caveats |
| `docs/05-limitations.md` | ten things it does not do |
| `docs/06-evidence-index.md` | claim → artefact → falsifier |
| `docs/07-reviewer-guide.md` | ten-minute review path |
| `environment/resources.yaml` | runtime, optional packages, resource entry point |
| `examples/` | smallest input and the shape of the output |
| `EVIDENCE.md` | one-file evidence pack: benchmark table, contract coverage, self report, rationale |

## See also

`docs/07-reviewer-guide.md` is the intended first read: three figures, one spot-checked citation,
sixteen tests, five falsifiers.
