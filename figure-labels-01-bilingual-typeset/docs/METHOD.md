# Method — Figure Label Correction and Bilingual Typesetting

## 1. Problem framing

A scientific figure contains labels — text tied to objects, axes, panels, annotations.
The task supplies (in `/input/case.json`) some subset of:
- a figure (raster and/or vector) and its dimensions;
- a **label list**: for each label, its target object/position, its current text and the
  exact replacement text, or a bilingual table (English ↔ Chinese);
- the **requested language version(s)** (e.g. English only, Chinese only, both as separate
  files, or a bilingual image);
- font requirements (family, size range, weight, CJK font, line spacing);
- an `output_contract` naming deliverables (updated image(s), label verification table,
  result.json).

Two orthogonal changes are involved, and they must not bleed into each other:
1. **Text correction** — fix typos, restore missing symbols/units, apply supplied unit
   normalization, and make long labels fit without losing content.
2. **Language versions** — produce exactly the requested language version(s) using the
   supplied text, with typesetting that remains readable and non-overlapping.

Everything else — data, object geometry, colors, arrows, panels, legends, backgrounds —
stays untouched. This is a text-only edit.

## 2. Core artifacts and information flow

```
/input/case.json ──► case_map.json (inspect_case.py)
        │
        ├─► label_plan.json  (agent-authored, the single source of truth;
        │       validated by label_plan.py validate/bilingual)
        │
        ├─► label_map per label → object → position → original/replacement per language
        │
        ├─► edit method per label:
        │     (1) SVG/vector text node edit
        │     (2) raster region edit via image-edit model (prompt per label, one region)
        │     (3) PIL text overpaint with configured font (last resort)
        │     (4) no renderable tool → record not_generated, status partial
        │
        ├─► layout_check.py → layout_report.json (overflow/overlap/font-min findings)
        │
        ├─► updated image(s) in /app/output at case-named paths
        │
        ├─► label_verification_table.json (one row per label × version)
        │
        └─► result.json (case_id + output_contract fields + status/evidence/uncertainty/
                change_record) ──► verify_outputs.py → verify_report.json
```

Decision authority: **case.json text wins** over whatever a model "thinks" the correct
translation or unit is. The model is not allowed to invent terminology, change numbers, or
drop qualifiers.

## 3. Why label_plan.json exists

Hidden cases can name their keys differently (`labels`, `annotations`, `text_corrections`,
`bilingual_terms`, nested under `figure` or `input`…). Rather than write brittle
ad-hoc parsers, the Skill's first step is for the agent to **read the real case** and author
one normalized intermediate (`label_plan.json`) that the scripts can validate. `inspect_case.py`
and `label_plan.py extract` only surface candidate entries; the agent still maps them
manually and completely.

Field meaning:
- `languages`: the requested language version codes.
- `versions`: list of output versions; each has `version_id`, `output_file`, `bilingual`
  (or whatever the case names). A version that is bilingual has `bilingual: true` and its
  labels render both supplied languages.
- `labels[i].replacement`: `{lang: exact_text}` for single-language versions.
- `labels[i].bilingual`: `{lang: exact_text}` when the case gives a bilingual table.
- `position`: pixel box `{x, y, w, h}` in source image coordinates, or null with
  `position_text`.

## 4. Editing method priority

### 4.1 Vector source — edit text nodes (most faithful)
If the source is SVG/PDF with real text, replace the text element content (and only that),
keeping font-family/size unless the case requires correction, adding `<tspan>`/new text lines
for wrapping. Preserve the rest of the SVG untouched — this gives a provable "text-only
edit" and lets verification inspect text nodes exactly. If the input is PDF with embedded
vector text, the same applies via a PDF text layer, but only if a tool to rewrite the text
exists; otherwise treat as raster.

