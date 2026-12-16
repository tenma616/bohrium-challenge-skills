---
name: figure-labels-bilingual-typeset
description: Correct figure label text and typeset requested language versions (Chinese, English or bilingual) without altering the figure. Reads the real /input/case.json for each label's target object/position, original text, exact replacement text or bilingual glossary, requested language version(s) and font requirements; maps labels to objects; applies text-only corrections (typos, missing symbols/units, normalized units, long-label wrapping, bilingual crowding/font size/overlap); keeps every non-target graphic and relationship unchanged; validates rendered text and layout (OCR/font measurement when available); outputs updated image(s), a label verification table and result.json with case_id and all output_contract fields.
---

# Figure Labels: Text Correction and Bilingual Typesetting

A Skill for **text-only** repair of scientific figure labels and for producing the exact
language version(s) the case asks for. It must never redesign the figure, never invent
terminology, and never delete scientific meaning to make a label fit.

## When to use this Skill

Use when `/input/case.json` / `/input/task.md` supply:

- an original figure (image and/or vector source) and a list of labels with their target
  object/position, the original text, and the **exact** replacement text or a bilingual table
  (source → target text);
- requested output language version(s): e.g. Chinese, English, or both as separate files;
- font requirements (family, size range, weight, CJK font, fallback rules);
- an `output_contract` asking for updated image(s), a label verification table and
  `result.json`.

Do **not** use it for: restyling artwork, redrawing/rearranging diagrams, translating labels
that the case did not ask to translate, changing data/numbers not listed as typos, or
"improving" scientific terminology. For style unification use a figure-series style Skill;
for publication export use an export-preflight Skill.

## Hard rules (read first)

1. **Read the real case first.** Open `/input/case.json` and `/input/task.md` completely.
   Extract the case_id, every label entry (id/label, object, position, original_text,
   replacement_text, bilingual table, language), requested language version(s), font specs,
   output file names and the exact `output_contract` field names. Never assume label counts,
   languages, fonts or field names. Real values always win.
2. **Target language is dictated by the case, not by the prompt language.** A Chinese prompt
   asking for an English figure produces **English** output. Only produce the language
   version(s) named in the case; do not add a Chinese version because the request is in
   Chinese, and do not add an English version unless asked. If the case requests zh, en and
   bilingual, produce exactly those files.
3. **Supplied text is authoritative; do not invent translation.** If the case gives the exact
   replacement text / bilingual table, use it verbatim. The capability boundary of this task is
   "given text": do not decide terminology translations yourself. If a label has no supplied
   text for a requested language, mark it `needs_confirmation` in the verification table and
   list it in `uncertainty` — do not translate it on your own and do not drop it silently.
   If the original text contains scientific qualifiers (e.g. "significantly increased",
   "in vitro", "n = 3", "vs. control"), keep them; never delete qualifiers to shorten a label.
