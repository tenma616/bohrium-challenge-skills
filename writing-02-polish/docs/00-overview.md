# One page: what this skill does and how to decide

## The problem

Academic polishing fails in three predictable ways:

1. **It rewrites instead of editing.** A paragraph comes back fluent, shorter,
   and no longer the author's: a hedge became a claim, "may contribute" became
   "drives", one citation disappeared.
2. **It cannot be checked.** The reviewer sees a new paragraph and has no way to
   tell which sentence was wrong, what changed, or whether the data moved.
3. **It drifts.** "Cell death" becomes "apoptosis", then "programmed cell death",
   then "PCD" in the same manuscript.

This skill is built around the opposite contract: **minimum edit, maximum
traceability**. Every changed sentence is a ledger row with original, revised,
type and reason; everything that must not move is checked by a script.

## Four questions this skill answers

中文对照：改得对 / 说得像 / 没改坏 / 讲得清。

| Question | Mechanism in this skill |
|---|---|
| **改得对** (did we fix the real error?) | Sentence-level edit taxonomy (`docs/02-taxonomy.md`): each edit must name the defect it removes. No edit without a defect; a fluent paraphrase is not a fix. |
| **说得像** (does it read like the target genre?) | Genre rule files (`rules/style-*.md`) for journal / thesis / grant / response / English abstract; one term table for the whole text. |
| **没改坏** (did meaning survive?) | Six immutables in `SKILL.md` (numbers, units, citations, cross-references, hedges, structure) plus `scripts/check_preserved.py`, which fails the run when any of them move. |
| **讲得清** (can a third party judge each edit?) | `changes.jsonl`: original → revised, type, one-sentence reason, risk, `needs_human`. The reviewer can accept or reject each row independently. |

## Where to start

1. `docs/01-method.md` — the procedure, step by step.
2. `docs/02-taxonomy.md` — what counts as an edit, and what does not.
3. `docs/03-output-contract.md` — the four output files.
4. `rules/style-<genre>.md` — the register you are polishing toward.
5. `examples/example-output/` — one paragraph, end to end, including the
   checker's JSON.

## The one rule to remember

If you cannot state the defect in one sentence, you are not editing — you are
rewriting. Do not do it.