### 4.2 Raster + image-edit model
A generative image-edit tool (PlotFig/seedream `seedream_edit` inpaint/edit, or whatever the
Harness exposes) can change label text in a raster figure. To keep the edit text-only:
- one tight region per label (or per label group) from the plan's box; if the box is missing,
  ask the tool/model to locate the label by its object description and verify by viewing the
  edited image;
- prompt skeleton:
  "Edit ONLY the text label '<original>' to read exactly '<replacement>'. Keep every other
  pixel — objects, colors, arrows, data, other labels, layout — unchanged. Match the
  original font <family>, size about <N>pt, color. If Chinese, the text is exactly
  '<chars>' rendered in <CJK font>."
- for a long replacement: allow wrapping into multiple lines inside whitespace; request the
  line breaks; never ask to abbreviate.
- after generation: visually compare the result with the original (non-target areas must be
  unchanged); if the model regenerated content, reject and retry with a tighter crop or fall
  back to PIL/SVG.
- record per-label method as `image-edit` and note limitations in uncertainty (generative
  models may slightly alter stroke widths or anti-aliasing; verify text spelling).

### 4.3 Raster + PIL overpaint (no model, no vector)
With Pillow and a usable font, paint only the label box: sample the background color of the
box border or use a supplied background, draw the replacement text at a size within
`[min_pt, max_pt]` after wrapping, and save PNG. This works for labels on flat backgrounds;
for labels over complex artwork it leaves a visible patch — record this in `uncertainty`.
If Pillow or a usable font is missing, this path is unavailable.

### 4.4 No renderer available
Do not fabricate. Write the label plan, verification table (with `applied: false`,
`verified: false`), per-label edit prompts in `/app/output/prompts.json` or
`/app/work/prompts.json` referenced by result.json, mark `updated_images` entries
`"not_generated"`, status `partial`, and explain. A truthful partial deliverable is
acceptable; a fabricated "edited" image is not.

## 5. Typesetting rules

### 5.1 Wrapping before shrinking
Measure or estimate the rendered width; if the label does not fit its box/whitespace:
1. wrap to more lines (English at spaces/hyphens; Chinese between semantic units; a number
   is never separated from its following unit across a line);
2. only then reduce font size down to `min_pt`;
3. only then (if the case allows) expand the label's own text area into surrounding
   whitespace around the anchor (same center/edge alignment);
4. never truncate, never use "...", never drop a word or qualifier, never substitute a
   synonym unless the case supplied it.

### 5.2 Bilingual layout
- A "bilingual version" contains the two supplied languages as the case specifies (e.g.
  Chinese above English per label, or both lines stacked); keep both at readable size.
- Crowding: measure combined line count; wrap each language separately; prefer adding lines
  in available whitespace; then min font size; then limited area expansion; never drop one
  language, never overlap another label or object.
- Do not create a mixed-language label for a single-language version. An English version
  contains only the English text; a Chinese version only the Chinese text (numbers/units
  shared as supplied).

### 5.3 Fonts and glyph coverage
- Apply the case's font family/weight/size policy.
- CJK: use the specified CJK font; if absent, choose a declared fallback (e.g. Noto Sans CJK
  SC, Source Han Sans, then any available CJK font) and record substitution in uncertainty.
- Symbols: `± × µ/μ ° °C ² ³ ⁻ ⁺ → ≥ ≤ ≈` and Greek letters must render — check the chosen
  font has them; otherwise use a fallback for those glyphs and say so.
- Sub/superscripts: keep them as proper Unicode characters where the font supports them or as
  SVG `<tspan baseline-shift>`; never flatten `H₂O` to `H2O` or `10⁶` to `106`.
- Verify no tofu (empty boxes) in the rendered image.

### 5.4 Anchor stability
A label belongs to an object. Keep its alignment: if the original label is centered under a
bar, the replacement stays centered under the bar; if left-aligned right of a point, keep
left edge near the same gap. Adjust only within the label's own free space and never move
the object or its graphic.

## 6. Verification methodology

