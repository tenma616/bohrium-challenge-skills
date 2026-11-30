# Approach

The skill is built around one constraint: a reviewer must be able to take any exported claim,
follow its locator into the PDF, and read the sentence that supports it. Everything else follows
from that.

## The picture

Two figures carry the argument before any table does; both are written by `scripts/render.py`
(standard library only) during export, and both are listed in `result.json` under
`artifacts.nanopub_svg` / `artifacts.claims_svg`.

- **`nanopub.svg` — what one claim becomes.** Left to right: the paper node (title, authors, year,
  DOI — or the literal `not reported`); the first three extracted claims (claim text, subject /
  relation / object, confidence); then the four graphs of a single nanopublication as four boxes —
  `head`, `assertion`, `provenance`, `pubinfo` — with arrows labelled `np:hasAssertion`,
  `np:hasProvenance`, `np:hasPublicationInfo`. The footer restates the run
  (`claims=19 · quads=912 · roundtrip=ok · verbatim=1.00`), so the figure can be checked against
  `result.json` at a glance. It answers "what did the skill actually produce?".
- **`claims.svg` — how fine, how strong, how distributed.** One row per claim, top 20 by
  confidence: the claim text, a 0–1 confidence bar, and the section / paragraph / block it came
  from (`S1-P4 · p0003_b004`). Low-confidence claims stay visible — they are exactly the rows a
  reviewer should check first. It answers "is this a summary paragraph in disguise?".

`benchmark.svg` (written next to `benchmark.json`) uses the same module for the A/B chart: five
grouped bars per material, skill vs single pass.

## Pipeline

```
probe    → find materials, read case.json / output_contract
read     → layout-aware text (columns, running heads, tables, OCR fallback)
segment  → merge fragments into paragraphs, keep block ids and page numbers
chunk    → keep paragraphs that state something, pack them into request-sized chunks
prompt   → one prompt per chunk: split into atomic claims, quote them verbatim
apply    → parse the answer, repair unit ids, normalise relations and types
verify   → evidence, numbers, atomicity, hedge, dedupe, conflict, coverage
export   → result.json + assertions + evidence index + TriG/N-Quads + nanopub.svg / claims.svg
```

Only `prompt → answer` is non-deterministic. Given the same answers, the export is byte-stable
(the nanopublication ids are hashes of the assertion graph).

## Reading

The kernel is shared with the other reading skills in this portfolio and is deliberately
conservative:

- **Furniture detection** — repeated page headers/footers and page numbers are removed by
  string frequency, not by position guesses, so a header is only dropped when it repeats.
- **Columns** — gutters are found from an x-occupancy profile (a column boundary is a band that is
  *almost* empty, because a full-width title may cross it).
- **Bands** — a block wider than 62% of the page is a separator; content above and below it is read
  in its own band, left column before right column. This was a real bug: a right-column heading that
  overlapped the title band used to be dropped.
- **Paragraphs** — fragments are joined when the previous one does not end a sentence and the next
  starts in lower case (or CJK), on the same page or across a page break, in the same column.
- **Tables and formulas** — table cells become their own units (with a table id); superscripts and
  subscripts are kept as `^{}` / `_{}` so a formula is not flattened into prose.

## Which paragraphs get a request

`claims.signals()` scores each paragraph: a claim verb (+3), a number (+1), a causal connective
(+1), a comparison (+1), a hedge (+1), short text (−2). Paragraphs below 3 are skipped — they are
usually headings, captions of unrelated figures, or boilerplate. This is why a 2-page paper costs
1–3 requests instead of 20.

## Prompt contract

The prompt fixes the output schema and ten rules. The rules that carry the most weight:

1. one sentence = one claim; split `;`, `whereas`, coordinate clauses;
2. the quote must be copied character-for-character and be at most 300 characters;
3. any number in the claim must appear in the quote;
4. the relation must come from the controlled list of 13;
5. keep hedges ("may", "suggests", "in our setup") — do not upgrade them to facts;
6. missing information is the literal string `not reported`, never an invention;
7. no pronouns as subject/object — name the entity.

## Verification

The checks are the product. Each one is deterministic and produces a named issue:

| check | issue kinds |
|---|---|
| evidence found in the unit text | `missing_quote`, `unknown_unit`, `evidence_not_verbatim`, `offset_approximate`, `quote_too_broad`, `low_overlap` |
| numbers grounded in the quote | `number_unsupported` |
| claim is atomic | `compound_assertion`, `claim_too_long` |
| hedges survive | `hedge_dropped`, `hedge_weakened` |
| controlled vocabulary | `unknown_relation`, `missing_relation`, `missing_subject/object`, `vague_subject/object` |
| collection level | `duplicate_assertion`, `possible_conflict` |

`score = (1 − penalty / (3 × claims)) × (0.7 + 0.3 × coverage)`, with severities weighted
high 3, medium 1, low 0.4. The run is `ok` only if `score ≥ threshold` **and** the verbatim rate is
≥ 0.9 — a run that cannot quote its own evidence is never reported as a success.

## Export

`provenance.nanopub()` writes four graphs per claim:

- `head` — `this: a np:Nanopublication` plus `np:hasAssertion/hasProvenance/hasPublicationInfo`;
- `assertion` — the claim as `npv:AtomicAssertion` with subject/relation/object/claimText/confidence
  and one predicate per qualifier;
- `provenance` — `prov:wasDerivedFrom` the source file, an `npv:EvidenceSpan` node carrying the
  quote, unit id, block id, page and character offsets, and the extraction run metadata;
- `pubinfo` — `dct:created`, license, `npx:hasNanopubType`, label, source title/year/DOI and the
  paper authors as `foaf:Person` nodes with `dct:creator` links.

The TriG writer and parser are part of the skill (no rdflib requirement). `roundtrip()` writes,
re-parses and compares canonically; a mismatch fails the export. When rdflib is installed the tests
cross-check the same file with it.
