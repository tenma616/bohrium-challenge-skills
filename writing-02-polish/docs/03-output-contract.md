# Output contract

Four files under `/app/output`. All UTF-8. No binary artifacts are required.

## 1. `polished.md`

The complete text with the same structure as the input: headings, paragraph
order, lists, equations, tables, reference list. Protected units byte-identical.
An edited sentence is replaced by exactly one revised sentence at the same place.

If the brief limits scope, mark unscoped parts with an HTML comment:

```
<!-- partial: polished sections Introduction and Methods; Results/ Discussion unchanged -->
```

## 2. `changes.jsonl`

One JSON object per line, reading order, no trailing commas.

```json
{"id":"c001","section":"Abstract","paragraph":1,"sentence":2,
 "original":"The results suggests that the treatment may reduces inflammation.",
 "revised":"The results suggest that the treatment may reduce inflammation.",
 "type":"grammar","reason":"subject-verb agreement: plural subject 'results'; 'may' takes the base form 'reduce'",
 "risk":"low","needs_human":false,
 "protected_tokens_touched":[]}
```

| Field | Type | Rule |
|---|---|---|
| `id` | string | `cNNN`, unique, reading order |
| `section` | string | heading text or `"(untitled)"` |
| `paragraph` | int | 1-based within section |
| `sentence` | int | 1-based within paragraph |
| `original` | string | exact substring of the input (whitespace-normalised comparison is allowed) |
| `revised` | string | exact substring of `polished.md` |
| `type` | string | one of the taxonomy values |
| `reason` | string | one sentence naming the defect |
| `risk` | `low`/`medium`/`high` | high = a reader might disagree with the edit |
| `needs_human` | bool | true when a person must confirm before the edit stands |
| `protected_tokens_touched` | array | must be `[]`; a non-empty array means the edit is invalid |

## 3. `report.md`

Free-form Markdown, but must contain these headings:

```
## Scope            — genre, audience, sections covered, assumptions
## Term table       — the table actually applied (or "none supplied")
## Edits            — counts by type, unchanged-sentence ratio
## Needs human      — every needs_human item with its question
## Preservation     — the checker command and its verdict (verbatim)
## Limits           — what this pass did not do
```

## 4. `result.json`

Machine-readable summary; include every field the case's `output_contract`
requires, plus:

```json
{
  "case_id": "…",
  "skill": "academic-polish-minimal",
  "status": "ok",
  "outputs": {
    "polished": "polished.md",
    "changes": "changes.jsonl",
    "report": "report.md",
    "preservation": "preservation.json"
  },
  "sources": ["manuscript.md", "task.md", "terms.csv"],
  "uncertainty": [],
  "changes_count": 12,
  "unchanged_ratio": 0.71,
  "preservation_ok": true
}
```

`status` is `ok` only when the checker exits 0 and no `needs_human` item changes
the meaning of a claim; otherwise `partial`, with the reason in `uncertainty`.

## 5. `preservation.json` (checker output)

Written by `scripts/check_preserved.py`; see its `--json` output. Keep it even
when the run fails — it is the evidence a reviewer needs.
