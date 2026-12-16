---
name: ppt-academic-template-adaptation
description: Adapt academic presentations to a supplied .pptx template and format contract. Inspects real masters, layouts, placeholders, theme colors, fonts and slide geometry; maps content types to layouts; substitutes missing placeholders; enforces layout bounds, font-size ladders, bilingual CJK/Latin font pairing, theme colors, aspect-ratio figure scaling and batch consistency (title position, footer, page numbers, margins, font hierarchy); verifies export fidelity (font embedding/substitution, images, notes) with real render previews or honest partial; records per-page diffs, source locators, version and change records; writes a contract-complete result.json. Use when a case provides a source paper / material and/or deck plus a target template (or format spec) and an output_contract asking for an editable, template-conformant presentation, layout/consistency report, render/version records, status, sources and uncertainty.
---

# Academic Presentation Template and Layout Adaptation

A Skill for migrating or building academic slides **inside a real supplied template**: inherit the
actual master/layout/placeholder structure, fit content to the layout geometry, apply the format
contract (fonts, size ladder, theme colors, figure scaling, footer/page numbers, margins) across
every slide consistently, and verify export fidelity. Never "re-skin" by overwriting masters.

Read this file fully, then read the actual case files. This Skill never contains answers to the
hidden cases.

## When to use this Skill

Use when the task is any of:
- **Template application**: given a paper/material (and/or an existing deck) plus a target
  `.pptx` template, produce a deck that truly inherits the template's masters/layouts/placeholders.
- **Format migration**: move an existing deck to a new template / new format spec while keeping
  content and evidence intact.
- **Layout adaptation**: fix overflow, long titles, multi-figure layouts, large tables, cross-page
  consistency; establish an explainable font-size/spacing ladder.
- **Font/color compliance**: bilingual Latin/CJK pairing, font hierarchy, theme colors vs accent
  colors, contrast and print readability, missing-font fallback reporting.
- **Figure adaptation**: scale/crop figures to containers preserving aspect ratio, keep axes and
  legends legible, unify figure numbering and body references, mixed vector/bitmap handling.
- **Batch consistency & export**: apply rules to all slides (footer, page number, title position,
  margins, font hierarchy) and check file integrity + export fidelity.

Do not use for: inventing paper conclusions, re-plotting data not in the source, or designing a
template from scratch unless explicitly asked.

## Hard rules (non-negotiable)

1. **Read actual inputs first.** Open `/input/case.json` and `task.md` fully, then inspect every
   supplied paper, source deck, target template, format spec, figure and table in `/input`.
   Use `extract_sources.py` for documents and `deck_tools.py inspect` for decks. Never assume
   content or template structure from labels or the challenge title.
2. **Never fabricate.** No invented numbers, units, results, citations, figures, curves, font
   names or template elements. Every number on a slide traces to a locator (section / figure /
   table / page / quote). Ambiguity or unreadable input goes to `uncertainty`, not into content.
3. **Real template inheritance.** The output deck must derive from the supplied template (or the
   starting deck when adapting it): use its `slide_layouts`/placeholders via python-pptx; never
   overwrite or recreate the master, theme colors, footer rules or slide size. Inspect before
   deciding; if the template has no matching layout/placeholder, record
   `placeholder_substitution` / `layout_substitution` and explain.
4. **One claim per slide with a role.** Each slide has `claim` + `role` (title / background /
   question / methods / results / limitations / conclusion / summary / content-type such as
   figure / table / two-column). Bullets ≤ 5, phrases not paragraphs.
5. **Per-slide evidence mapping.** Every slide's evidence JSON carries concrete
   `source_locators` (e.g., `Fig. 3b`, `Table 2`, `Section 4.1, p.7`, `quote: "..."`). Adapted
   slides record both what changed and which locator backs the content.
6. **Layout bounds and font ladder.** Respect the template's slide size and each layout's
   placeholder geometry; estimate text widths (CJK ≈ 1em, Latin ≈ 0.5em), auto font ladder
   (e.g., body 20→18→16→14→12 pt; title 28→24→20 pt), bounded by `min_pt` (never shrink body
   below 12 pt to make it fit). If content still overflows, cut/merge content or move detail to
   notes — do not accept clipped/off-slide text.
