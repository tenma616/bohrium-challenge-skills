# Approach

The skill splits translation into a deterministic shell and a single creative step
(translating masked text). Everything a script can decide is decided by a script.

## Pipeline

```
probe    material discovery, contract detection (case.json fields)
extract  PDF / DOCX / MD / TXT → pages[blocks[lines[spans]]]
ocr      image-only pages → text blocks in PDF point coordinates
tables   cell grids, merged cells, cross-page continuation
layout   running heads/footers, gutters, bands, reading order, roles
formulas superscript/subscript detection, equation numbers
segment  complete paragraphs, cross-page and cross-column merging
protect  placeholders for quantities, citations, refs, formulas, URLs
chunks   ≤8 units / ≤900 tokens, glossary + neighbour context
apply    restore placeholders, per-unit audit, resumable state
qa       whole-document gate: coverage, terms, placeholders, duplicates
finalize result.json + document.md + qa_report.json per the output contract
```

## Why each piece exists

**Segmentation before translation.** A page break in the middle of a sentence is the single
most common way a long translation loses or duplicates a clause. Units are built from full
paragraphs after sentence-level continuation merging, so a page break never creates a unit
boundary. Each unit keeps *all* source block ids it came from.

**Placeholders instead of instructions.** Telling a model "keep the numbers" is a wish.
Masking `2.3 dB` into `⟦N3⟧` and restoring it from the original string is a guarantee: the
restored text either contains exactly the original characters or the audit fails loudly.
Restoration requires each token exactly once; missing, duplicated and unknown tokens are all
errors, and the raw answer is kept for accounting.

**Glossary as data, not prose.** Terminology is a JSON table with `locked_at`, `variants`
and `evidence_unit`. The table is injected into every chunk prompt and checked in every
unit, and a source term present in the unit but missing from its translation is a
high-severity violation. Variants are recorded when a term is re-locked, so a downstream
reviewer can see what changed and when.

**Evidence per unit.** The final markdown ends every unit with
`[p3 u0012 | p0003_b004]`, and `result.json` carries `sources[] {page, block_id,
text_sha256}`. A reviewer can jump from a translated sentence to the page and block it came
from, and can verify the source bytes.

**Layout engine reused from the PDF parsing skill.** Columns, bands, captions, footnotes and
table cells are needed here for the same reason: a paragraph must be complete and in the
right order before it can be translated faithfully.

## Design decisions worth knowing

* **One chunk = one model request.** Chunking is a hard cap (8 units / 900 tokens), not a
  heuristic, so the request count is predictable and stays inside the 64-request budget.
* **Resumable state.** `translations.json` is written after every `apply`; a crash resumes
  from `next` without re-translating finished chunks.
* **Quality gate is a gate.** `check` exits 2 below threshold so an automated loop can send
  the failing units back instead of shipping a document with dropped numbers.
* **Honest status.** `ok` only when every unit translated and no high-severity issue remains;
  `partial` when the document itself is partly unreadable; `failed` when no text could be
  recovered at all.
