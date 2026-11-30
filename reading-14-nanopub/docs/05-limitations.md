# Limitations

Stated so a reviewer can check the boundary instead of discovering it.

1. **Semantic truth is not verified.** The pipeline proves that a quote exists, is verbatim, and
   supports a claim *lexically* (numbers grounded, subject/object present, hedge kept). It cannot
   prove the paper is right, nor that the relation direction matches the paper's intent when the
   sentence is ambiguous. `relation` is a controlled vocabulary choice made by the answering model;
   the verifier only checks that the value is in the vocabulary.
2. **Evidence is bound at paragraph granularity.** A claim's locator points at a unit (a merged
   paragraph) plus character offsets inside the whitespace-collapsed unit text, not at PDF glyph
   coordinates. Two claims quoting the same paragraph share the locator.
3. **Offsets address normalised text.** `char_start`/`char_end` index the collapsed text (runs of
   whitespace become one space). A reviewer comparing against the raw PDF stream will be off by the
   collapsed whitespace; the `quote` field is the authoritative check.
4. **OCR text is approximate.** Scanned pages are read with RapidOCR; character-level errors
   (`S01` → `S01Lo0`) propagate into quotes. Such pages are marked `text_layer: ocr` and
   low-confidence lines are listed as issues, but a quote from an OCR page is only as good as the
   OCR.
5. **Tables are reduced.** Cells become their own units with a table id; merged cells appear as
   empty strings (the PDF gives no better signal), and a table that spans pages is merged by
   matching header rows. Cell-level coordinates are not exported.
6. **Formulas are kept as text.** Superscripts/subscripts are preserved as `^{}`/`_{}`; no LaTeX
   conversion is attempted, and a formula inside a claim is quoted like any other text.
7. **Candidate selection can miss a claim.** A paragraph with no claim verb, no number and no
   connective is skipped. That keeps the request budget low but means a bare definitional sentence
   ("X is a Y.") may not be extracted unless its section context lifts the score.
8. **English and Chinese heuristics.** Claim verbs, hedges, and the "compound" markers are tuned for
   English and Chinese scientific prose; other languages fall back to the structural signals
   (numbers, relations) and will under-extract.
9. **DOCX support is minimal.** Only `word/document.xml` is read (paragraph styles, simple tables,
   headings); comments, tracked changes, footnotes and images are ignored.
10. **No cross-document synthesis.** Each material produces its own claims; the same finding in two
    papers is not reconciled. `nanopublications.document_hash` lets a caller group runs, but
    conflict detection runs per document.
11. **Request budget is a budget, not a target.** A long paper is chunked to `--max-chunks` (24);
    beyond that the tail is not extracted and `coverage` says so. Raise `--max-chars` to trade
    granularity for reach.
12. **pdftotext fallback is not exercised end-to-end here.** If PyMuPDF is missing, `extract_basic.py`
    parses `pdftotext -bbox-layout` output; it is unit-tested against a synthetic capture, but the
    workstation that produced this submission has PyMuPDF installed, so the true fallback path was
    not exercised on a real PDF.
13. **Nanopublication ids are local.** No signing, no registry, no Trusty URI validation. `RA…` is a
    shape-compatible string, not a verified identifier.
