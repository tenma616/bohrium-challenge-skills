---
name: ppt-academic-deck-generate-edit
description: Generate and edit academic slide decks from research materials and/or a starting .pptx template. Handles page-level claim planning and generation, instructed content edits (compression, expansion, audience change, language change, title/bullets/notes), chart/figure insertion from source, iterative versioned revisions with changelog and rollback (keep previous deck), preservation of untouched slides, template inheritance, overflow/width control, speaker notes, source locators per slide, numeric/figure consistency checks, render previews, and an output_contract-complete result.json. Use when a case provides a paper/material and/or an existing deck, an audience/time/slide-count constraint, edit instructions, and an output_contract asking for editable presentation, evidence mapping, change/version records, status, sources and uncertainty.
---

# Academic Presentation Generation and Editing

A Skill for both **generating** an academic talk from research material and **editing** an existing
academic deck: compress/expand, change audience or language, insert real source figures/tables,
iterate across versions with a changelog and rollback, keep untouched slides byte-identical in
meaning, and always leave an honest, contract-complete package.

Read this file fully, then read the actual case files. This Skill never contains answers to the
hidden cases.

## When to use this Skill

Use when the task is any of:
- **Generate** a new academic deck (from paper, results paragraphs, outline) under fixed audience /
  duration / slide-count / template constraints.
- **Edit** an existing deck on instruction: per-slide compression or expansion, audience change
  (supervisor / reviewer / peers), language change (e.g., zh↔en), title/bullet rewrite, notes
  update, chart insertion, adding/removing/reordering/duplicating a slide.
- **Iterate** a deck over multiple rounds with version comparison, changelog and rollback.
- **Combination**: build a starting deck and then apply edit instructions, or edit an existing
  starting deck and deliver the final version plus previous version.

Do not use for: inventing paper conclusions, designing new scientific visualisations not in the
source, or polishing prose outside the slide deliverable.

## Hard rules (non-negotiable)

1. **Read actual inputs first.** Open `/input/case.json` and `task.md` fully; inspect every
   supplied paper, slide, template, table, figure and edit-instruction file inside `/input` (and
   any documented mount) with `extract_sources.py --case /input/case.json --out sources.json`.
   Never assume content from file labels or the challenge title.
2. **Never fabricate.** No invented numbers, units, results, citations, figures, chart curves,
   sample sizes or p-values. Every number on a slide must trace to a locator in the source
   (section / figure / table / page / quote). If a figure cannot be extracted or a value is
   ambiguous, keep the claim qualitative, state the gap in `uncertainty`, and note it in the
   slide's uncertainty.
3. **One claim per slide, with a narrative role.** Every slide has a `claim` (full sentence with
   qualifiers) and a `role` (title / background / question / methods / results / limitations /
   conclusion / summary / edit-target). Bullets ≤ 5, phrases not paragraphs.
4. **Evidence mapping per slide.** The evidence JSON (`--slides-out` / explicit map) must carry
   `source_locators` per slide (e.g., `Fig. 3b`, `Table 2`, `Section 4.1, p.7`,
   `quote: "..."`). Edited slides must record both what changed and which locator backs the new
   text.
5. **Honest editing semantics.** Apply exactly the instructed change to the instructed slides:
   - Compression: keep the claim and key evidence numbers, merge redundant bullets; do not drop
     a number that supports the claim.
   - Expansion: add detail that exists in the source with a locator; do not pad or invent.
   - Audience change: adjust depth/framing (supervisor vs reviewer vs peers), keep terminology
     and symbols identical to the paper.
   - Language change: translate faithfully; keep numbers, units, figure/table numbers, proper
     nouns, model/dataset names; preserve the claim's strength ("may" ≠ "proves").
   - Chart insertion: only from source figures/tables or a re-plot of source data that is
     explicitly available; never a fake curve; keep aspect ratio; caption with figure/table
     number and conditions.
6. **Preserve untouched slides.** Only slides named by the instruction may change in content.
   After editing, run `deck_tools.py diff --old prev.pptx --new new.pptx`; any difference on a
   slide not targeted must be fixed or explained. Structural edits (insert/delete/reorder/
   duplicate) shift positions — record the mapping.
7. **Versioning + rollback.** Every editing round produces a new file (never overwrite the
   previous version in place): use `edit_deck.py --in prev.pptx --out new.pptx --keep-previous
   --edits edits.json --report edit_report.json`. `change_records` lists version, target slide,
   instruction, operation, result, and old→new text. If a change makes things worse, keep the
   prior file and either roll back (`--in prev.pptx --out rollback.pptx`) or re-edit from it;
   report the rollback.
