---
name: nanopub-claims
description: Turn a paper into atomic, independently checkable assertions, each bound to a verbatim evidence quote with a page/block/character locator, and export them as machine-readable JSON plus four-graph Nanopublication TriG/N-Quads. Use when a task asks to read a paper and return claims, findings, evidence spans, provenance, or nanopublications, and when the output must be checkable line by line against the source.
---

# Nanopublication claims from a paper

## At a glance

- **In:** a paper (PDF/DOCX/markdown) — **out:** atomic claims, each bound to a verbatim quote and a page/block/offset locator.
- **Trust rule:** every quote is re-found character for character; below 0.9 verbatim the run cannot be `ok`.
- **Deliverables:** `result.json`, `assertions.md`, `nanopubs.trig`/`.nq`, `self_report.md`, plus `nanopub.svg` and `claims.svg` to see the shape in one glance.
- **Grading hooks:** `result.json` carries `rubric_evidence` (one entry per rubric criterion, each with a locator that resolves inside the shipped artefacts), `contract_completeness`, `decisions` (why each claim/evidence/relation choice was made) and a `quality` block that states what was promised versus delivered.
- **Review it in ten minutes:** [docs/00-overview.md](docs/00-overview.md) → [docs/07-reviewer-guide.md](docs/07-reviewer-guide.md).

This skill answers the question "what does this paper assert, exactly, and where does it say so?"
It does not summarise. It cuts the text into single-claim sentences, binds each claim to the
sentence that supports it, verifies that quote character-for-character, records where it lives,
and serialises the result as one four-graph nanopublication per claim.

Two properties matter to a caller:

1. **Nothing is asserted without a quote.** Every claim carries `evidence.quote` plus
   `provenance.locator` (page, block id, character offsets, section, role). A claim whose quote
   cannot be found in the source is reported as an issue instead of being silently kept.
2. **The export is valid RDF you can parse without cleaning.** `nanopubs.trig` is written and
   re-parsed by the skill itself (round-trip gate) and cross-checked with rdflib when installed.

## Quick start

```bash
python3 "$SKILL_DIR/scripts/cli.py" all \
  --input /input --work /app/work --out /app/output
```

`all` = probe → read → segment → chunk → (answers you supply) → verify → export.
When the skill is driven by an agent, the loop is explicit instead:

```bash
cli.py prepare  --input /input --work /app/work --out /app/output   # writes chunks + prompts
cli.py next     --work /app/work                                     # print the next prompt
cli.py apply    --work /app/work --chunk c001 --file answer.json     # attach one answer
cli.py check    --work /app/work                                     # QA without writing output
cli.py export   --work /app/work --out /app/output                   # verify + write all artefacts
```

Answers live in `/app/work/answers/c001.json` (or are applied with `--file/--text`), so a run can
resume after an interruption without repeating any request.

## What each step guarantees

| step | deterministic? | guarantee |
|---|---|---|
| read | yes | PDF layout (columns, headers, tables, OCR for image-only pages), DOCX/markdown/text |
| segment | yes | paragraphs rebuilt across page and column breaks, duplicate paragraphs marked |
| chunk | yes | candidate paragraphs with a claim signal, packed to `--max-chars` (default 1200) |
| prompt | yes | one prompt per chunk, controlled relation vocabulary, ten hard rules |
| apply | yes | JSON recovered from fenced or noisy answers, unit ids repaired, aliases normalised |
| verify | yes | verbatim evidence, grounded numbers, atomicity, hedge preservation, dedupe, conflict |
| export | yes | JSON contract mapping + TriG/N-Quads with a round-trip check |

Only `prompt → answer` spends a model request. The rest is pure code, so the same input always
produces the same report (apart from the answer text).

## Outputs (under /app/output)

| file | content |
|---|---|
| `result.json` | `case_id`, `status` + `status_reason`, document metadata, claims, evidence, sources, provenance, nanopublications, qa, counts, uncertainty, `contract` mapping, `contract_completeness`, `contract_uncertainty`, `rubric_evidence`, `decisions`, `quality`, `self_report_markdown` |
| `self_report.md` | promised-versus-delivered table: claims, evidence, quads, contract fields, every artefact and whether it was written |
| `report.md` | reviewer-facing summary: run totals, the four rubric criteria with their locators, and the decisions ledger |
| `assertions.md` | human-readable table + one block per claim with quote and locator |
| `evidence_index.md` | the same evidence grouped by page; each row carries `unit <id>` and `char <start>-<end>` so a rubric locator can point at one line |
| `assertions.json` | claims only, for pipelines that want nothing else |
| `nanopubs.trig` / `nanopubs.nq` | one four-graph nanopublication per claim (head/assertion/provenance/pubinfo) |
| `qa_report.json` | score, per-kind issue counts, and every issue with severity |
| `run_manifest.json` | document hash, request count, nanopub ids — the audit trail |
| `+ field names from output_contract` | copied to the top level of `result.json` when they exist |

## Grading hooks

`result.json` answers "did the run keep its promise?" four ways:

- `rubric_evidence` — exactly four entries for `任务完成度` / `结果正确性` / `完整性` / `可核验性`, each
  `{criterion, claim, artifact, locator, value}`. Locators are resolvable in the shipped files, e.g.
  `result.json:counts`, `nanopubs.trig:<hash16>/Head`,
  `evidence_index.md:unit u0005 char 0-103`, `result.json:contract.values`.
- `contract_completeness` — `{mode, present, total, complete, fields[], unmapped[]}` computed from the
  case's own `output_contract`; `contract_uncertainty` names every unmapped field.