4. **Text-only edit.** Change only the label text and its typesetting (position, wrapping, font
   size/weight within the case's font rules, line spacing, optional leader line). Do not move,
   crop, recolor, redraw or delete any object, axis, legend, arrow, panel, scale bar or
   background. Do not alter data values, units or relationships except where the case lists
   them as the exact correction.
5. **Every label maps to its object.** Build `label_map.json` before touching pixels/text:
   `label_id → object_id/description → position (coords or region/order) → original_text →
   replacement per language → font/size → target file`. A label that cannot be located is
   recorded as `unlocated` and reported in `uncertainty`, not guessed onto a wrong object.
6. **Fit without losing text.** Use measurement-based wrapping/size decisions:
   permitted font size range from the case; wrap the same text onto multiple lines rather
   than shrinking below the minimum or truncating; widen only the label's own area or use a
   small leader line when allowed. Never overlap another label, object, axis, legend or panel
   boundary. Never replace text with `...` or a shorter synonym unless the case gives it.
7. **Verify what was actually rendered.** Where an image/vector is produced, check the
   rendered label: exact text (OCR/vision/reading SVG text nodes; note confidence), no missing
   glyphs (CJK "tofu" boxes, sub/superscript losses, ±, µ, ×, ², Greek letters), line count
   and wrapping, no overlap/clipping at edges, font family/size applied. If OCR/vision is not
   available, say so; rely on SVG text inspection or the source text you wrote and mark the
   check method.
8. **Never fake results.** If no image-editing/model tool can modify the input raster and no
   vector source exists, do not pretend an edited image was produced: deliver the label map,
   verification table, prompts/scripts, mark the image `"not_generated"`, set status `partial`,
   and explain in `uncertainty`. Do not claim an image was re-rendered when it was not.
9. **Deliverables are files.** Write under `/app/output`: updated image(s) for the requested
   version(s) (at contract paths/names), `label_verification_table.json` (and `.csv`/`.md`
   when the contract names them), `label_map.json`, and `result.json`. `result.json` has
   `case_id` + **every** `output_contract` field at top level + `status`, `status_reason`,
   `sources`, `uncertainty`, `evidence`, `change_record`. Runtime outputs may be PNG/SVG;
   this Skill's own package remains text-only.

## Runtime layout

| Path | Meaning |
|---|---|
| `/skills/weekly-skill` | this Skill, read-only |
| `/input/case.json`, `/input/task.md` | authoritative inputs; images referenced by relative path under `/input` |
| `/app/work` | scratch: extracted plan, label map, fonts, prompts, layout reports |
| `/app/output` | final deliverables; `result.json` at its root |

Environment: Python 3; `PIL` and fonts may or may not be present; an image-generation/edit
tool (PlotFig/seedream) may or may not be exposed; OCR (tesseract) may be absent. Probe first.

## Scripts in this package

| Script | Purpose |
|---|---|
| `scripts/inspect_case.py` | Dumps full key-path structure of case.json; prints candidate label/text/language/font keys. |
| `scripts/label_plan.py` | `extract` heuristically lists label-like text objects in case.json; `validate` checks a `label_plan.json` (required fields, languages, preservation rules: numbers/units/symbols kept, no empty replacement, qualifier check); `bilingual` checks zh/en pair completeness and symbol/number parity. |
| `scripts/layout_check.py` | Measurement-based layout check on label boxes: estimates text width (PIL default font when available, else a documented heuristic), wraps at max width, detects overflow (needs more height/width than the box), overlap between labels, out-of-canvas labels; writes `layout_report.json`. |
| `scripts/verify_outputs.py` | Final check: `result.json` keys/contract fields, verification table completeness, SVG text checks (replacement present, original typo absent, language script check), optional raster label comparison via OCR if available. |
| `scripts/run_example.py` | EXAMPLE ONLY wiring on `examples/example_case.json` (toy bilingual case, synthetic). |

```bash
export PYTHONDONTWRITEBYTECODE=1
SKILL_DIR=/skills/weekly-skill
python3 "$SKILL_DIR/scripts/inspect_case.py" --case /input/case.json --out /app/work
python3 "$SKILL_DIR/scripts/label_plan.py" extract --case /input/case.json --out /app/work
# after you author /app/work/label_plan.json from the real case:
python3 "$SKILL_DIR/scripts/label_plan.py" validate --plan /app/work/label_plan.json
python3 "$SKILL_DIR/scripts/layout_check.py" --plan /app/work/label_plan.json --out /app/work/layout_report.json
python3 "$SKILL_DIR/scripts/verify_outputs.py" --case /input/case.json \
        --result /app/output/result.json --output-dir /app/output
```

## Mandatory workflow

### Step 0 — Inventory

1. `ls -la /input`, read `/input/case.json` and `/input/task.md` fully (all narrative fields).
2. `python3 scripts/inspect_case.py --case /input/case.json --out /app/work` → open
   `/app/work/case_map.json`. Record: `case_id`; `output_contract` names; the label list;
   language version(s) requested; font rules; output naming; source figure path(s) and
   image dimensions (via PIL or header parsing if available).
3. Copy the inputs' sha256s to `/app/output/evidence/input_manifest.json`; never modify `/input`.
4. Probe tools and write `/app/work/env.json`: image read/write (PIL), image edit model
   (PlotFig/seedream or other harness tool: yes/no), OCR (tesseract: yes/no), fonts available
   (list families/sizes found), SVG rendering (cairosvg/rsvg: yes/no). If PIL is absent,
   record it — scripts still work on JSON/SVG and layout uses the heuristic width estimator.

### Step 1 — Build the label plan (the core artifact)

Write `/app/work/label_plan.json` from the real case (script `extract` only helps find
candidate text; you must author the plan by reading the case carefully):

```json
{
  "case_id": "...",
  "languages": ["en", "zh"],
  "versions": [
    {"version_id": "en", "label": "English version", "output_file": "<case-named>.png",
     "bilingual": false},
    {"version_id": "zh", "label": "Chinese version", "output_file": "<case-named>.png",
     "bilingual": false}
  ],
  "fonts": {"family": "Arial", "cjk_family": "Noto Sans CJK SC",
            "min_pt": 6, "max_pt": 12, "default_pt": 9, "weight": "normal",
            "line_height_ratio": 1.15, "fallback": ["Arial", "Helvetica", "Noto Sans CJK SC"]},
  "figure_size_px": [1200, 800],
  "labels": [
    {"label_id": "L1", "object_id": "node_a", "object_desc": "left neuron",
     "position": {"x": 100, "y": 200, "w": 160, "h": 40},
     "original_text": "Actve site",
     "replacement": {"en": "Active site"},
     "bilingual": {"en": "Active site", "zh": "活性位点"},
     "issue": "typo", "note": "supplied exact text"}
  ]
}
```

Field rules:
- `replacement` maps language code → exact supplied text. If only `bilingual` table is given,
  use it directly.`replacement[lang]` is what will be rendered for language `lang`.
- If a requested language has no supplied text for a label: leave the value `null` and add a
  `needs_confirmation: true` entry — do not translate yourself.
- `position` in the source image's pixel coordinates (or normalized 0–1 if the case gives
  that); if only a verbal region is given ("under the left box"), put that string in
  `position_text` and leave `position` null.