8. **Template inheritance.** Prefer layouts/placeholders from the supplied template or the
   starting deck; do not overwrite masters, theme colors or footer rules. If a placeholder is
   missing use the layout's geometry box and log `placeholder_substitution`. Never re-create the
   deck from a blank default if a template/starting deck is given.
9. **Fit and overflow.** Estimate widths (CJK ≈ 1em, Latin ≈ 0.5em), auto font ladder
   (20→18→16→14→12 pt) bounded by `min_pt`; if still too long, cut content or move to notes.
   Never shrink below 12 pt body text to "make it fit"; fix for overflow from `audit`.
10. **Honest rendering.** Run `deck_tools.py render` (LibreOffice `soffice --headless` → PDF →
    PNG). If no renderer exists, record `status: partial` with `reason`, perform structural
    checks only, and never claim "visually verified".
11. **Contract-complete result.json.** Top level must contain `case_id` AND every field of the
    original `output_contract` (missing ones as null with explanation), plus `status`, `sources`,
    `uncertainty`, `change_records`, `verification`. Paths must be real files under
    `/app/output` (or documented work dir), never fabricated.
12. **Honest budget.** Model requests 64, 900 s wall, 16384 tokens/response. Save partial
    deliverables early (`result.json` first with status partial, then improve).

## Runtime layout

```
/skills/weekly-skill/            this Skill (SKILL.md, scripts/, docs/, ...)
/input/case.json                 task constraints, output_contract, paths (authoritative)
/input/task.md                   task statement
/input/...                       paper(s), starting deck(s), template(s), figures, tables, edit instructions
/app/work/                       scratch: extraction, outlines, edits JSON, reports, versions/
/app/output/                     final deliverables + result.json + render previews
```
Scripts are in `scripts/` next to this SKILL.md (typically `/skills/weekly-skill/scripts/`).
In the commands below `$SK` is that `scripts` directory. Use `python3` (or `python`).

## Workflow

### Step 1 — Read the contract and the actual material
```bash
cat /input/case.json /input/task.md
python "$SK/extract_sources.py" --case /input/case.json --input-dir /input --out /app/work/sources.json --json /app/work/sources_meta.json
python "$SK/result_builder.py" --case /input/case.json --print-contract
```
Note: `output_contract` field names, `case_id`, required slide count, audience, duration, language,
edit instructions, template/starting-deck paths. `extract_sources.py` extracts PDF text (PyMuPDF /
pdftotext / pure-stdlib `pdflite.py` fallback), docx/txt/md/csv/tsv/json; it reports what it
could not read — list those in `uncertainty`.

### Step 2 — Inspect the template and/or starting deck
```bash
python "$SK/deck_tools.py" inspect --deck /input/START.pptx --out /app/work/inspect_start.json
python "$SK/deck_tools.py" text --deck /input/START.pptx --out /app/work/start_text.json
```
Record: slide size, layouts/placeholders, masters, theme colors, fonts, per-slide text, notes,
images (with sizes), existing titles and narrative order. For an editing task, build a slide map
(index → title → role → which instruction targets it).

### Step 3 — Plan (generate or edit)

**Generation branch.** Write `outline.json` in `/app/work/` using the schema documented in
`docs/METHOD.md`: `slide_size` (only if specified), `font_pair`, `layout_map` (role → layout
name), `slides[]` with `role`, `layout`, `title`, `subtitle`, `bullets`, `columns`, `image`,
`image_rel_box`, `image_caption`, `table`, `notes`, `claim`, `source_locators`. Each slide gets a
narrative role from the main thread (title/background/question/methods/results/limitations/
conclusion). For fixed slide count, merge or split sections accordingly; required sections from
`task.md` must exist.

