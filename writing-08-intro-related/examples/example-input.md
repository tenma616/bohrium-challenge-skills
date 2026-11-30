# Example input (illustrative, not a scored case)

case.json

```json
{"case_id": "example-001", "output_contract": {"fields": ["introduction", "related_work", "gap", "contributions"]}}
```

paper.json

```json
{"title": "Thermal drift compensation for low-cost GNSS receivers",
 "abstract": "Low-cost receivers drift with temperature. We propose a two-stage compensation...",
 "sections": [{"id": "s1", "title": "1 Introduction", "level": 1}],
 "figures": [{"id": "Figure 1", "caption": "Horizontal error before and after compensation."}],
 "limitations": ["Results in dense urban canyons remain unverified."]}
```

library.bib - any BibTeX export works; entries need at least title, year, authors.
