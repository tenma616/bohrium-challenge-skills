# Limitations

Stated plainly, because a translation skill that hides its edges is worse than one that
declares them.

## What the deterministic layer cannot guarantee

* **Meaning.** Placeholders guarantee that numbers, citations, references, formulas and
  URLs survive unchanged. They cannot guarantee that the sentence around them means the
  right thing. That is what the model step is for, and what the `partial` status and
  per-unit issue list are for.
* **Terminology for terms nobody locked.** `terms` proposes candidates and `lock` records
  them, but a term that never appears in the glossary is not enforced. Long tails of rare
  compounds are the expected gap.
* **Paragraph-level equivalence.** A unit is checked for presence, placeholders, glossary
  hits, length plausibility and duplicates. It is not checked for factual fidelity — no
  offline checker can do that without a second model or a human.
* **Placeholder order.** Word order differs between languages, so order changes are
  reported as low severity, not as failures. Only missing, duplicated or unknown tokens are
  errors.

## Input limits

* OCR is the slow path (~0.4 s per page at 200 DPI). A 240-page scanned document would
  exceed the 900-second budget; text-layer documents do not.
* Encrypted PDFs are reported as `password_required` and not attempted.
* Corrupt PDFs yield whatever pages the parser can recover; the rest is listed as
  unreadable.
* Nested tables (a table inside a cell), rotated table cells and multi-page tables with
  changed column counts are reconstructed on a best-effort basis and flagged when the
  geometry is ambiguous.
* Reading order is inferred from geometry. Posters, slides and heavily decorated pages with
  overlapping text boxes can defeat it; captions near full-width figures are the usual
  suspect.
* DOCX support reads `word/document.xml` only: headings, paragraphs, tables and inline
  text. Comments, footnotes, text boxes and equations inside DOCX are not extracted.

## What it deliberately does not do

* It does not call a model itself. The caller (an agent) supplies translations; the skill
  prepares prompts, checks answers and assembles the deliverable.
* It does not translate figures. Figure captions are translated as units; the image content
  is out of scope.
* It does not produce a PDF. Output is Markdown plus JSON; converting back to a typeset PDF
  is somebody else's job.
* It does not claim a score. The measured numbers in `04-benchmark.md` are coverage,
  verification recall and budget feasibility — not a quality grade.

## When to fall back

If `prepare` finds fewer units than the document obviously has (for example a 10-page paper
that yields 3 units), the parser lost the text layer: check `units.json` for
`text_layer: absent` pages, install `pymupdf` or `pdftotext`, and re-run. If the document is
a scan without OCR available, the honest answer is `status: partial` with the unreadable
pages listed — not a quietly shortened translation.
