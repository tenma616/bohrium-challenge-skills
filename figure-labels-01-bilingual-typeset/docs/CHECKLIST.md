# Checklist — Figure Label Correction & Bilingual Typesetting

## Before editing
- [ ] Read `/input/task.md` and ALL of `/input/case.json` (not just a preview).
- [ ] `inspect_case.py` run; `case_map.json` opened; `case_id` and every `output_contract`
      field name noted exactly.
- [ ] Requested language version(s) listed from the case — NOT inferred from the prompt
      language.
- [ ] Every label entry extracted: object/position, original text, exact replacement or
      bilingual table, issue type. Count = total in case.
- [ ] Font requirements recorded (family, CJK font, min/max size, weight, line height).
- [ ] Output file names and formats from the case recorded.
- [ ] Source figure path(s) and dimensions recorded; input sha256s saved.
- [ ] Tool probe: image read/write (PIL), image-edit model available?, OCR available?,
      fonts available?, SVG rendering? → written to `/app/work/env.json`.

## Plan
- [ ] `label_plan.json` authored from the real case (not from this example).
- [ ] Every label has `label_id`, object/position, `original_text`, `replacement` per
      requested language (or `bilingual`), font size within range.
- [ ] Labels the case does not supply text for are `needs_confirmation` — not translated
      by the agent.
- [ ] `label_plan.py validate` run; issues=0; warnings understood (numbers/units/symbols/
      qualifiers preserved unless the case changes them).
- [ ] `label_plan.py bilingual` run for bilingual tables; parity gaps reviewed.

## Edit
- [ ] Method chosen per label with priority: SVG text edit > region image edit > PIL text
      > none (partial, honest).
- [ ] Edits are text-only: no object, axis, legend, arrow, data, panel or background change.
- [ ] Image-edit prompts say ONLY the text, exact replacement string, same font/size/color;
      non-target regions diffed/compared afterwards.
- [ ] Replacement text is exactly the supplied text (no synonym, no truncation, no "...").
- [ ] Wrapping at word/semantic boundaries; number never separated from unit; qualifiers
      kept; sub/superscripts and symbols (µ, ±, °C, ², Greek) preserved.
- [ ] Font size never below `min_pt`; min-size only after wrapping; no CJK tofu; fallback
      fonts recorded.
- [ ] Bilingual crowding: both languages kept; line-count growth in whitespace preferred;
      no overlap with labels, objects or panel edges.
- [ ] Anchor stability: label alignment relative to its object preserved.
- [ ] Output files only for the requested versions; no extra language versions; canvas
      size/resolution preserved unless the case says otherwise.

## Verification
- [ ] `layout_check.py` on final boxes (if available) reviewed; findings resolved or noted.
- [ ] SVG: every replacement appears in text nodes; every original typo absent; language
      script checked (no unexpected CJK in English version).
- [ ] Raster: OCR run if available; otherwise visual inspection recorded as
      `verified_by: "visual"`; glyph correctness checked (tofu, symbols, sub/superscripts).
- [ ] Non-target preservation checked (SVG diff or raster comparison/visual).
- [ ] `label_verification_table.json`: one row per label × requested version; `applied`,
      `rendered_text`, `verified`, `verified_by` honest; `needs_confirmation` rows applied
      false.
- [ ] CSV/Markdown verification table also written if the contract asks for those formats.

## result.json & final gate
- [ ] `case_id` correct.
- [ ] Every `output_contract` field present at top level with exact name and real content
      (no placeholder).
- [ ] `status` (ok/partial/failed) and `status_reason` honest; `requested_languages` and
      `languages_produced` match reality.
- [ ] `sources` (case path+sha256, figure path(s), text source), `uncertainty` (font
      substitution, OCR absent, unlocated labels, PIL texture limits, missing language
      text), `evidence` paths, `change_record` per label/version all present.
- [ ] `verify_outputs.py --strict` run; `ok: true` or failures explained in result.json
      with status partial.
- [ ] `/input` untouched; `/app/output` contains all deliverables; no binary junk beyond
      contract-required images; no `__pycache__`.
- [ ] Output names/locations match the contract exactly (relative paths resolve).
