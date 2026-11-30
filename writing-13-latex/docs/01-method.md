# Method

## Pipeline

1. **probe** — find the project root, the main file, the contract shape, and whether a TeX engine exists.
2. **load** — read every `.tex`/`.ltx` as text, keep offsets so every finding can name a line; collect
   `.bib`, `.cls`, `.sty` and image metadata.
3. **scan** — per file: strip comments (offsets preserved), balance braces with an opener stack,
   count math delimiters, walk `\begin`/`\end` with a stack, parse tables and column specs, collect
   labels, refs, cites, packages, includes, graphics, newcommands.
4. **diagnose** — 13 rule families. Findings carry `kind`, `severity`, `file`, `line`, `message`,
   `detail`, `fixable`, `rule`; `summary` carries counts, per-kind tallies, `static_score`, `passed`.
5. **plan fixes** — only edits whose correctness follows from the text: insert a package the document
   already uses, move `cleveref` behind `hyperref`, expand `\bf`→`\bfseries`, rename a duplicate
   label (the later definition loses), close an environment the scanner proved unclosed, close a
   single unmatched brace immediately before `\end{document}`.
6. **refuse** — everything else is listed with a reason, because guessing changes meaning.
7. **apply** — copy the project to `work/fixed`, write the changed files, emit `changes.json` with
   `reason`, before/after, `reversible: true`, and one unified-diff hunk per edit.
8. **re-diagnose** — measure the delta, not the claim: `high_before` → `high_after`.
9. **build** — if an engine exists, run the rounds and parse the log; otherwise record the commands
   and mark `compile_not_verified`.
10. **export** — result.json (with `rubric_evidence` and `verification`), report.md, self_report.md,
    diff.patch, evidence_index.md, four SVGs, and `src/` for the reviewer.

## Why the checker is split from the fixer

A checker may be wrong in a harmless direction (an extra finding); a fixer that is wrong changes the
author's mathematics. The split lets the tool report broadly and edit narrowly, and it makes the
refusal list a first-class output instead of a silent gap.

## Refusal policy

| Defect | Why the tool refuses | What it tells the author |
|---|---|---|
| unclosed `$` | the missing delimiter could belong at either end | which line, and that only the author knows which side is math |
| undefined `\ref` | the target may be a figure that was never made | the key and every place it is used |
| undefined `\cite` | a stub would compile and be wrong | the key, plus unused bib entries for context |
| missing image | a placeholder compiles but lies | the path that was looked for |
| `&` count mismatch | could be a missing column or a typo | row, expected columns, found cells |
| env mismatch | the `\begin` or the `\end` may be the wrong one | both lines and which pair disagrees |
| natbib + biblatex | changes every citation in the paper | both package lines |

## Determinism

No model, no network, no clock-dependent output: the same sources produce the same findings, the same
edits and the same SVGs.
