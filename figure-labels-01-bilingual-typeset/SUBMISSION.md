# SUBMISSION — Figure Labels: Text Correction and Bilingual Typesetting

## 好任务 (Good task)

**Challenge (G04):** correct figure label text (typos, missing symbols/units, unit
normalization, long-label wrapping) and produce requested language versions
(Chinese / English / bilingual) with correct fonts and no crowding — **only** the label
text changes; the figure's graphics, data and relationships stay untouched.

This package treats the task as what it is: a *text-only, text-authoritative* editing
problem. Its design choices follow directly from the failure modes of that task:

- **Prompt language ≠ target language.** The requested version(s) come from the case, so the
  Skill tells the agent to read them and records `requested_languages` /
  `languages_produced` in the result, never to "translate because the prompt is Chinese".
- **Supplied text is the specification.** Translations and exact replacements come from the
  case/bilingual table; the agent must not invent terminology or delete scientific
  qualifiers to make labels fit. Missing text → `needs_confirmation`, not a guessed translation.
- **Text-only edits are hard to guarantee with generative models.** The Skill prioritizes
  deterministic vector (SVG) text edits, scopes raster edits to one tight label region with an
  explicit "only the text" prompt, and falls back to PIL overpaint or an honest partial
  deliverable — never a silently redrawn figure.
- **Validation is concrete.** `label_plan.py` checks plan completeness and preservation of
  numbers/units/symbols/qualifiers; `layout_check.py` measures wrapping/overflow/font-size
  violations; `verify_outputs.py` checks contract fields, table completeness, and rendered
  SVG text (replacement present, original typo absent, script/language rules). OCR and
  visual verification are used/honestly reported for raster output.

## 好作品 (Good work)

- **SKILL.md** — domain method: label→object map, per-label edit strategy, wrapping-before-
  shrinking rules, bilingual crowding rules, font/glyph rules, verification layers, honest
  fallbacks, result.json schema, common failures.
- **Working scripts** (pure stdlib Python): `inspect_case.py`, `label_plan.py`
  (`extract`/`validate`/`bilingual`), `layout_check.py`, `verify_outputs.py`,
  `run_example.py`. No network, no external packages required; Pillow and tesseract are
  optional enhancements.
- **Docs**: `docs/METHOD.md` (full workflow + rationale), `docs/CHECKLIST.md`,
  `docs/FIELD_RULES.md`, `docs/example_case.md`.
- **Example**: synthetic `examples/example_case.json` and `examples/demo_output/` produced
  by the scripts; clearly marked EXAMPLE ONLY. Not an official result and not prepared
  hidden-case answers.

## 好效果 (Good effect)

- **Locally verified**: the demo pipeline (inspect → validate → bilingual parity → layout
  check → SVG per language → verification table → result.json → strict verify) passed with
  `VERDICT: PASS` on the toy bilingual case (3 labels × 2 languages). The layout check
  confirms wrapping of a long English label into 3 lines inside its box and preservation of
  numbers/qualifiers.
- **Expected qualitative gains** (not measured benchmark scores): fewer target-language
  mistakes (no unrequested Chinese translation), fewer content losses (qualifiers, symbols,
  units), auditable label-to-object mapping, honest reporting when rendering/OCR tools are
  absent, and a machine-checkable verification table. No hidden-case score is claimed.

## Files

SKILL.md · SUBMISSION.md · GITHUB_URL.txt · scripts/ (5) · docs/ (4) · environment/ (2) ·
examples/ (case, output, demo) · evidence/authoring_evidence.md

## Constraints respected

Runtime-fixed case inputs under `/input`, results under `/app/output`, 64 model requests /
900 s / 16384 tokens, text-only resources ≤50 files / ≤2 MB, YAML frontmatter with name and
description, GITHUB_URL.txt first line = public GitHub directory URL.
