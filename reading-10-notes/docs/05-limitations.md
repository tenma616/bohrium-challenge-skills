# Limitations

Honest list, in the order a reviewer is likely to hit them.

1. **Notes inherit the source's ambiguity.** The verifier checks that a claim is *in* the block; it cannot check that the claim is the best summary of the section. A faithful but shallow note scores well on anchors and poorly on usefulness, and nothing here can detect that automatically.
2. **OCR is the weak link.** With no text layer, pages go through RapidOCR at 200 DPI. Character-level errors (`S01Lo0` for `S01L00`) are real and they break exact quote matching, so OCR'd notes are marked `ocr_low_confidence` and the status becomes `partial` rather than pretending the text was read perfectly.
3. **Quotes are block-granular, not character-offset.** An anchor proves page and block; it does not prove the exact character range. Two adjacent sentences in the same block are indistinguishable to the checker.
4. **Merged table cells are empty strings.** A merged cell is emitted as `""` because the source PDF carries no duplicate text; consumers that need span geometry must read `cells[].bbox`.
5. **Cross-column captions can be mis-ordered.** A figure caption in the right column belonging to a figure in the left column is placed by geometry, not semantics; captions are attached by proximity and can occasionally sit one column late.
6. **Borderless tables and nested tables are out of scope.** `tables.detect_tables` needs drawn lines (≥3 drawings on a page) or a text lattice; a whitespace-only table is not reconstructed.
7. **Multi-line matrix and fraction layout is not reconstructed.** Superscripts/subscripts are recovered from font size and baseline offset, which handles `E = mc^2` and `α_i = β^2` but not stacked fractions or matrices.
8. **Scanned documents are slow.** OCR runs at roughly 0.4 s per rendered page; a 200-page scan would exceed the 900 s budget. The skill does not parallelise.
9. **DOCX support reads `word/document.xml` only.** Footnotes, comments, tracked changes and text boxes in a DOCX are not read.
10. **`pdftotext` fallback is implemented but not end-to-end verified here.** It is exercised in unit form (a synthetic `pdftotext` document is fed through layout and assembly); the real binary is absent from this environment.
11. **No cross-document synthesis.** Each run summarises one paper; comparing two papers is the caller's job (the knowledge table is designed to be mergeable, but no tool does it yet).
12. **Language.** Notes are generated in the requested language, but the verifier's template-phrase list is English/Chinese only; other languages lose that check (a low-severity gap, not a false pass on anchors).