7. **Fonts and colors.** Set a bilingual font pair (`east_asian` + `latin`) where the template
   permits; prefer fonts likely present (Noto Sans CJK SC / Source Han Sans, Arial, Liberation)
   and report missing-font substitution risk in `uncertainty`. Inherit theme colors; do not
   recolor arbitrarily; accent colors only when the format spec or template allows.
8. **Figure adaptation.** Scale every figure **proportionally** (contain-fit) inside its container;
   never stretch or crop away axes, legends or captions. Preserve figure/table numbers and caption
   conditions. Mixed vector/bitmap: prefer lossless original; if a source figure is unavailable,
   state the gap instead of generating a substitute.
9. **Batch consistency.** Apply format rules across all slides, not just the first few: title
   position/size, margins, footer/page-number presence (only if the template defines them),
   font hierarchy, bullet indentation and figure caption style. Verify with `audit` + `diff`.
10. **Honest export verification.** Run `deck_tools.py render` (LibreOffice `soffice --headless`
    → PDF → PNG). Report font embedding/substitution, image loss, notes retention and per-page
    diff. If no renderer is available, record `status: partial` with reason and never claim
    visual verification.
11. **Contract-complete result.json.** Top level must include `case_id` AND every field of the
    original `output_contract` (missing ones as null with explanation) plus `status`, `sources`,
    `uncertainty`, `change_records`, `verification`, `page_diffs` / `layout_report` when useful.
    Paths must be real files under `/app/output` (or documented work dir).
12. **Honest budget.** Model requests 64, 900 s wall, 16384 tokens/response. Save partial
    deliverables early (`result.json` with status partial), then improve.

## Runtime layout

```
/skills/weekly-skill/            this Skill (SKILL.md, scripts/, docs/, ...)
/input/case.json                 constraints, output_contract, paths (authoritative)
/input/task.md                   task statement
/input/...                       paper(s), source deck(s), TARGET TEMPLATE, format spec, figures, tables
/app/work/                       scratch: extraction, inspection, outlines, edits, reports, versions/
/app/output/                     final deliverables + result.json + render previews
```
`$SK` below = the `scripts/` directory next to this SKILL.md (typically
`/skills/weekly-skill/scripts/`). Use `python3` (or `python`).

## Workflow

### Step 1 — Read the contract and all material
```bash
cat /input/case.json /input/task.md
python "$SK/extract_sources.py" --case /input/case.json --input-dir /input --out /app/work/sources.json --json /app/work/sources_meta.json
python "$SK/result_builder.py" --case /input/case.json --print-contract
```
Note: `case_id`; output_contract field names; target template path; source deck/paper paths;
format spec (fonts, colors, margins, size ladder, footer/page-number rules, figure rules);
fixed audience/time/slide count; full-source and uncertainty rules.

### Step 2 — Inspect the template and the source deck (mandatory before authoring)
```bash
python "$SK/deck_tools.py" inspect --deck /input/TEMPLATE.pptx --out /app/work/inspect_template.json
python "$SK/deck_tools.py" inspect --deck /input/SOURCE.pptx --out /app/work/inspect_source.json   # if given
python "$SK/deck_tools.py" text --deck /input/SOURCE.pptx --out /app/work/source_text.json         # if given
```
From `inspect_template.json` record: slide size; masters; every layout name; each layout's
placeholder types (title/body/object/subtitle/date/footer/slide number/picture) with geometry
(left/top/width/height); theme colors; theme fonts; sample slides (if the template carries
example pages that must be kept or removed).

### Step 3 — Map content types to layouts and plan the fit
Write `/app/work/layout_plan.json` (and/or embed in outline):
```json
{
  "slide_size": [13.333, 7.5],
  "font_pair": {"latin": "Arial", "east_asian": "Noto Sans CJK SC"},
  "layout_map": {"title": "Title Slide", "section": "Section Header", "bullets": "Title and Content",
                  "two_content": "Two Content", "picture": "Two Content", "table": "Title Only", "blank": "Blank"},
  "font_ladder": {"body_max": 20, "body_min": 12, "title_max": 28, "title_min": 20},
  "substitutions": [{"content_type": "picture", "preferred": "Picture with Caption", "used": "Title Only", "reason": "template lacks picture placeholder; inserted image in layout geometry box"}],
  "format_rules": {"margins_in": [0.6, 0.5, 0.6, 0.5], "footer": "inherit", "page_number": "inherit", "theme_colors": "inherit"}
}
```
Map content types to the **closest real layout** in the template; when the ideal placeholder is
absent, choose the best available layout and use its geometry for a fallback text/picture box,
recording the substitution and reason. Never edit the master to add placeholders.

