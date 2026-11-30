# Approach

The pipeline is deterministic until the moment prose is needed, and deterministic again afterwards.

```
input/            case.json, task.md, paper.{pdf,docx,md,txt}
  │
  ├─ readers.read_document        extract → ocr (only if no text layer) → tables → layout → structure → formulas
  ├─ sections.build_sections      heading tree from the paper itself, level normalisation, chunking
  ├─ prompts.build_section_prompt one prompt per chunk (schema + rules + source lines + anchors)
  ├─ apply.apply_section_answer   parse JSON, validate ids, normalise fields
  ├─ knowledge.merge_items        dedupe knowledge points across sections
  ├─ verify.run                   anchors, numbers, specificity, template phrases, coverage → score
  └─ finalize.build_result        result.json, notes.md, card.json, knowledge.json, qa_report.json
```

## 1. Layout before language

Everything that decides *where* a sentence lives is solved without a model:

- `layout.detect_furniture` removes running heads, page numbers and repeated footers, but keeps a page-1 title that was mistaken for a running head (`layout` title rescue).
- `layout._occupancy_profile` / `_choose_gutters` find column gutters as low-occupancy vertical strips (≤22% of the peak), not zero-occupancy ones: a full-width heading spanning both columns would otherwise hide the gutter.
- `layout.fragment_page` splits a page into bands separated by full-width blocks and orders `(band, column, y)`. The band index is computed by counting band starts above each fragment centre, so a heading that vertically overlaps a band is still placed in the band *below* the band, not dropped. This was a real bug: `3 Results` at y≈96 was swallowed by the title band ending at y≈103.
- `sections._normalise_levels` maps raw font-ratio levels to the ranks that actually occur (a one-heading-size paper yields all level 1), so the section tree mirrors the paper instead of an assumed hierarchy.

## 2. Sections, not a template

`build_sections` walks the heading nodes and keeps the paper's own numbering and titles. `_merge_micro` folds fragments shorter than 80 tokens into their parent, except for `References`, `Bibliography`, `Appendix` and `Supplementary`, which are kept as their own sections. When a reader produces no structure tree (Markdown, DOCX, text), `_heading_nodes` rebuilds sections from heading blocks so the behaviour is identical across formats.

Chunks keep the source lines verbatim, each prefixed with `[p<page> <block_id>]`. The model is asked for JSON only, and every evidence quote must be copied from those lines — which is what makes anchors checkable.

## 3. Verification is the product

`verify.py` is not a lint pass; it is the thing being graded:

| check | rejects |
|---|---|
| `check_anchor` | quote not a normalised substring of the cited block, block unknown, wrong page |
| `check_numbers` | number in the note that does not occur in the section's source text |
| `check_specificity` | notes whose content words are <45% present in the section (template prose) |
| `check_template_phrases` | ≥3 boilerplate phrases in a <400 character note |
| coverage | section without a note |

`score = 1 - penalty / (3 × sections)` with `high=3, medium=1, low=0.4`, multiplied by `0.6 + 0.4 × coverage` when coverage is incomplete. `cli check` exits `2` below `0.8`, so an automated caller cannot publish unverified notes by accident.

## 4. Honesty

`status` is `ok` only when QA passes; otherwise `partial`, with the reasons in `uncertainty` (uncovered sections, OCR, encrypted PDF, low confidence). A page with no text layer and no OCR backend is reported as unreadable rather than summarised from guesswork. Numbers that the model cannot find are marked `not reported` instead of filled in.