1. **Structural**: `verify_outputs.py` asserts case_id, every output_contract top-level field,
   verification table completeness and `verified_by` honesty.
2. **Rendered text**:
   - SVG output: every replacement string appears as text nodes; the original (when different)
     does not; no unexpected CJK in an English version unless supplied.
   - Raster output: OCR when `tesseract` is available (compare normalized strings per label;
     low OCR confidence on small figure text is expected — report, then confirm visually);
     without OCR, inspect the image visually and record `verified_by: "visual"`.
3. **Layout**: `layout_check.py` reports overflow/overlap with a documented estimation
   method (PIL default font scaled, or a heuristic when Pillow is missing); report is
   approximate — confirm visually at the final resolution.
4. **Non-target preservation**: compare the edited image with the source outside the label
   boxes; any changed non-target region is a defect. For SVG compare the XML minus text
   nodes; for raster compute a diff mask/crop check if PIL exists, or visually compare.
5. **Glyph check**: all special symbols and CJK chars present (OCR/visual/SVG).
6. **Honesty**: `verified_by` values: `svg-text`, `ocr`, `visual`, `unverified`. Do not set
   `ocr` unless OCR actually ran and matched; `verified: true` requires a real check.

## 7. Validation and result.json contract

- `label_plan.py validate` checks plan completeness and preservation warnings (numbers, units,
  symbols, qualifiers present in original should survive replacement unless the case
  explicitly changes them; `needs_confirmation` entries listed).
- `label_plan.py bilingual` checks zh/en pair completeness and digit/symbol parity.
- result.json top-level: `case_id`, every `output_contract` key with its exact name, plus
  `status`, `status_reason`, `requested_languages`, `languages_produced`, `sources`,
  `uncertainty`, `evidence`, `change_record`. `uncertainty` covers: missing language text,
  font substitution, OCR absent / visual-only verification, unlocated labels, raster PIL
  texture patch, generative edit side effects.
- Write a partial result.json early; overwrite with final. `verify_outputs.py --strict` is
  the last gate; if it reports fails and they cannot be fixed, reflect them honestly (status
  partial and in uncertainty) rather than silently passing.

## 8. Edge cases

- **Label text equals replacement** (no-op) — still produce a row; note it; do not render a
  duplicate on top.
- **A requested language has no supplied text** — `needs_confirmation`, not translated by
  the model.
- **Only a bilingual table is supplied, but requested versions are zh and en separately** —
  the table gives both texts for both versions; version = language.
- **Original figure is raster with anti-aliased text over gradient** — PIL patch is
  imperfect; prefer image-edit model; if neither, deliver plan/table and mark not_generated.
- **Long Chinese labels** — wrap at semantic boundaries (particles/commas/brackets) rather
  than arbitrary character cut; avoid one-character orphan lines.
- **Case asks for adding a label** — not "correction"; still render the supplied text at the
  supplied object/position, row in table, issue `added`/`other`.
- **Case asks to move a label slightly to avoid overlap** — allowed within whitespace only;
  record old/new box in change_record; never move objects.

## 9. Key decisions and rationale

- *Normalize into label_plan.json*: hidden cases have unknown schemas; a validated
  intermediate written after reading the case is more robust than hard-coded parsers and is
  itself an evidence artifact.
- *Vector text edit first*: it is exact, preserves everything else, and is verifiable from
  the output file; generative raster edit is used only when no vector source exists.
- *Supplied text is authoritative*: translation quality cannot be evaluated reliably and
  terminology errors are scientific errors; the task supplies text by design.
- *Wrap before shrink; never drop content*: shortening by deletion silently changes science;
  wrapping is lossless.
- *Report partial honestly*: a judge/reviewer values a truthful non-guaranteed deliverable
  over a fabricated image; SKILL.md and result.json record tool availability and limitations.

## 10. Verification evidence in this package

`scripts/run_example.py` exercises the toy case end to end; see
`evidence/authoring_evidence.md` for the local run summary and `examples/example_output.md`.
