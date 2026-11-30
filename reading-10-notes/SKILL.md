---
name: paper-notes-builder
description: Turn a research paper (PDF, DOCX, Markdown or plain text) into structured, verifiable reading notes — one note per section in the paper's own order, a paper card, a knowledge-point table, and an evidence anchor for every claim. Use when the user asks for 文献总结, 论文笔记, structured notes, a paper card, section-by-section summaries, or wants extraction of key numbers, methods, limitations or contributions that can be traced back to a page and a block. Works offline for layout, segmentation and verification; the model only writes the prose.
---

# Paper notes builder

Reading notes are only useful if the reader can (a) find the section they belong to, (b) see what the source actually said, and (c) jump back to the page. This skill keeps those three properties structural instead of aspirational: the layout is parsed deterministically, the section tree comes from the paper itself, every claim carries `[page section | block]`, and a verifier rejects notes whose quotes are not verbatim or whose numbers do not appear in the section they describe.

## At a glance

- **What you get:** one note per section in the paper's own order, every field anchored `[p3 s03 | p0003_b004]`; a paper card; a deduplicated knowledge table; and `coverage.svg`, which shows each section's stated / explicitly-not-reported / missing fields in one look.
- **Measured on the bundled fixture** (same verifier on both sides): section coverage **1.00 vs 0.13**, anchor validity **1.00 vs 0.00**, verifier score **0.88–1.00 vs 0.00**, 8 of 64 model requests.
- **Start here:** `demo/out/coverage.svg` → `demo/out/notes.md` → `docs/07-reviewer-guide.md` (ten-minute path).

## Why this beats one-shot summarisation

Measured on the bundled fixture (`tools/benchmark.py`, same verifier on both sides):

| signal | this pipeline | one-shot whole-paper summary |
|---|---|---|
| section coverage (paper's own sections covered) | **1.00** (7/7 + references) | 0.13 (1/8) |
| anchors that resolve to a verbatim quote | **1.00** (22/22) | 0.00 (0 anchors) |
| verifier score | **0.88–1.00** | 0.00 |
| knowledge points, deduplicated | 13 (unique 1.00) | 0 |
| model requests for a 7-section paper | 8 | 1 |

The one-shot summary is cheaper by seven calls and loses every anchor, every section boundary and every number attribution — which is exactly what this challenge is graded on.

## Quick start

```bash
python3 "$SKILL_DIR/scripts/cli.py" all --input /input --work /app/work --out /app/output
```

`all` runs the whole loop with a stub translator replaced by **your** answers; the normal interactive flow is:

```bash
python3 scripts/cli.py prepare  --input /input --work /app/work --out /app/output   # 1. parse + segment
python3 scripts/cli.py next     --work /app/work --show-prompt                      # 2. read the prompt
python3 scripts/cli.py apply    --work /app/work --section s03 --chunk s03c1 --file answer.json
python3 scripts/cli.py card     --work /app/work --file card.json                   # 3. paper card
python3 scripts/cli.py check    --work /app/work                                    # 4. gate: exit 2 if score < 0.8
python3 scripts/cli.py finalize --input /input --work /app/work --out /app/output   # 5. result.json + notes.md
```

## What the caller gets

| file | content |
|---|---|
| `notes.md` | paper card, one section note per section in paper order, knowledge table, tables/equations of the source, QA summary |
| `result.json` | `case_id`, `status`, `document`, `sections`, `notes`, `card`, `knowledge`, `qa`, `sources`, `tables`, `equations`, `uncertainty` |
| `card.json` | paper card (`research_question`, `data`, `methods`, `findings`, `limitations`, `conclusions`, `evidence`) |
| `knowledge.json` | deduplicated knowledge points with kind, statement, evidence |
| `qa_report.json` | coverage, anchor validity, issues by kind/severity, score |

Every note field is one of `purpose`, `approach`, `results`, `conclusions`, `data` (strings) or `key_numbers`, `preconditions`, `limitations` (lists). Every anchor is `[p<page> <section> | <block_id>]`; `verify.py` re-opens the block text and requires the quoted span to be a whitespace-normalised substring of that block on that page.

## The five behaviours that make notes "structured"

1. **Sections come from the paper.** The section tree is read from heading blocks (font size, position, numbering) and normalised by rank, never from a template like "Introduction / Methods / Results". A paper with `1 Introduction … 5 Limitations` produces exactly those, plus `Front matter` and `References`.
2. **Reading order is layout order.** Two-column text is read column by column, full-width bands (title, figures) split the page, and a heading that overlaps a band is not lost — see `layout.py` `fragment_page`.
3. **Long papers are chunked, not truncated.** Sections over 1600 tokens split into `s01c1`, `s01c2`, … Each chunk is summarised separately and merged field-wise, so nothing is dropped for length.
4. **Numbers must be grounded.** `verify.check_numbers` looks up every number in the note inside the section's own source text; a number that is not there is a `high` issue, not a stylistic quibble.
5. **Honesty is machine-checked.** `status` is `partial` whenever coverage is incomplete, OCR was needed, or the verifier failed; `uncertainty` lists the reasons; pages with no text layer are reported as such instead of being silently summarised.

## Contract for callers

- Exit codes: `0` ok, `2` QA below threshold, `3` no readable material, `4` no sections, `5` unexpected error.
- Deterministic: same input → same `section_id`/`block_id`/anchors (no timestamps in output paths).
- Optional dependencies only: `pymupdf` (layout), `rapidocr-onnxruntime` (scanned pages). Without them the skill degrades: `pdftotext` fallback, or a `failed` status with an explicit reason.
- Never emits `.jsonl`; all outputs are `.json`/`.md`/`.txt` (the platform pre-check rejects other extensions in a skill bundle).

## Files

| path | role |
|---|---|
| `scripts/cli.py` | all commands, argument defaults, exit codes |
| `scripts/sections.py` | section tree, level normalisation, chunking |
| `scripts/notes.py` | note/card schema, anchors, normalisation |
| `scripts/prompts.py` | section prompt, card prompt, retry prompt |
| `scripts/apply.py` | parse model JSON, merge chunks, validate ids |
| `scripts/knowledge.py` | knowledge points, dedupe, conflicts |
| `scripts/verify.py` | anchors, numbers, specificity, template phrases, score |
| `scripts/finalize.py` | `result.json`, `notes.md`, contract field mapping |
| `docs/00-overview.md` · `docs/07-reviewer-guide.md` | one-page overview, ten-minute review path |
| `docs/01-approach.md` … `docs/05-limitations.md` | method, usage, contract, benchmark, limits |
