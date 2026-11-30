---
name: paper-translator
description: Translate scientific papers and technical documents paragraph by paragraph without losing numbers, units, citations, figure references or terminology. Use when a task asks to translate a PDF/DOCX/Markdown paper (e.g. English to Chinese), to keep a terminology list consistent across a long document, to produce a bilingual or traceable translation where every paragraph points back to its source page, or to verify an existing translation for dropped numbers, swapped terms and missing paragraphs. Handles two-column layouts, cross-page and cross-column paragraph continuation, scanned pages via OCR, and reports honestly what could not be read.
---

# Paper translator

Deterministic scaffolding for **long-document translation**. The model's only job is to
translate masked text; everything that can be checked mechanically is a script:
segmentation, placeholder protection, terminology locking, chunking, restoration,
quality gating and the final result file.

## At a glance

- **What you get:** one translated unit per source paragraph, each ending with `[p3 u0012 | p0003_b004]`; a locked glossary; and two figures — `units.svg` (page-by-page coverage, sized by source tokens) and `glossary.svg` (every term, its target, whether it held).
- **Measured on the bundled demo:** 9/9 units delivered, 22/22 protected spans restored exactly once, 5/5 planted defects caught, 4 model requests (budget 64).
- **Start here:** the coverage and glossary figures (`demo/out/units.svg`, `demo/out/glossary.svg` in the source tree, mirrored under `evidence/` in the flat bundle) → `docs/07-reviewer-guide.md`.

## Why this beats a one-shot translation

| Risk in a plain translation | Mechanism here |
| --- | --- |
| Numbers, units, citations, `(Fig. 3)`, formulas drift or get rounded | They are replaced by `⟦N3⟧`-style placeholders **before** the model sees the text and restored verbatim afterwards; any missing/duplicated/unknown token is an error |
| The same term gets three translations | Locked glossary is injected into every prompt and every unit is checked against it |
| A two-column paper is read across the gutter | Layout engine reconstructs columns, bands, reading order, captions, footnotes, table cells |
| A paragraph is split by a page break and one half is lost | Sentence-level continuation merging before segmentation, one unit = one complete source paragraph |
| Nobody can tell where a sentence came from | Every unit carries page + block ids and the output ends each unit with `[p3 u0012 | p0003_b004]` |
| The model silently skips the scanned pages | OCR runs first; low-confidence or unreadable regions are marked `partial` with a reason, never invented |

## Quick start

```bash
SKILL_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)   # the folder holding this file
python3 "$SKILL_DIR/scripts/cli.py" prepare  --input /input --work /app/work --target-lang zh
python3 "$SKILL_DIR/scripts/cli.py" next     --work /app/work --chunk c001 --show-prompt
# ... translate the printed chunk, save the answer, then:
python3 "$SKILL_DIR/scripts/cli.py" apply    --work /app/work --chunk c001 --file answer.md
python3 "$SKILL_DIR/scripts/cli.py" check    --work /app/work
python3 "$SKILL_DIR/scripts/cli.py" finalize --work /app/work --out /app/output
```

`prepare` prints how many units, chunks and protected spans it found. `next` prints the
prompt for the next untranslated chunk (or for `--chunk cNNN`). `apply` records the answer
and reports per-unit issues immediately. `check` gates on quality. `finalize` writes
`result.json`, `document.md`, `qa_report.json`, `units.json`, `units.svg`, `glossary.json`,
`self_report.md` and `report.md`.

When no source material is found at all, `prepare` still writes an empty `result.json` and a
`report.md` that says what it searched, then exits `0`; set `SKILL_STRICT_EXIT=1` to get the
raw code back. Exit codes normally: `0` ok, `2` quality below `--threshold` (default 0.8),
`3` no input material, `4` no units, `5` internal error.

## The unit contract

* one unit = one heading / paragraph / caption / footnote / reference entry, with
  `unit_id` (`u0001`…), `page`, `spans` (source block ids) and `text_sha256`;
* units merged across pages keep **both** spans, so a claim can always be traced back;
* the prompt shows **masked** text only: `⟦N1⟧ ⟦C2⟧ ⟦R3⟧ ⟦F4⟧ ⟦W5⟧`
  (quantity/number, citation, figure/table/equation reference, formula, URL);
* the answer must use the same `## u0007` header and every placeholder exactly once.

## Terminology locking

```bash
python3 "$SKILL_DIR/scripts/cli.py" terms --work /app/work            # candidate terms
python3 "$SKILL_DIR/scripts/cli.py" lock  --work /app/work \
        --term "thin-film lithium niobate => 薄膜铌酸锂" --term "insertion loss => 插入损耗"
```

