---
name: academic-polish-minimal
description: Polish academic prose with minimal, auditable sentence-level edits — fix grammar, collocation, punctuation, terminology and register while preserving numbers, units, citations, figure/table references and hedging strength; returns the polished text, a per-change ledger (original, revised, type, reason) and a machine-run preservation check. Use when a task hands you a manuscript, abstract, grant text, response to reviewers, or a Chinese-to-English academic draft and asks for language polishing, copy-editing, terminology consistency or style alignment without changing the author's claims.
---

# Academic polish, minimal and auditable

**At a glance** — this skill edits *sentences*, not paragraphs. Every change is
tagged, justified, and reversible, and a stdlib checker proves that numbers,
units, citations, figure/table pointers and hedging strength survived the edit.
The deliverable is three files plus a JSON record: `polished.md`,
`changes.jsonl`, `report.md`, `result.json`. Start with
`docs/00-overview.md`, then read `docs/01-method.md` before editing anything.

A polish that cannot be audited is a rewrite. This skill refuses the rewrite.

## When to use

- "润色 / polish / copy-edit / 语言润色 / 学术润色 / 语法修改" on an academic draft.
- Aligning one manuscript to a target register: journal article, thesis chapter,
  grant application, response to reviewers, English abstract.
- Enforcing one term per concept across a long text, or fixing Chinglish and
  literal translation in a Chinese-to-English draft.
- Reviewing someone else's polish: the ledger shows what was changed and why.

## When not to use

- The task asks for content generation, translation of new material, or a
  literature review. Say so instead of polishing.
- The source is a PDF/scan to be extracted first. Extract, then polish.
- The author explicitly wants a full rewrite. That is a different job; this
  skill will produce a minimal edit and say the request exceeds its contract.

## Inputs

| Input | Where | Required |
|---|---|---|
| Manuscript | `/input/case.json` → `materials`, or the file named in `task.md` | yes |
| Task brief | `/input/task.md` | yes |
| Target genre / audience | task brief, or infer from venue and state the inference | recommended |
| Term table | `/input/terms.csv` if present, else `rules/term-table.csv` as a starting point | optional |
| Style rules | `rules/style-<genre>.md` | optional |

Read the actual files. Do not infer the manuscript's content from its filename.

## Outputs

Write to `/app/output` (and mirror the skill-visible ones under `/app/submission`
only when the platform asks for it):

| File | Content |
|---|---|
| `polished.md` | The complete polished text, same structure (headings, lists, equations, tables) as the input. Every sentence either unchanged or replaced by exactly one edited sentence. |
| `changes.jsonl` | One JSON object per edit, in reading order. Fields in `docs/03-output-contract.md`. |
| `report.md` | Direction chosen, term table actually used, counts by edit type, unresolved items, preservation-check result, and limits. |
| `result.json` | `case_id`, `status`, `outputs`, `sources`, `uncertainty`, `changes_count` — contract in `docs/03-output-contract.md`. |

## Procedure

1. **Read and classify.** Load the manuscript and the brief; record genre,
   audience, venue, and the brief's explicit do/don't list. If the genre is
   ambiguous, pick the closest rule file and write the choice into `report.md`.
2. **Segment, do not restructure.** Split into sentences with their offsets.
   Headings, list items, equations, table rows and reference entries are
   *protected units*: never merged, split, reordered or deleted.
3. **Build the term table.** Scan for repeated concepts, abbreviations, and
   Chinese/English variants. One concept gets one surface form; record the
   decision (`rules/term-table.csv` shows the schema).
4. **Decide per sentence, with a default of no edit.** Apply the taxonomy in
   `docs/02-taxonomy.md`. If a sentence is grammatical and consistent, leave it
   byte-identical — an unchanged sentence is a valid, valuable outcome.
5. **Apply minimal edits.** Change the smallest span that fixes the problem.
   Never reorder clauses across sentences, never add claims, never strengthen or
   weaken a hedge, never touch a number, unit, citation, or figure/table number.
6. **Emit the ledger.** For each edited sentence write original, revised, type,
   one-sentence reason, and risk. If the reason cannot be stated in one sentence,
   the edit is probably too large: shrink it.
7. **Verify mechanically.** Run:

   ```bash
   python3 "$SKILL_DIR/scripts/check_preserved.py" \
     --original /input/manuscript.md --polished /app/output/polished.md \
     --ledger /app/output/changes.jsonl --json /app/output/preservation.json
   ```

   Exit 0 means numbers, citations, figures/tables, hedges and abbreviations are
   preserved and every changed sentence is in the ledger. Exit 1 names the
   violation: revert that edit (or fix the ledger) and re-run. Never ship a
   failing check silently; if it cannot pass, report the sentence in
   `uncertainty` and mark `status: partial`.

## Hard rules (never violate)

1. **Numbers and units are immutable.** `12.5 mg/kg`, `p = 0.03`, `3.2-fold`,
   `37 °C`, `n = 48` — not reordered, not rounded, not unit-converted.
2. **Citations and cross-references are immutable.** `[12]`, `[3–5]`,
   `(Zhang et al., 2021)`, `Fig. 2`, `Table 3`, `图 2`, `表 3`, `Eq. (4)`.
3. **Hedging strength is immutable.** `may` ≠ `will`; `suggests` ≠ `proves`;
   `可能` ≠ `将会`; `提示` ≠ `证明`. The checker compares hedge counts, but the
   real rule is semantic: keep the author's confidence level.
4. **No new content.** No added examples, no invented citations, no "improved"
   data, no conclusions the author did not draw.
5. **Structure is immutable.** Same headings, same paragraph count, same order.
6. **Uncertain edits are flagged, not guessed.** Put `needs_human: true` and a
   short question in `uncertainty`.

## Style and register

Genre rule files: `rules/style-journal.md`, `rules/style-thesis.md`,
`rules/style-grant.md`, `rules/style-response.md`, `rules/style-english-abstract.md`.
They encode what changes between genres (person, tense, nominalisation,
sentence length, claim strength) and what never changes.

## Failure handling

| Situation | Action |
|---|---|
| Manuscript longer than the budget | Polish the requested sections first, save a partial `polished.md` with a `<!-- partial: sections 1–3 -->` marker, list the rest in `uncertainty`. |
| Encoding garbage / mixed CJK+Latin breaks | Fix only unambiguous characters; list the rest. Never "clean" by deleting text. |
| Term table conflicts with the text | Follow the brief, else the term table; log the conflict in `report.md`. |
| Checker fails and cannot be satisfied | Revert the offending edits; if still failing, `status: partial` plus the exact violation. |
| No brief and no genre signal | Default to `style-journal.md`, state the assumption, keep edits conservative. |

## Minimal example

`examples/example-input.md` → `examples/example-output/` shows one paragraph
polished end to end, with its ledger and the checker's JSON. It is marked as an
example and is not a formal test result.

## Limits

- This skill does not verify scientific correctness, only language and
  preservation. A grammatical sentence can still be wrong.
- Domain terminology outside the supplied table is accepted as the author wrote
  it; the skill does not invent standard names.
- Very long documents are processed section by section; the ledger is the source
  of truth for what changed.
- The checker is conservative: it flags a changed hedge count even when the edit
  is defensible, so a human decision may be needed.
