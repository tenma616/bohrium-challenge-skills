# LaTeX build & fixer — one page

**What it is.** A deterministic checker, repairer and (when an engine exists) builder for a LaTeX
submission. It answers four questions a reviewer actually asks:

| Reviewer question | Where the answer lives | How it is produced |
|---|---|---|
| Does it compile? | `build_report.json`, `result.json.rubric_evidence[0]` | `latexmk`/`xelatex` rounds are attempted; without an engine the report says `compile_not_verified: true`, records the exact commands and quantifies the static audit (brace/environment balance, package dependencies, reference keys) |
| Is it right? | `diagnosis.json` | all rule families over every `.tex`/`.bib` file: environments, braces, math delimiters, labels, references, citations, packages, tables, floats, graphics, template, style, encoding — every finding has `file:line:col`, a family, a severity and a suggestion |
| Can I keep editing it? | `src/` + `changes.json` + `diff.patch` | the fixed sources are written out with every edit quoted (`reason`, before/after, `reversible: true`) and the patch is exactly the applied ledger |
| Can someone reproduce it? | `self_report.md` + `build_timeline.svg` | every number is copied from the JSON ledgers; §5 lists what is **not** verified |

**Numbers from the bundled fixture** (14 planted defects, no engine on this machine):

- 15 findings across 4 files, 9 high-severity, every one with `file:line:col` and a rule id
- 5 edits applied automatically, 6 refused with a written reason (`needs_human: true`, `not_auto_fixable_reason`)
- 5 high-severity defects remain — each is a decision the text cannot make
- 21 tests, 0.8 s; whole pipeline ~0.03 s; **0 model requests**
- `diff.patch`: 5 hunks, one per applied edit, replay-verified onto `src/`
- `result.json.rubric_evidence`: 4 criteria × {criterion, claim, artifact, locator, value}

**Three commands.**

```bash
python3 scripts/cli.py probe   --input /input
python3 scripts/cli.py all     --input /input --work /app/work --out /app/output
python3 scripts/cli.py fix     --input /input --work /app/work --out /app/output --dry-run
```

**Honesty rules.** Never claim a PDF that was not built; never invent a missing label, citation,
image or bracket side; every refusal names the decision the author has to make.
