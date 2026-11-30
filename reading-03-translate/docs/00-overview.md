# One page: what this skill is, and why you can trust the translation

A translated paper is only usable if the numbers survived, the terminology did not drift, and a
reader can get back to the source. A plain model translation gives you fluent Chinese and no way
to check any of the three.

This skill makes the checkable part **structural** instead of stylistic:

```
PDF/DOCX/MD → layout → units (page + block anchors) → mask numbers/citations/formulas
→ glossary lock → chunked translation (the model writes prose) → restore → verify → document.md
```

The model only writes the sentences. Layout, unit boundaries, masking, restoration, term locking
and every check are deterministic Python, so the same source produces the same anchors and the
same protected spans on every run.

## The four graded properties, and the mechanism behind each

| what reviewers ask | mechanism in this skill | where you can see it |
|---|---|---|
| Is terminology stable across title/abstract/body/captions? | terms are extracted as candidates, **locked** with a single target, and injected into every prompt that mentions them; the verifier re-reads each translated unit and flags drift | `demo/out/glossary.svg`, `demo/out/glossary.json` |
| Are all paragraphs delivered — no gaps, no duplicates, right order? | units are rebuilt from the layout (cross-page continuation merged), numbered `u0001…`, and drawn one segment per unit; a missing unit is a red gap, not a silent omission | `demo/out/units.svg`, `demo/out/units.json` |
| Are relations, negation, numbers and citations preserved? | numbers, units, citations, figure references and formulas are replaced by `⟦K3⟧` placeholders before translation and restored afterwards; each placeholder must appear exactly once, and the number/citation multisets are compared against the source | `demo/out/qa_report.json`, `demo/ab/benchmark.json` |
| Can each paragraph be traced back and the translation defended? | every unit ends with `[page unit_id | source_block_ids]`; the glossary records where each term was locked | `demo/out/document.md` |

## Measured, not asserted

| signal | this skill | plain model translation |
|---|---|---|
| units delivered with an anchor | **9/9 (1.00)** | 0 anchors |
| protected spans restored exactly once | **22/22 (1.00)** | no notion of a protected span |
| planted defects caught (rounded number, dropped citation, dropped figure ref, term swap, dropped placeholder) | **5/5 (recall 1.00)** | 0/5 |
| model requests | 4 (2 chunks, one retry each), budget 64 | 1 |

The plain translation is cheaper by a few calls and gives you no way to know whether `4.7 m`
became `4.2 m`. The benchmark in `demo/ab/` re-runs both sides with the same checker.

## Three commands

```bash
# 1. deterministic preparation: units, masking, glossary candidates, chunk prompts
python3 "$SKILL_DIR/scripts/cli.py" prepare --input /input --work /app/work
# 2. the agent translates each prompt; you apply the answers and lock terms
python3 "$SKILL_DIR/scripts/cli.py" apply --chunk c001 --file answer.json
python3 "$SKILL_DIR/scripts/cli.py" lock --file glossary_decision.json
# 3. verify and assemble (exit code 2 when the checker is not satisfied)
python3 "$SKILL_DIR/scripts/cli.py" check --threshold 0.8
python3 "$SKILL_DIR/scripts/cli.py" finalize
```

## Artifacts

| file | content |
|---|---|
| `result.json` | contract-shaped result: translation records, glossary, QA, sources, uncertainty |
| `document.md` | the reading document: coverage strip → glossary figure → translated units with anchors |
| `units.svg` | one track per page, one segment per unit, sized by source tokens; gaps are undelivered units |
| `glossary.svg` | every locked term, its target, where it appears, and whether it held |
| `units.json`, `glossary.json`, `qa_report.json` | machine-readable units, terms and every check with severity |

## Honest rules this skill enforces

- A placeholder that is missing, duplicated or unknown is an error (`token_missing`, `token_duplicated`), not a warning.
- A number that exists once in the source but zero times in the translation is flagged (`number_not_grounded`).
- A term whose locked target is absent from a unit that mentions the source term is flagged (`glossary_violation`).
- A unit the pipeline did not deliver is drawn as a red gap and listed in `uncertainty`; the document says `UNTRANSLATED` rather than inventing text.
- Scanned or low-confidence OCR sources are labelled as such; the translation is still produced but marked partial.
