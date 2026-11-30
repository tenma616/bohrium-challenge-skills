# Limitations

1. Grouping is keyword-driven; a paper whose title carries no group vocabulary lands in `other`.
2. Dimension extraction is regex-based.  It finds settings, methods, data and metrics that are
   written in the abstract in familiar phrasing; it misses prose that describes them obliquely.
3. Gap derivation covers four signals; a gap that needs reading the full text (for example an
   untested interaction between two settings) is not found.
4. Contribution mapping uses token overlap; a contribution whose wording differs from its
   figure caption may be labelled `section_only` even though the figure exists.
5. The comparison sentences are generated from the matrix.  They are accurate about the matrix,
   not a substitute for a human reading of the two papers.
6. Reference formatting follows GB/T 7714-2015 and APA 7 as implemented in `library`/`styles`;
   unusual types (patents, software, preprints with no venue) are approximated and flagged.
7. Pages, volumes and DOIs are copied, never looked up: metadata that is wrong in the export
   stays wrong, and `checks` reports it rather than fixing it.
8. No network access, by design: DOI resolution and metadata enrichment are out of scope.
9. The paper input is assumed to carry an abstract, section headings and captions.  A PDF
   without a text layer is not parsed here - convert it first.
10. English and Chinese inputs are both supported, but the generated prose follows the paper's
    own language; mixed-language libraries are rendered in one style only.
