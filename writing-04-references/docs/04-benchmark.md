# A/B on the same inputs (fixtures/)

Both sides read `fixtures/manuscript.md` and `fixtures/library.bib` and are scored by the same
`verify.py`. The baseline is a careful one-pass agent: one citation per claim paragraph, list
numbered by first mention, library left exactly as exported.

| measured | this skill | single-shot baseline |
|---|---|---|
| claim sentences whose citation supports them | 3/8 | 1/8 |
| claim sentences whose citation only weakly supports them | 3 | 3 |
| citations dropped at a paragraph end instead of the claim clause | 0 | 3 |
| reference-list entries (library holds 13 records) | 8 | 3 |
| duplicate entries in the list | 0 | 1 |
| duplicate records merged | 3 | 0 |
| pairs deliberately kept apart | 1 | 0 |
| seconds | 0.01 | 0.00 |
| model requests | 0 | 1 |

Reproduce: `python tools/benchmark.py --input fixtures --out demo/ab`.

Caveats: support scoring is deliberately strict (title/venue term overlap), so "3/8 supported"
means three claim sentences cite a work whose title clearly matches; five more are cited but only
weakly supported, and the report says so rather than inflating the number. The structural rows
(paragraph-end placements, merges, refusals, duplicate entries) are the ones the fixture is designed
to test.