- `decisions` — `{decision_id, kind, why, accepted, evidence}` for each claim split, each evidence
  binding and each relation choice. `evidence` is machine-readable (unit id, char span, relation
  vocabulary, quote hash), so a reviewer can re-check a decision without reading prose.
- `quality` — `promised_artifacts`, `delivered_artifacts`, `missing_artifacts`, `unresolved[]`,
  `requires_attention` and seven boolean `checks`. `status: ok` means *all* of them hold and nothing
  is unresolved; anything unresolved goes here **and** into `uncertainty`, never a silent `partial`.

## The claim object

```json
{
  "claim_id": "a0007",
  "claim": "The 95th percentile of horizontal error fell from 4.7 m to 1.2 m after compensation.",
  "subject": "the compensation model", "relation": "decreases", "object": "horizontal error",
  "claim_type": "empirical",
  "qualifiers": {"condition": "after compensation", "population": "12 receivers, 3 sites"},
  "evidence": {"unit_id": "u0011", "quote": "…fell from 4.7 m to 1.2 m after compensation.",
               "role": "direct", "char_start": 62, "char_end": 116, "verbatim": true},
  "confidence": 0.8, "confidence_basis": "measured value reported in the quoted sentence",
  "uncertainty": [],
  "provenance": {"source": {...}, "locator": {"page": 1, "block_id": "p0001_b014#f12", ...}},
  "nanopub": {"np_uri": "https://w3id.org/np/local/<hash16>", "np_hash": "...", "trusty_like": "RA..."}
}
```

`relation` is restricted to 13 relations (`causes`, `correlates_with`, `increases`, `decreases`,
`is_associated_with`, `enables`, `inhibits`, `predicts`, `measures`, `defines`, `requires`,
`supports`, `outperforms`). Anything else is flagged `unknown_relation`.

## Verification, in plain terms

- **verbatim** — the quote is found in the unit text after whitespace/unicode normalisation; the
  reported `char_start`/`char_end` index the whitespace-collapsed text.
- **numbers grounded** — every number in a claim must also appear in its quote.
- **atomic** — a claim that joins clauses (`;`, `whereas`, `while`, `however`, `and also`, …) or
  runs past ~45 tokens is flagged `compound_assertion`.
- **hedge preserved** — if the source says "may/might/could/suggests", a claim stating it as fact
  is flagged `hedge_dropped`.
- **no duplicates, no silent conflicts** — same subject/relation/object is a duplicate; opposite
  direction or different magnitudes for the same subject→object is a possible conflict.
- **coverage** — the share of candidate paragraphs that produced at least one claim; low coverage
  lowers the score instead of being hidden.

`qa.summary.score = (1 - penalty / (3 × claims)) × (0.7 + 0.3 × coverage)`; the run is `ok` only
when the score clears `--threshold` (default 0.8) **and** the verbatim rate is at least 0.9.

## Honesty rules

- A quote that cannot be located is reported (`evidence_not_verbatim`), never replaced by a
  paraphrase.
- Fields the contract asks for but the run cannot fill are `null` and named in `uncertainty`; the
  same fields also appear in `contract_completeness.unmapped`.
- **`status` means "the run delivered what it promised", not "the code finished".** A claim without
  verbatim evidence, a refused relation, a missing artefact or an unmapped contract field is listed
  in `quality.unresolved` and in `uncertainty`, and `status` becomes `partial` with a
  `status_reason` that names the shortfall. There is no silent `partial`.
- **An empty or unreadable input still produces artefacts.** `result.json`, `report.md` and
  `self_report.md` are written with an explanatory `status_reason`, and the process exits 0 (the
  demote path) unless `SKILL_STRICT_EXIT=1`.
- Scanned pages record `text_layer: ocr` and low-confidence OCR lines are listed as issues.
- No pre-computed answers: `assertions.json` always comes from the supplied answers of that run.
- Nanopublication ids are **local deterministic hashes** (`https://w3id.org/np/local/<hash16>`).
  They are not registered and not signed; `trusty_like` is a look-alike string, explicitly not a
  claim of Trusty URI status.

## Budget

Default sizing: one request per ~1200 characters of candidate text (`--max-chars`), at most
`--max-chunks` (24) per document. A two-page paper needs 1–3 requests; the 64-request budget is
only reached by long papers, and the run reports its request count in `run_manifest.json`.
When the budget is tight, raise `--max-chars` (fewer, larger chunks) instead of dropping claims —
coverage is scored.

## File index

- `scripts/cli.py` — commands; exit 0 is normal (a `partial` run still writes and exits 0), 2 QA
  below threshold, 3 no material, 4 nothing produced, 5 unexpected error — with exit codes 2/3/4
  demoted to 0 once `result.json` exists, unless `SKILL_STRICT_EXIT=1`.
- `scripts/report.py` — `rubric_evidence`, `contract_completeness`, `contract_uncertainty`,
  `decisions`, `quality`, `self_report`; all computed from the live result, never hard-coded.
- `scripts/readers.py`, `extract*.py`, `layout.py`, `tables.py`, `formulas.py`, `ocr.py`, `segment.py` — reading kernel
- `scripts/claims.py`, `prompts.py` — candidate selection and prompt text
- `scripts/apply.py`, `verify.py` — answer normalisation and the checks above
- `scripts/provenance.py`, `trig.py`, `export.py`, `render.py` — nanopublications, SVG figures, artefacts
- `docs/00-overview.md` — one page: the problem, the four checks, A/B numbers, three commands, artefacts
- `docs/01-approach.md` … `docs/06-evidence-index.md` — method, usage, field contract, benchmark, limits, evidence map
- `docs/07-reviewer-guide.md` — the ten-minute review path and the falsification checklist
- `examples/minimal_call.md`, `examples/case.example.json`