### Step 4 — Author / adapt content
- **From paper (build)**: write `outline.json` (schema in `docs/METHOD.md`): `slide_size` (only
  if spec demands), `font_pair`, `layout_map`, `slides[]` with `role`, `layout`, `title`,
  `subtitle`, `bullets`, `columns`, `image`, `image_rel_box`, `image_box`, `image_caption`,
  `table`, `notes`, `claim`, `source_locators`. Each slide: one claim, ≤5 bullets, concrete
  locators; keep required sections (title/background/question/methods/results/limitations/
  conclusion) subject to the fixed slide count.
- **From an existing deck (migrate)**: build the target outline from the source deck (per-slide
  title/bullets/notes/claim/locators), or edit the source deck in place using `edit_deck.py`
  operations. Preserve all facts/numbers/units/figure numbers; record slide→slide mapping and
  per-page diff.
- **Format spec**: apply the spec's fonts/size ladder/colors/margins; where the spec conflicts
  with the template master, follow the spec only if task.md says it overrides the template and
  record the decision; otherwise inherit the template and note the conflict.

### Step 5 — Build the templated deck
```bash
python "$SK/build_deck.py" --template /input/TEMPLATE.pptx --outline /app/work/outline.json \
  --out /app/output/deck.pptx --slides-out /app/output/slides.json --report /app/work/build_report.json
# targeted fixes or migration edits:
python "$SK/edit_deck.py" --in /app/output/deck.pptx --out /app/output/deck_v2.pptx --keep-previous \
  --edits /app/work/edits.json --report /app/work/edit_report.json
```
`build_deck.py` opens the template with python-pptx, removes template sample slides, adds slides
from the template's layouts, writes placeholder text (not master), applies `layout_map` and
role aliases, contain-fits images to their boxes (aspect preserved), auto-fits bullets with the
font ladder, sets notes, and logs `placeholder_substitution` / `layout_substitution` /
`font_ladder`. If python-pptx is missing it writes `status: unavailable` reports. Never build
from a blank default when a template is supplied.

### Step 6 — Verify batch consistency, layout and export fidelity
```bash
python "$SK/deck_tools.py" inspect --deck /app/output/deck.pptx --out /app/work/inspect_out.json
python "$SK/deck_tools.py" audit --deck /app/output/deck.pptx --slides /app/output/slides.json \
  --out /app/work/audit.json
python "$SK/deck_tools.py" diff --old /input/SOURCE.pptx --new /app/output/deck.pptx --out /app/work/diff.json   # if migrating
python "$SK/deck_tools.py" render --deck /app/output/deck.pptx --out-dir /app/output/render --dpi 110 --out /app/work/render_report.json
```
- `inspect_out`: confirms every slide's `layout` comes from the template, theme colors/fonts
  inherited, notes present, images sized.
- `audit`: fonts/sizes below `min_body_pt`, out-of-bounds shapes, estimated text overflow,
  empty placeholders, image aspect distortion, citation locator presence. Fix issues by content
  edit / font-ladder reload / layout re-choice; never by shrinking below 12 pt.
- `diff`: for migration, verify content changes per slide; record page diffs. For white-box
  template application, record which source slides map to which output slides.
- `render`: real PDF/PNG previews when LibreOffice (+pdftoppm or PyMuPDF) exists; inspect for
  font substitution, overflow, image clipping, notes. Missing renderer → `status: partial` with
  reason; never claim visual verification without files.

### Step 7 — Write result.json
```bash
python "$SK/result_builder.py" --case /input/case.json --out /app/output/result.json \
  --data /app/work/result_data.json --status ok   # or partial
```
`result_data.json` carries every `output_contract` field, e.g. `deck_path`, `evidence_mapping`,
`layout_report`, `consistency_report`, `render_preview` (only if real files exist),
`version_records`, `verification`. `result_builder` guarantees `case_id`, all contract fields at
top level (null if missing), `status`, `sources`, `uncertainty`, `change_records`.

## Quality gates (before finishing)