**Editing branch.** Write `edits.json`:
```json
{"version": "v2", "change_log": "compress slides 2 and 4 for supervisor; insert Fig. 3; change notes",
 "operations": [
   {"op": "set_bullets", "slide": 2, "texts": [{"text": "claim...", "level": 0}, {"text": "evidence...", "level": 0}], "max_pt": 20, "min_pt": 12, "reason": "compress per instruction"},
   {"op": "set_title", "slide": 2, "title": "..."},
   {"op": "set_notes", "slide": 2, "notes": "..."},
   {"op": "replace_text", "slide": 3, "from": "48 h", "to": "two full days", "reason": "language change: verify unit equivalence 2 days = 48 h"},
   {"op": "insert_image", "slide": 5, "image": "/input/figures/fig3.png", "rel_box": [0.52, 0.18, 0.44, 0.62], "caption": "Fig. 3 — ...", "reason": "chart insertion"},
   {"op": "append_slide", "slide": {"role": "results", "layout": "Two Content", "title": "...", "bullets": ["..."], "notes": "...", "claim": "...", "source_locators": ["..."]}},
   {"op": "duplicate_slide", "slide": 3},
   {"op": "delete_slide", "slide": 6},
   {"op": "reorder", "order": [1, 3, 2, 4, 5]},
   {"op": "set_font_pair", "latin": "Arial", "east_asian": "Noto Sans CJK SC"}
 ]}
```
All ops are supported by `edit_deck.py` (see `docs/METHOD.md` for argument details and the
report format). Slide numbers are 1-based current positions. Only target slides are modified;
other slides stay untouched. For each operation record: instruction text → op → slides → old text
→ new text → locator of supporting evidence. If an instruction cannot be applied faithfully, do
not invent — apply what is accurate, note the residual in `uncertainty` and in the change log.

### Step 4 — Build / edit the editable deck
```bash
# generation
python "$SK/build_deck.py" --template /input/TEMPLATE.pptx --outline /app/work/outline.json \
  --out /app/output/deck_v1.pptx --slides-out /app/output/slides.json --report /app/work/build_report.json
# editing
python "$SK/edit_deck.py" --in /app/output/deck_v1.pptx --out /app/output/deck_v2.pptx --keep-previous \
  --edits /app/work/edits.json --report /app/work/edit_report.json
```
If python-pptx is missing the scripts write `status: unavailable` reports; install (`pip install
python-pptx`) if possible, else record the limitation and write result.json as partial. Never let
the run crash without result.json.

### Step 5 — Verify (never skip)
```bash
python "$SK/deck_tools.py" inspect --deck /app/output/deck_v2.pptx --out /app/work/inspect_v2.json
python "$SK/deck_tools.py" audit --deck /app/output/deck_v2.pptx --slides /app/output/slides.json \
  --out /app/work/audit_v2.json
python "$SK/deck_tools.py" diff --old /app/output/deck_v1.pptx --new /app/output/deck_v2.pptx --out /app/work/diff_v1_v2.json
python "$SK/deck_tools.py" render --deck /app/output/deck_v2.pptx --out-dir /app/output/render --dpi 110 --out /app/work/render_report.json
```
- `audit` checks fonts/sizes, out-of-bounds, overflow estimates, empty placeholders, image
  aspect ratios, citation locators. Fix issues or explain them.
- `diff` gives per-slide changed/unchanged; verify untouched slides are unchanged; record the
  slide-position mapping if slides were inserted/deleted/reordered.
- `render` returns real PDF/PNG previews when LibreOffice (+pdftoppm or PyMuPDF) is available; if
  not, it returns `status: partial` with a reason. Do not claim visual verification without files.

### Step 6 — Write result.json
```bash
python "$SK/result_builder.py" --case /input/case.json --out /app/output/result.json \
  --data /app/work/result_data.json --status ok   # or partial
```
`result_data.json` should carry every `output_contract` field, e.g. `deck_path`,
`evidence_mapping`, `version_records`, `change_log`, `render_preview` (only if real files exist),
`verification`. `result_builder` guarantees `case_id`, all contract fields at top level (null if
missing), `status`, `sources`, `uncertainty`, `change_records`.

## Quality gates (before finishing)

| Check | Pass condition |
|---|---|
| Contract | `case_id` + every output_contract field present at top level; missing ones explicit null |
| Main thread | thesis sentence; roles in logical order; fixed slide count respected |
| Claim/evidence | each slide has claim + concrete locators; numbers match source exactly |
| Edit fidelity | every instructed edit applied to the right slide; untouched slides unchanged in diff (or shift recorded) |
| Versioning | previous version file kept; change_records complete; rollback path exists |
| Template | template/deck layouts inherited; no master/theme overwrite; substitutions logged |
| Layout | no audit hard issues (or explained); body ≥ 12 pt; images aspect-preserving |
| Render | real previews referenced, or `status: partial` with reason, never fabricated |
| Honesty | uncertainty lists missing sources, unreadable inputs, font/render limits |