- `original_text` is the label's current (possibly wrong) text; `issue` is one of `typo`,
  `missing_symbol`, `missing_unit`, `unit_normalization`, `wrapping`, `bilingual_crowding`,
  `font_size`, `spacing`, `other` (or the case's own issue wording).
- Validate: `python3 scripts/label_plan.py validate --plan /app/work/label_plan.json`.
  It blocks empty replacements, protects numbers/units/symbols from accidental erasure
  (warns when the original has digits/units/symbols and the replacement has none), and notes
  `needs_confirmation` entries.

### Step 2 — Decide the edit strategy per label

For each label choose, in order of preference:

1. **Vector source available (SVG/PDF/PPT text) → edit the text element directly.**
   Set the new string with the same or corrected font size, wrap if needed by splitting into
   `<tspan>`/`<text>` lines, keep object/graphics untouched. This is exact and verifiable.
2. **Raster image + image-edit tool available (PlotFig/seedream `seedream_edit` inpaint /
   edit with reference)** — edit only the label region:
   - Map each label to a rectangle (from `label_plan.json` position; if missing, have the
     model locate it by description and verify the returned edit against the original).
   - Prompt must state: "Replace ONLY the text '<original>' with '<exact replacement>'.
     Keep the surrounding figure, graphics, colors, positions, arrows, data and all other
     labels unchanged. Use font <family>, <size>pt, color matching original. Do not add or
     remove anything else." For Chinese, specify the exact characters and CJK font.
   - One edit region per label/group; do not re-render the whole figure in one pass unless the
     case's labels are everywhere and the tool is reliable — re-rendering risks changing
     non-target content. After the edit, compare non-target regions against the original and
     reject edits that changed them.
3. **Raster image, no edit tool, but PIL + a font available** — paint only the label box:
   sample the local background (or fill with sampled background color), draw the replacement
   text with the configured font (wrap to fit box, size within font rules), save PNG. Record
   this method explicitly; if the label box sits on complex texture, this is visibly
   imperfect — say so in `uncertainty`.
4. **Nothing can render the image** — do not fake. Write prompts/scripts and the tables, mark
   `output_file` `"not_generated"`, `status: "partial"`.

For every label record in `change_record`: `label_id`, original text, new text, language,
issue, method (svg-text / image-edit / pil-text / none), box before/after, font after, and
wrapping lines.

**Layout rules when text changes** (see `docs/METHOD.md` for the detailed rationale):
- Keep the label anchored to its object (same center/edge alignment unless the case says
  otherwise; a long replacement may expand symmetrically within available whitespace).
- Wrap first, then reduce size only down to `fonts.min_pt`; never go below min; never
  truncate; never delete qualifiers to fit.
- Bilingual (zh+en in one image or side by side): keep both languages at readable size; if
  the bilingual table has labels that are still too long, wrap each language separately
  (English at word boundaries, Chinese at semantic boundaries — avoid orphan characters),
  reduce to min size, or allow the label's line count to grow downward/upward if whitespace
  permits; verify no overlap with objects/other labels/panel edges.
- Font: use the case-specified family/weight; if unavailable, record the substitution in
  `uncertainty` and in `change_record.font_substituted`. For Chinese use the case's CJK font
  or a declared fallback; verify glyphs rendered (no tofu) — inspect the rendered image or
  the chosen font's coverage.

### Step 3 — Render the requested versions only

- Produce exactly the requested files named by the case (or contract). Do not create extra
  language versions "just in case".
- Each output corresponds to one requested version; a bilingual version contains both
  supplied languages in the layout scheme the case specifies (e.g., zh above en, or
  side-by-side), never an unrequested third language.
- Output editable where required (SVG/PNG preview). Keep the original canvas size/resolution
  unless the case says otherwise.
- Never replace the original file in `/input`; write to `/app/output`.

### Step 4 — Validate the rendered text

1. For vector output: `python3 scripts/verify_outputs.py ...` checks every replacement text
   appears in SVG text nodes, original typo (when different) is absent, language-script rules
   (e.g., no CJK characters in an `en` version unless supplied), and no extra unrequested
   language text appears.
2. For raster output:
   - If OCR (tesseract) is available, run it and compare each label region's recognized text
     with the exact replacement string (normalize whitespace; report per-label match and
     confidence; record OCR errors as "needs visual confirmation", not as success or as proof
     of failure).
   - If OCR is unavailable, **look at the rendered image** (view/read the image) and check each
     label visually: exact spelling, digits/units/symbols, wrapping, overlap/clipping, font
     substitution, CJK tofu. Record `verified_by: "visual"`, never `"ocr"`.
3. Run `layout_check.py` on the final boxes if you have positions; otherwise record
   `overlap_checked: false` and why in `uncertainty`.
4. If a label fails: fix only that label (re-prompt the edit with the exact defect, or redo
   the SVG/PIL text), then re-verify. Never resolve a failure by deleting the label, changing
   its meaning, or claiming it passed.

### Step 5 — Label verification table

Write `/app/output/label_verification_table.json`:
```json
{
  "schema_version": "1.0",
  "case_id": "...",
  "columns": ["label_id", "object", "position", "original_text", "replacement_text",
              "language_version", "issue", "applied", "rendered_text", "font",
              "font_size_pt", "wrap_lines", "verified_by", "verified", "note"],
  "rows": [
    {"label_id": "L1", "object": "left neuron", "position": "x=100,y=200,w=160,h=40",
     "original_text": "Actve site", "replacement_text": "Active site",
     "language_version": "en", "issue": "typo", "applied": true,
     "rendered_text": "Active site", "font": "Arial", "font_size_pt": 9,
     "wrap_lines": ["Active site"], "verified_by": "visual|ocr|svg-text|unverified",
     "verified": true, "note": ""}
  ],
  "summary": {"total": 1, "applied": 1, "verified": 1, "needs_confirmation": 0}
}
```
One row per label per requested version (or per `(label, version)` as the case implies); the
table must be complete (every label in the plan, and every requested language version).
If the case asks for CSV/Markdown, also write `label_verification_table.csv` / `.md` with
the same columns. Rows with `needs_confirmation` have `applied: false`, `verified: false`.

### Step 6 — result.json

Top-level: `case_id`; **every** `output_contract` field with its exact original name; plus:
- `status`: `ok` / `partial` / `failed`; `status_reason`;
- `languages_produced`: list of language versions actually produced, e.g. `["en"]`, and
  `requested_languages`;
- `sources`: case path+sha256, source figure path(s), text source (case / bilingual table);
- `uncertainty`: items like missing language text (`needs_confirmation`), font substitution,
  OCR unavailable/visual-only verification, unlocated labels, raster text edited via PIL with
  texture limitations;
- `evidence`: paths to case_map, label_plan, layout_report, verification table, env probe;
- `change_record`: per label per version change records;
- `label_verification_table` / `updated_images` (or whatever names the contract uses) at top
  level as objects or relative paths that exist.

Write a valid partial `result.json` early and overwrite with the final one. Run
`verify_outputs.py --strict`; do not claim PASS without fixing or recording limitations.

## Domain rules worth memorizing (details in docs/)

- Never translate a label into Chinese just because the prompt is Chinese; never translate an
  English-required figure into Chinese.
- Never delete scientific qualifiers ("significant", "in vitro", "n=3", "mean ± SD",
  "p < 0.05") to shorten.
- Unit normalization must keep the quantity identical (e.g. `5 mMolar` → `5 mM`, not `5 M`);
  only apply when the case supplies the exact normalization.
- Symbol integrity: `±`, `×`, `µ`, `°`, `°C`, `²`, `³`, subscripts/superscripts, Greek letters
  and formulas (`Ca2+`, `H₂O`, `CO₂`) must survive; verify in the rendered output (SVG text or
  OCR/visual), and list any loss as a failure.
- Long-label wrapping happens at word boundaries (English) and semantic boundaries (Chinese),
  never mid-word/mid-number/mid-unit; a number never gets separated from its unit across lines.
- Bilingual crowding: keep both languages; prefer line-count increase in available whitespace,
  then min-size reduction, then layout expansion only within the label's own area; never drop
  one language.
- Fonts: keep specified family/weight; if the CJK font is missing, choose a declared fallback
  and flag substitution; tofu boxes are failures.
- Image edits must preserve everything outside the target label region — compare after edit.
- A label edit that changes an object, arrow, data value or a non-target label is a failure
  even if the text looks right.

## Common failures and how to avoid them

| Failure | Prevention |
|---|---|
| Translated to Chinese because the prompt was Chinese | Read `requested language version(s)` from case; put `languages_produced` in result.json and check it. |
| Edited the whole figure and altered graphics | Prefer SVG text edit or region inpaint/edit; diff non-target regions; prompt says "ONLY the text". |
| Invented a translation for a missing language entry | Use only supplied text; null → `needs_confirmation` + uncertainty. |
| Truncated or shortened label ("..." or synonym) to fit | Wrap lines; shrink only to min_pt; never remove qualifiers. |
| Unit normalization changed the value | Recompute/compare magnitude before applying; verify with case's supplied string. |
| Sub/superscripts lost in edit | Check rendered text (SVG nodes or OCR/visual); restore with proper characters/fonts. and flag if the font cannot render them. |
| Label drifted or overlapped another label/object | Anchor to the object; run layout_check; visually verify the rendered box; nudge within whitespace only. |
| CJK renders as boxes | Verify chosen font covers CJK; fallback font declared; inspect rendered image. |
| Claimed OCR verification without running OCR | `verified_by` must be `visual` when OCR is unavailable; keep honest. |

## Example (EXAMPLE ONLY)

`examples/example_case.json` is a synthetic toy case (case id `EXAMPLE-ONLY-labels-001`) with
three labels (typo, unit normalization, long label) and two requested versions `en` and `zh`
(a bilingual label `Active site` / `活性位点` in a supplied table). `scripts/run_example.py`
builds a `label_plan.json`, validates it, measures layout, writes a toy SVG per version,
writes the verification table and `result.json`, and runs `verify_outputs.py --strict`.
Outputs are in `examples/demo_output/` and are illustrative only. See `docs/` and
`SUBMISSION.md`.

Version: 1.0.0. Limitations: rendering fidelity of raster label edits depends on available
fonts and tools; OCR verification only when an OCR engine exists; `layout_check.py` width
estimation uses PIL default font metrics when available (heuristic otherwise).