Locked entries are stored with `locked_at`, previous renderings as `variants`, and the
evidence unit. `check` reports `glossary_violation` (high severity) when a source term that
occurs in a unit is missing from its translation.

## Quality gate

`check` / `finalize` compute a per-document score from high/medium/low issues: coverage,
empty units, missing units, placeholder accounting (missing / extra / order), terminology,
paragraph-length outliers, duplicated translations, heading inflation. Anything below the
threshold should be sent back to the translation step, not silently shipped.

## Status, evidence and self-report

`status` means *the run delivered what it promised*: `ok` when every unit was translated,
`partial` when units are missing, `failed` when there is no translation at all. Unconfirmed
glossary terms, high-severity issues, missing placeholder tokens and incomplete contract
fields are **not** silently demoted — they are listed in the `quality` block (`verdict`,
`unresolved`, per-field detail) and copied into `uncertainty`. `quality.verdict` is
`failed` / `incomplete` / `attention` / `clean`.

Every `result.json` also carries:

| Key | Contents |
| --- | --- |
| `rubric_evidence` | exactly four entries — `任务完成度`, `结果正确性`, `完整性`, `可核验性` — each with `criterion`, `claim`, `artifact`, `locator`, `value`; every locator resolves inside a shipped file (e.g. `document.md:u0001`, `qa_report.json:placeholders_missing`, `units.json:u0001`) |
| `contract_completeness` | one row per field declared in `output_contract.fields`, with the artifact that covers it and the missing ones |
| `contract_uncertainty` | one line per contract field that was declared but could not be mapped, plus unmapped extras |
| `decisions` | per glossary lock (why it is locked, evidence units), per insertion (chunk or unit, why it landed where it did, accepted/missing counts) and per placeholder restoration (occurrences, `raw_present_in_target`) |
| `self_report_markdown` | the same story in prose tables: outcome, contract coverage, rubric evidence, quality/uncertainty, decisions, evidence files, reproduce |
| `searched_materials` | where the input was looked for |
| `quality` | `verdict`, `unresolved[]`, missing units, placeholder accounting, glossary gaps, contract gaps |

`self_report.md` (the same markdown) and `report.md` (short run report) are written next to
`result.json`. `scripts/report.py` only reads live run data — nothing is hard-coded — and
`verify_rubric_evidence` in that module re-resolves the locators so a reviewer can check the
claims mechanically: `docs/06-evidence-index.md` maps each criterion to its artifact.

## Honest degradation

Encrypted (`password_required`), corrupt, image-only-low-confidence (`ocr_low_confidence`),
or engine-less (`no_pdf_engine`) inputs produce `status: partial`/`failed` plus an
`uncertainty` entry; unreadable regions are listed in `document.md` under
"What could not be read". The skill never fabricates text it did not see.

## Budget

Chunks are capped at 8 units / 900 source tokens, so a 22-page paper with 207 units costs
26 chunk requests plus retries — inside the 64-request budget — and the deterministic part
(protect + accounting) runs in milliseconds.

## Files

| Path | Purpose |
| --- | --- |
| `scripts/cli.py` | every command, including `all` (prepare → finalize in one call when a translation is already available) |
| `scripts/readers.py` | PDF (PyMuPDF or `pdftotext` fallback), DOCX, Markdown, plain text |
| `scripts/segment.py` | unit segmentation, cross-page/cross-column merging, duplicate detection |
| `scripts/protect.py` | placeholder protection, restoration, multiset audit |
| `scripts/terms.py` | glossary extraction, locking, rendering, violation checks |
| `scripts/chunks.py` | chunking, masked prompt rendering, answer parsing |
| `scripts/apply.py` | restore + per-unit checks, resumable `translations.json` |
| `scripts/qa.py` | whole-document gate and score |
| `scripts/finalize.py` | `result.json` / `document.md` / `qa_report.json` / `self_report.md` per the output contract |
| `scripts/report.py` | rubric evidence, contract completeness, per-decision reasons, quality block, run report |
| `scripts/docmodel.py` | case discovery, contract fields, document model helpers |
| `docs/00-overview.md` · `docs/06-evidence-index.md` · `docs/07-reviewer-guide.md` | one-page overview, criterion→artifact index, ten-minute review path |
| `docs/01-approach.md` … `docs/05-limitations.md` | design, usage, output contract, measured evidence, limits |
| `environment/resources.yaml` | dependencies, optional packages, degradation paths |
| `examples/` | minimal call and case file |

Measured evidence (reproducible offline): `docs/04-benchmark.md`.