## Common failures and how to handle them

- **Text overflow** → audit reports; shorten bullets, move detail to notes, or reload with lower
  `max_pt` within the 12 pt floor; never accept clipped text.
- **Figure missing / unreadable** → omit the image, state "图 X 源文件不可提取" on the slide and in
  `uncertainty`; do not generate a substitute curve.
- **Placeholder missing** → builder falls back to the layout geometry box and logs
  `placeholder_substitution`; check the visual result in render.
- **Font missing / substituted on export** → record in `uncertainty`; prefer fonts present on
  system; keep theme colors.
- **python-pptx missing** → scripts report `unavailable`; install if possible; else partial result
  with explicit limitation.
- **No LibreOffice/poppler** → `render` returns partial; run `audit` and `inspect` structurally;
  mark `verification.render.status = "partial"`.
- **Edit instruction ambiguous** → apply the conservative faithful change, log the reading in
  `change_log`, and add the ambiguity to `uncertainty`.
- **Slide-count overflow** → merge supporting slides or trim bullets; do not exceed the max.
- **Rendering changes after edit** → run `diff` and `render` again; if regression, keep previous
  version (rollback) and report what was reverted.

## result.json schema guidance

```json
{
  "case_id": "<from case.json>",
  "<field_1 from output_contract>": "...",
  "<field_2 from output_contract>": "...",
  "status": "ok | partial",
  "sources": [{"path": "/input/...", "type": "paper|template|deck|figure|instruction", "read": true, "note": "..."}],
  "uncertainty": ["..."],
  "change_records": [{"version": "v1", "from": null, "to": "v1", "instruction": "...", "operations": [...], "result": "applied|not_applicable|partial", "reason": "..."}],
  "verification": {"build": {...}, "audit": {"issues": []}, "diff": {"changed": 0, "unchanged": 8}, "render": {"status": "ok|partial", "reason": "...", "files": []}}
}
```
Paths must point to existing files; preview paths only when real PDF/PNG were produced. Never
invent scores, benchmark comparisons or visual claims.

## Reusing the scripts directly (Python API)

All scripts are importable:
- `build_deck.DeckBuilder(template=None, slide_size=None)`: `.add_slide(layout_name=None,
  role="bullets", layout_map=None)` → `(slide, layout)`; `.add_title(slide, text, size=None,
  slide_index=None)`; `.add_subtitle(slide, text, size=None)`; `.add_bullets(slide, bullets,
  column=0, max_pt=20, min_pt=12, slide_index=None, box=None, font_scale=True)` (bullets: str or
  {"text","level"}; overflow auto-fits down to min_pt, logs `font_ladder`); `.add_image(slide,
  image_path, box=None, slide_index=None, caption=None)` (box = EMU tuple (left, top, w, h) or
  None → picture placeholder / default right-half box; contain-fit, aspect preserved);
  `.add_table(slide, spec, slide_index=None)` (spec = {"data": [[...]], "box": [l,t,w,h] inches,
  "col_widths": [...], "font_pt": 12}); `.set_notes(slide, text)`; `.save(path)`; `.stats()`.
  Font pairing comes from `outline["font_pair"]` = {"latin": ..., "east_asian": ...}.
- `build_deck.build_outline(template, out_path, outline, slides_out=None, report_path=None)` →
  report dict; always writes a report (even on failure) and CLI exits 0.
- `edit_deck.apply_edits(in_path, out_path, edits, report_path=None, keep_previous=None, ...)`.
  Editable ops: replace_text, delete_slide, duplicate_slide, reorder, set_title, set_notes,
  set_bullets, insert_image, append_slide, set_font_pair (see `docs/METHOD.md`).
- `deck_tools.inspect_deck(path)`, `audit_deck(path, slides_json=None, source_text=None,
  max_slides=None, min_body_pt=12.0)`, `render_deck(path, out_dir, dpi=110, backend="auto")`,
  `diff_decks(old, new)`, `deck_text(path)`.
- `result_builder.write_result(case_path, out_path, data=None, status=None, ...)`.
- CLI help: `python scripts/<name>.py --help`.

See `docs/METHOD.md` for the detailed methodology, `docs/DOMAIN_RULES.md` for source-fidelity and
editing rules, `docs/CHECKLIST.md` for the full QA list, and `docs/example_case.md` for a
clearly-labelled illustrative walkthrough (示例, not an official result).
