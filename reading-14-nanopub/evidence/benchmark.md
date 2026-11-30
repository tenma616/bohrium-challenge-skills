# A/B benchmark — nanopub-claims

Baseline = one model pass over the whole document, each paragraph returned as one
"claim" with the paragraph as evidence, no locator, no verification, no export.

## paper.pdf (2 pages)

| metric | skill | baseline (single pass) |
|---|---|---|
| claims | 19 | 16 |
| atomicity rate | 0.947 | 0.812 |
| evidence verbatim rate | 1.0 | 0.0 |
| locator completeness | 1.0 | 0.0 |
| machine-readable export | True | False |
| RDF quads | 912 | 0 |
| model requests | 2 | 1 |
| runtime (s) | 4.93 | n/a |

