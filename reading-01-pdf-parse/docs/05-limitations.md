# Limits and known failure modes

Written to be read before trusting the output.

## Reading the output

* **Merged cells are `""`.** The grid records that a cell is covered, it does not
  repeat the spanning value. Downstream code that expects filled cells must
  forward-fill deliberately.
* **Anchors point at blocks, not sentences.** `[p3 p0003_b007#f1]` identifies the
  paragraph fragment on page 3; it is not a character offset.
* **`latex_hint` is derived, not verified.** It is a best-effort string from
  span geometry and glyph names. Do not present it as the paper's own LaTeX.

## Reading order

* Correct for the column counts tested (1–3 columns, mixed CJK/Latin, spanning
  headings, 240 pages).
* Unreliable when a page mixes a full-width figure with side captions at the same
  height: the figure becomes a band separator and the caption may be ordered
  before it.
* Rotated pages are read in their displayed orientation; a page with 90° rotation
  and a rotated text block inside it is not handled specially.

## Tables

* Borderless tables (whitespace-aligned columns only) rely on the drawing-based
  grid and on `find_tables` heuristics; cell assignment can drift by one column
  for tables with vertical rules only on alternate columns.
* Nested tables are flattened into the outer grid.
* Cross-page merge requires an identical header row and column count; a table
  that changes column count mid-way is kept as two tables, both flagged.

## Formulas

* Recovers sup/sub and equation numbers; does **not** convert to real LaTeX.
* Matrices, fractions, radicals and big operators are emitted as flat text with
  `^{}`/`_{}` marks where geometry allows; multi-line equations inside a single
  block may be joined by spaces.
* A block is classified as a formula only when it has scripts, a math font,
  several Greek letters plus operators, or two operators with `=`; a plain
  sentence containing "=" is not treated as a formula, which is why some inline
  math stays as text.

## OCR

* RapidOCR on CPU: ~0.4 s/page at 200 DPI for dense text; a 240-page scan would
  exceed the 900 s budget, so treat large scans as `partial` (the pipeline
  degrades page by page and reports which pages were not read).
* Character-level confusions are reported via `text_layer="ocr_low_confidence"`
  and `ocr_low_confidence` issues, but the text is still emitted — check the
  issue list rather than assuming clean OCR.
* Handwriting, mathematical notation and rotated scans are out of scope.

## Environment

* Primary engine: pymupdf. The `pdftotext -bbox-layout` fallback produces the same
  document model and passes selfcheck on a simulated document, but it has not
  been exercised end-to-end on a real machine without pymupdf; table detection
  degrades to text-only there.
* If neither pymupdf nor pdftotext exists, the result is `status="failed"` with an
  explicit `no_pdf_engine` issue — it does not silently return empty text.

## What is intentionally absent

* No pre-computed answers, no cached outputs, no network calls at run time.
* No attempt to guess a contract field that is not in the document: the field is
  left empty and named in `uncertainty`.
