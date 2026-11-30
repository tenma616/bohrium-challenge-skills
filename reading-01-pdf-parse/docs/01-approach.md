# Method: how this skill reads a PDF

The goal is not "text out of a PDF" but *ordered, structured, checkable* text.
Four properties drive every design decision: completeness, reading order,
structure, and traceability.

## Pipeline

```
probe    -> find PDFs in /input, read case.json, detect the output contract
extract  -> pages > blocks > lines > spans (pymupdf; pdftotext fallback)
ocr      -> only pages whose text layer is absent or too thin
tables   -> lattice/line grid -> rows, cells, merged-cell grid
layout   -> furniture removal -> column gutters -> band ordering -> roles
formulas -> block-level visual rows -> sup/sub spans -> equation numbers
assemble -> document.md + blocks.jsonl + result.json, every unit anchored
audit    -> independent re-verification of the above
```

OCR runs *before* layout, so OCR blocks are laid out by the same column and
band logic as native text. That single ordering choice is what keeps a scanned
two-column page from being flattened into `L00 R00 L01 R01 ...`.

## Reading order: occupancy profiles, not whitespace counting

A column gutter is found from an x-occupancy profile: for every x-bin count the
vertical ink coverage of text blocks. A bin is gutter-like when its occupancy is
below `max(1, 0.22 * peak)` and it is at least 8 pt wide and away from the page
edges. Using a *low* threshold instead of zero matters: a full-width section
heading crosses the gutter and would otherwise erase it, and the page would be
misclassified as single-column.

Full-width blocks (width >= 62% of the page) act as band separators. Bands are
emitted in top-to-bottom order, and a separator band always precedes the content
below it, which is what puts a spanning heading before both columns.

## Tables

`page.find_tables()` gives the cell grid with spans; merged cells are kept as
empty strings rather than being filled by guessing. Pages with fewer than three
vector drawings are skipped, which avoids the pathological cost of table
detection on 240-page text-only documents. Tables continuing across pages are
merged when the header row and column count match; the repeated header is
dropped and the table is flagged `continued`.

## Formulas and special characters

Superscript and subscript spans are detected per *block*, not per line: a
`2` in `mc^2` sits above the baseline and is often a separate span, and line-wise
processing would emit it as its own paragraph. Visual rows group spans whose
y-centres differ by less than `0.7 * main_size`, then classify spans by size
(<= 0.88 * main) and baseline offset (> 1 pt). Output keeps `^{...}` / `_{...}`
braces so the notation survives plain-text transport, and Greek letters are
preserved verbatim. The `latex_hint` field is explicitly labelled
`derived_not_verified`.

## Traceability

Every emitted unit carries `[p<page> <block_id>]`. `blocks.jsonl` holds the same
block ids with page, bbox, role, section path, order and a `text_sha256`. That
makes each sentence falsifiable: a reader can jump to the page and block, and a
checker can confirm the text really occurs on that page.

## Self-check instead of self-report

`selfcheck.py` re-derives four facts from the artefacts: every block's text is
findable on its source page, every markdown anchor resolves, reading order is
monotonic in the emitted order, and every table cell can be traced to a page.
It writes a score; when a check fails the score drops and the reason is
recorded, so a partial result is visible rather than silent.
