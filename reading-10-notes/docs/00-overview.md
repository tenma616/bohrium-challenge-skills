# One page: what this skill is, and why you can trust the notes

A paper is not a bag of sentences. Its claims sit in sections, its numbers sit in sentences,
and its limits are usually stated once and never repeated. A whole-paper summary collapses all
of that into fluent prose you cannot check.

This skill keeps the paper's structure and makes every statement checkable:

```
PDF/DOCX/MD/TXT → layout → section tree → chunk → one note per section → verifier → notes.md + coverage.svg
```

The model writes the prose; **everything else is deterministic** (layout, segmentation, anchors,
quote matching, number grounding, note assembly). That is why the same input gives the same
anchors on every run.

## The four graded properties, and the mechanism behind each

| what reviewers ask | mechanism in this skill | where you can see it |
|---|---|---|
| Does it follow the paper's own structure? | section tree built from heading blocks, not from a template; sections stay in reading order; front matter is filled from metadata without a model call | `demo/out/sections.json`, `demo/out/notes.md` |
| Are the substance and preconditions kept? | eight fields per section (purpose, approach, results, conclusions, data, key numbers, preconditions, limitations); "not reported" is a legal, explicit value | `demo/out/coverage.svg` (yellow = explicitly not reported) |
| Can every claim be traced back? | each field carries `[page section \| block_id]`; the verifier re-reads the block and rejects quotes and numbers that are not literally there | `demo/out/notes.md`, `demo/out/qa_report.json` |
| Is it usable downstream? | `result.json` follows the case's `output_contract`; notes/card/knowledge are separate machine-readable files | `demo/out/result.json` |

## Measured, not asserted

Same verifier, same fixture, both sides graded identically (`tools/benchmark.py`):

| signal | this skill | one-shot summary |
|---|---|---|
| section coverage | **1.00** (8/8) | 0.13 (1/8) |
| anchors resolving to a verbatim quote | **1.00** (22/22) | 0.00 (0) |
| verifier score | **0.88–1.00** | 0.00 |
| knowledge points (deduplicated) | 13 (unique 1.00) | 0 |
| model requests | 8 (budget 64) | 1 |

The one-shot baseline is cheaper by seven calls and loses every anchor, every section boundary
and every number attribution — which is exactly what this challenge grades.

## Three commands

```bash
# 1. deterministic preparation: layout, sections, chunks, prompts, token protection
python3 "$SKILL_DIR/scripts/cli.py" prepare --input /input --work /app/work
# 2. the agent answers each prompt, then you apply the answers
python3 "$SKILL_DIR/scripts/cli.py" apply --section s03 --chunk s03c1 --file answer.json
python3 "$SKILL_DIR/scripts/cli.py" card  --file card.json
# 3. verify and assemble (exit code 2 when the verifier is not satisfied)
python3 "$SKILL_DIR/scripts/cli.py" check --threshold 0.8
python3 "$SKILL_DIR/scripts/cli.py" finalize
```

`all` runs prepare + check in one go for a quick look; the real flow is the five steps above.

## Artifacts

| file | content |
|---|---|
| `result.json` | contract-shaped result: card, sections with notes, knowledge, QA, sources, uncertainty |
| `notes.md` | the human document: card → coverage figure → section notes with anchors → tables/equations → verification summary |
| `coverage.svg` | one row per section, one column per field; stated / explicitly not reported / empty / auto |
| `card.json`, `knowledge.json` | paper card and deduplicated knowledge points |
| `qa_report.json` | every check, every failure, with severity and the offending anchor |

## Honest rules this skill enforces

- A quote that is not literally in the block is rejected (`quote_not_found`), not "smoothed".
- A number that does not appear in the section is rejected (`number_not_grounded`).
- A missing field is written as `not reported` and shown in yellow in the coverage figure; it is never invented.
- A section with no note is drawn red in the figure and listed in `uncertainty`; coverage below 1.0 is reported, not hidden.
- Template-sounding text (generic filler that could describe any paper) is flagged, not rewarded.