| Check | Pass condition |
|---|---|
| Contract | `case_id` + every output_contract field present at top level; missing ones explicit null |
| Template | slide size, masters, layouts, placeholders, theme colors/fonts inherited from the supplied template (verified by `inspect_out`); no master overwrite |
| Mapping | every content type uses a real template layout or a logged substitution with reason |
| Content | one claim per slide; ≤5 bullets; numbers/units/figure numbers match source; locators concrete |
| Fit | no audit hard issues; body ≥ 12 pt; font ladder logged; no overflow/out-of-bounds; slide count respected |
| Figures | aspect distortion ≈ 0; axes/legends/captions visible; numbering consistent with references |
| Consistency | title position/size, margins, font hierarchy, footer/page-number rules applied across all slides (or template-defined defaults preserved) |
| Fonts/colors | bilingual pair set (or missing-font risk recorded); theme colors preserved |
| Export | real previews referenced, or `status: partial` with reason; font/image/notes fidelity reported |
| Honesty | uncertainty lists missing sources, substitutions, unreadable inputs, font/render limits |

## Common failures and how to handle them

- **Template lacks a needed layout/placeholder** → pick closest real layout, use its geometry
  box for the missing element, log `layout_substitution`/`placeholder_substitution` with reason;
  do not duplicate the master or add placeholder types by editing `slideMaster`.
- **Text overflows its box/layout** → audit reports estimated overflow; reload with lower
  `max_pt` within the 12 pt floor; shorten bullets; move detail to notes; never accept clipping.
- **Long title** → title font ladder 28→24→20; if still too long, shorten title keeping claim.
- **Multi-figure / large table** → place in `two_content` or `title_only` layout with explicit
  boxes; scale figures proportionally; reduce table font to ≥12 pt or split table across slides.
- **Font missing / substituted on export** → prefer available fonts; record substitution risk in
  `uncertainty`; do not install unknown fonts or fake embedding.
- **Theme colors not applied** → inherit from template; if a spec overrides, apply and log.
- **Image aspect distortion** → `audit` flags; re-add via contain-fit (`add_image` does this).
- **python-pptx missing** → scripts report `unavailable`; install if possible; else partial result
  with explicit limitation.
- **No LibreOffice/poppler** → `render` returns partial; run `audit`/`inspect`; mark
  `verification.render.status = "partial"`.
- **Template carries example slides** → builder removes them; if the task requires keeping a
  cover/master slide, re-add explicitly and record it.
- **Format spec conflicts with template** → follow task precedence; record decision in
  `change_records` / `uncertainty`.

## result.json schema guidance

```json
{
  "case_id": "<from case.json>",
  "<field_1 from output_contract>": "...",
  "<field_2 from output_contract>": "...",
  "status": "ok | partial",
  "sources": [{"path": "/input/...", "type": "paper|source_deck|template|format_spec|figure", "read": true, "note": "..."}],
  "uncertainty": ["..."],
  "change_records": [{"version": "v1", "from": "template|source", "to": "deck", "action": "...", "result": "applied|partial", "reason": "..."}],
  "verification": {
    "inspect": {"template_masters": 1, "layouts_used": ["Title Slide", "Title and Content"], "theme_colors_inherited": true},
    "audit": {"issues": []},
    "diff": {"changed": 0, "unchanged": 8},
    "render": {"status": "ok|partial", "reason": "...", "files": []}
  }
}
```
Paths must point to existing files; preview paths only when real PDF/PNG were produced. Never
invent scores or visual claims.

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
- `edit_deck.apply_edits(in_path, out_path, edits, report_path=None, keep_previous=None, ...)`:
  replace_text, delete_slide, duplicate_slide, reorder, set_title, set_notes, set_bullets,
  insert_image, append_slide, set_font_pair.
- `deck_tools.inspect_deck(path)`, `audit_deck(path, slides_json=None, source_text=None,
  max_slides=None, min_body_pt=12.0)`, `render_deck(path, out_dir, dpi=110, backend="auto")`,
  `diff_decks(old, new)`, `deck_text(path)`.
- `result_builder.write_result(case_path, out_path, data=None, status=None, ...)`.
- CLI help: `python scripts/<name>.py --help`.

See `docs/METHOD.md` for the detailed methodology, `docs/DOMAIN_RULES.md` for template/layout
rules, `docs/CHECKLIST.md` for the full QA list, and `docs/example_case.md` for a
clearly-labelled illustrative walkthrough (示例, not an official result).
