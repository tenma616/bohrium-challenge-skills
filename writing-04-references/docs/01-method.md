# How the pipeline works

1. **Parse the manuscript** into blocks (heading / paragraph / list item / table row / footnote /
   bibliography). Paragraphs are grouped from consecutive non-empty lines, so a sentence is never
   cut at a hard line break. Each block keeps its char range; each sentence keeps its char range
   inside the block.
2. **Find the markers** — numeric `[1,3-5]`, superscript `^(1)`, author–date `(Smith, 2020)` /
   `（张三，2021）`, key `[@rid]`, footnote `[^1]`. Markers inside the bibliography block are not
   citations and are never renumbered.
3. **Load the library** — BibTeX (recursive, brace-aware), RIS, CSL-JSON, or a GB/T 7714 plain-text
   list. Every record gets a normalised DOI, title, author list, year, container, pages.
4. **Decide identity** — union-find over four rules, in order:
   - D1: same DOI.
   - D2: preprint ↔ published version (title ≥ 0.80 similar, shared author, ≤ 2 years apart).
   - D3: same title (Jaccard ≥ 0.90 English; character-bigram ≥ 0.88 Chinese) with a matching
     author and ≤ 1 year gap.
   - D4: bilingual titles for the same paper (shared author, same year, same volume/issue or pages).
   Pairs that are close but blocked (different DOI, author mismatch, year gap) are recorded as
   **refusals**, with the reason. Same-author-different-paper pairs are always refused.
5. **Resolve the delivered list** — every entry in the manuscript's own list is mapped to a work by
   DOI or title overlap (never by position), so the old numbers can be trusted.
6. **Plan the numbering** — works in order of first mention; works that exist in the library but are
   never cited stay out of the list and are reported in `uncited`.
7. **Place the missing citations** — for a claim sentence with no citation, candidate works are
   scored by IDF cosine over title/venue, plus acronym and year hits; the offset is the end of the
   clause that needs support (not the end of the paragraph).
8. **Rewrite** — markers replaced, reference block rebuilt from the same works, protected spans
   (Fig./Table references, DOIs, URLs) compared before and after.
9. **Check** — numbering contiguity, list↔marker agreement, duplicate entries, protected spans,
   required fields, merge evidence, per-sentence support. Score = 1 − penalty / (3 × checks).

Everything except step 7's candidate ranking is deterministic; the skill can run with **zero model
requests** (that is what the demo and the A/B both do).
