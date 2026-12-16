---
name: ppt-paper-to-academic-deck
description: Turn a research paper (or supplied研究材料) into a traceable, editable academic slide deck. Covers main-thread extraction, per-slide claims, a page-level evidence map (figure/table/section/page/quote locators), speaker notes, audience/time/slide-count constraints, template inheritance, layout/overflow control, number/figure consistency checks, render previews, and a contract-complete result.json. Use when a case provides a paper/material, an optional .pptx template, an audience/time/slide-count budget, and an output_contract asking for an editable presentation, per-slide evidence mapping, render/version records, status, sources and uncertainty.
---

# From Research Paper to Academic Presentation

A Skill for converting a continuous paper into a **page-level, defensible academic talk**: one claim per
slide, every claim tied to a concrete locator in the paper, laid out inside a real template, with speaker
notes that explain rather than repeat, an editable `.pptx`, an evidence map, and honest verification.

Read this file fully, then read the case files. This Skill never contains answers to the hidden cases.

## When to use this Skill

Use when the case gives a paper/material (PDF, DOCX, TXT, Markdown, or JSON-embedded text), optionally a
`.pptx` template, and constraints such as **audience, talk length, slide-count limit, language, required
sections**, and asks for an editable presentation plus a per-slide evidence map and a `result.json` with
`case_id` and all `output_contract` fields.

Not for: generating new scientific results, plotting new data, or writing a literature review. Never
fabricate numbers/figures that are not in the source.

## Hard rules (read first)

1. **Read the actual case before doing anything.** Read `/input/case.json` and `/input/task.md` first;
   inventory `/input/` recursively. Extract the `output_contract` field names, `case_id`, audience, time,
   slide-count limit, language, template path and required sections from the actual files, not from
   assumptions or from this Skill's example. Actual input content is the only source of truth.
2. **Never fabricate or rewrite facts.** Every number, unit, method name, figure/table number, citation
   and conclusion on a slide must be traceable to the source. Do not round or "clean up" numbers, do not
   present a schematic as experimental data, do not attribute others' results to this paper. If a value
   is not in the source, omit it or mark it explicitly as unavailable in `uncertainty`.
3. **No invented visual verification.** Only claim "rendered and checked" if a real PDF/PNG exists on
   disk and you inspected it (or the script reported it). If LibreOffice/PowerPoint is unavailable,
   record `status: "partial"` (or your contract's equivalent), say what could not be checked, and rely
   on structural checks (`deck_tools.py audit`) instead.
4. **Template inheritance.** If a template `.pptx` exists, build from that file (`build_deck.py
   --template`). Use its real layouts and placeholders; never rewrite the slide master, theme or
   background. Substitutions when a placeholder is missing must be reported.
5. **Per-slide locators.** Every content slide in the evidence map needs at least one concrete locator
   (e.g. `Sec. 2.2`, `Fig. 3`, `Table 1`, `p. 6`, or a short verbatim quote) that exists in the source.
6. **Slide budget is a ceiling, not a target.** Never exceed the slide count or time budget from the
   case. If forced to cut, drop supporting detail, never the main-thread pages (question, method, key
   result, limitation/conclusion).
7. **Keep raw inputs untouched.** All work under `/app/work`; final deliverables under `/app/output`.
   Write versioned copies (`deck_v1.pptx`, `deck_v2.pptx`, keep previous with `--keep-previous`).
8. **Result contract.** `/app/output/result.json` must contain `case_id` and **all output_contract
   fields at top level** (use `result_builder.py`), plus honest `status`, `sources`, `uncertainty`,
   `change_records`. A `null` for a contract field the case asked for is honest only when recorded in
   `uncertainty`; prefer a real value.
9. **Scripts never crash the run.** Wrap calls; if a script is missing/dependencies absent, record the
   failure in evidence/uncertainty and still write `result.json`. Exit codes of helper scripts are not
   the deliverable; the files under `/app/output` are.

## Runtime layout & budgets

- Skill lives at `/skills/weekly-skill` (scripts in `/skills/weekly-skill/scripts/`). The Harness runs
  on 3 hidden fixed cases; inputs `/input/case.json` + `/input/task.md`; work in `/app/work`.
- Budgets: 64 model requests, 900 s, 16384 tokens per response. Save a valid partial `result.json`
  early (after the outline stage), then improve incrementally.
- Language: follow the case (default English; switch to the source language if the case audience is in
  another language). Speaker notes may match the slide language.
- Python: `python3` (fallback `python`) with `python-pptx` preferred. Install if allowed:
  `pip install python-pptx pdfplumber pymupdf` (offline → use bundled `pdflite.py` for PDF text).
  Set `PYTHONDONTWRITEBYTECODE=1` so no `__pycache__` is written into the skill directory.

## Workflow (do these in order; keep artifacts per step under `/app/work`)

### Step 1 — Inventory & extract sources
```bash
export PYTHONDONTWRITEBYTECODE=1
python /skills/weekly-skill/scripts/extract_sources.py \
  --case /input/case.json --input-dir /input \
  --out /app/work/source_text.txt --json /app/work/source_report.json
```
- `extract_sources.py` reads PDF (PyMuPDF/pdftotext or pure-stdlib `pdflite.py`), DOCX, PPTX, TXT/MD/JSON
  and summarises `case.json` constraints. Read the report: which files parsed, which failed (scanned PDF
  → no text layer, encrypted, missing). Missing source text is recorded in `uncertainty`; do not invent
  content. Copy/extract template `.pptx` (path from `case.json`/`task.md`) into `/app/work/`.
- Also list figures embedded in the PDF (`pdfimages`, PyMuPDF `page.get_images`) or supplied as files;
  note which are real data figures vs schematic. Never redraw a data figure by hand; crop the original
  when a figure is needed (keep caption/number with it).

### Step 2 — Main-thread extraction (thinking, not a script)
Produce `/app/work/thread.json` (or notes) answering:
- **Research question/gap**: what problem the paper addresses and why existing work is insufficient.
- **Core approach**: the method in 2–4 steps, with the key idea that distinguishes it.
- **Key evidence**: the 2–4 strongest results (numbers, units, conditions, comparison baselines,
  uncertainty/error bars/sample sizes if stated).
- **Limitations/conditions**: what the authors themselves say, or clearly implied (scope of validation,
  assumptions, missing baselines). Label anything you infer as inference.
- **Main thread in one sentence** (the "so what") — the deck must support it.

### Step 3 — Slide plan under audience/time/count constraints
Build an outline JSON for `build_deck.py` (`/app/work/outline.json`):
```json
{
  "slide_size": [13.333, 7.5],
  "font_pair": {"latin": "Arial", "east_asian": "Noto Sans CJK SC"},
  "slides": [
    {"role": "title", "layout": "Title Slide", "title": "...", "subtitle": "...",
     "notes": "...", "claim": "...", "source_locators": ["Title", "Abstract"]},
    {"role": "bullets", "layout": "Title and Content", "title": "...",
     "bullets": ["...", {"text": "...", "level": 1}], "notes": "...",
     "claim": "...", "source_locators": ["Sec. 1", "Table 1"]},
    {"role": "picture", "layout": "Title Only", "title": "...",
     "image": "/app/work/fig2.png", "image_rel_box": [0.05, 0.2, 0.55, 0.68],
     "bullets": ["图注：Fig. 3 ..."], "notes": "...", "claim": "...",
     "source_locators": ["Fig. 3, p.5"]}
  ]
}
```
Rules for the outline:
- **Required sections** (unless the case says otherwise): title → background/question → approach →
  key results (1–2 slides) → limitations/caveats → conclusion/takeaway. Adapt section names to the
  paper's own structure (e.g. theory papers: problem → formulation → key result/theorem → validation).
- **One claim per slide**: the slide `title` should state the point (short, ≤ ~60 Latin chars /
  ~24 CJK chars), not a section label. `claim` is the single defensible assertion.
- **Information density**: ≤ 5 top-level bullets, each ≤ ~20 Latin words / ~28 CJK chars, plus at most
  2 sub-bullets. Details belong in `notes` and the evidence map, not on the slide.
- **Notes** explain mechanism, transition, what to emphasize, and what to say if asked; they must not
  just repeat the bullets. 2–5 sentences per slide.
- **Evidence map** (`source_locators`) for each slide; pull locators from the actual text (the section
  headings, figure/table captions, page numbers if the PDF parser gives them).
- **Audience calibration** (from the case): e.g. experts → precise methods/numbers; broad audience →
  motivation, plain-language takeaway; reviewers → limitations and baselines up front.
- **Slide-count/time budget**: 1 slide ≈ 1–1.5 min; leave room for title and closing. Never exceed max.
  Save the outline to `/app/work/outline.json` and a rendered version of the outline to `/app/work/outline.md`.

### Step 4 — Build the deck with template inheritance
```bash
python /skills/weekly-skill/scripts/build_deck.py \
  --outline /app/work/outline.json --out /app/output/deck_v1.pptx \
  --template /app/work/template.pptx \
  --slides-out /app/work/slides.json --report /app/work/build_report.json
```
- If `--template` is omitted, the default python-pptx template is used; check whether the case
  REQUIRES a template. When the template has no matching layout name, `build_deck.py` falls back to the
  best-scoring layout and records `layout_substitution` in the report — mention such substitutions in
  `uncertainty` if they change the intended design.
- Placeholder missing: the builder adds a geometry-matched textbox and logs `placeholder_substitution`.
- Overflow: auto font-size ladder down to `min_pt` (default 12); if still overflowing the report warns.
- Images: `contain` scaling — never stretched.
- Notes are written into `slide.notes_slide`.
- If the case asks for a **starting deck to edit/adapt** (starting `.pptx`), skip building from scratch
  and go to `edit_deck.py` (Step 5).

### Step 5 — Edit / iterate (when the case requires edits or a starting deck)
Use `edit_deck.py` with an operations JSON (`/app/work/edits.json`):
```json
{"version": "v2", "change_log": "compress to 8 slides for 10-min talk",
 "operations": [
   {"op": "replace_text", "from": "old", "to": "new"},
   {"op": "replace_text", "from": "old", "to": "new", "slide": 3},
   {"op": "set_title", "slide": 2, "text": "..."},
   {"op": "set_bullets", "slide": 2, "texts": ["...", "..."]},
   {"op": "set_notes", "slide": 2, "text": "..."},
   {"op": "delete_slide", "slide": 5},
   {"op": "duplicate_slide", "slide": 2},
   {"op": "reorder", "order": [1, 2, 4, 3]},
   {"op": "insert_image", "slide": 3, "image": "/app/work/fig.png",
    "rel_box": [0.55, 0.2, 0.4, 0.6], "caption": "Fig. 2 ..."},
   {"op": "append_slide", "slide": { "...same schema as outline item..." }},
   {"op": "set_font_pair", "latin": "Arial", "east_asian": "Noto Sans CJK SC"}
 ]}
```
```bash
python /skills/weekly-skill/scripts/edit_deck.py \
  --in /app/output/deck_v1.pptx --out /app/output/deck_v2.pptx \
  --edits /app/work/edits.json --report /app/work/edit_report.json \
  --keep-previous /app/output/deck_v1_previous.pptx
```
- `slide` numbers are **1-based**; omitted `slide` on `replace_text` = all slides.
- `keep_previous` copies the pre-edit deck so rollback is possible. Never edit in place; always write
  a new version and record `change_log` + diff (the report has a per-slide diff section).
- After edits, re-run `audit` and re-render.

### Step 6 — Structural audit and numeric/evidence checks
```bash
python /skills/weekly-skill/scripts/deck_tools.py audit \
  --deck /app/output/deck_v2.pptx --slides /app/work/slides.json \
  --source /app/work/source_text.txt --out /app/work/audit
```
Checks performed (see `--help`): font sizes below `--min-body-pt` (default 12), out-of-bounds shapes,
estimated text overflow (CJK ≈ 1em, Latin ≈ 0.5em, measured against box size), empty placeholders,
image aspect/distortion, numbers on slides that do not appear in the source (when `--source` given),
locators on slides that are not anchored, slide-count limit (`--max-slides`).
- Review every `error`; fix content/outline and rebuild a new version. Treat `warning` entries as
  review items and explain unresolved ones in `uncertainty`.
- Additionally do a manual numeric pass: pick each number on each slide, confirm the exact value/unit in
  the source; confirm figure numbers match captions; confirm comparison baselines are named correctly.
  This manual check is what makes the deck scientifically defensible — the script only detects numbers
  absent from the source text.

### Step 7 — Render to PDF/PNG (only when a real renderer exists) and inspect
```bash
python /skills/weekly-skill/scripts/deck_tools.py render \
  --deck /app/output/deck_v2.pptx --out-dir /app/output/render --dpi 110
```
- Backends: LibreOffice (`soffice --headless --convert-to pdf`), PowerPoint COM (Windows), then PDF→PNG
  via PyMuPDF (`fitz`) or `pdftoppm`. All conversions go through `deck_tools.render_deck`.
- If no renderer is available, the render report says `unavailable`; record that honestly in `status`
  (`partial`) and `uncertainty`, and rely on the audit. NEVER write text like "visually checked" when no
  image was produced.
- When PNGs exist, inspect each page (open the images) for: title wrapping, text clipping, figure
  cropping/legibility, overflow past slide edges, consistent fonts; record per-slide findings in the
  render/verification record (and fix → new version).
- Also export/render with `--out-dir /app/output/render` and give the relative paths in `result.json`.

### Step 8 — Write the result contract
```bash
python /skills/weekly-skill/scripts/result_builder.py \
  --case /input/case.json --print-contract        # see required output_contract fields
python /skills/weekly-skill/scripts/result_builder.py \
  --case /input/case.json --out /app/output/result.json \
  --data /app/work/result_data.json --status ok_or_partial
```
- `/app/work/result_data.json` is a dict you compose (see §result.json schema below): every contract
  field that is not auto-filled, plus the paths of the deck, slides mapping, render outputs, audit,
  version record. `result_builder.py` merges `case_id` + all contract field names at the top level and
  records defaults for `status`, `sources`, `uncertainty`, `change_records`, `outputs`, `verification`.
- Do not leave a required contract field `null` if you can fill it; inspect `_meta.missing_contract_fields`.
- Write `result.json` **early** (after Step 4) with status `partial`, then overwrite with the final one.

## result.json schema guidance

Top-level keys:
- `case_id`: from the case (auto via `result_builder.py`).
- **All output_contract fields** at top level: e.g. `presentation_path` (the final `.pptx` relative to
  `/app/output`), `evidence_mapping` (path to `slides.json`), `verification` (object: render availability,
  audit summary, manual checks), and any others the contract names. Use the names exactly as in the
  contract.
- `status`: `"ok"` only if the deck was built, audited, and rendered+inspected (or the case does not
  require rendering); `"partial"` if built but a required step (render, template, figure extraction) was
  impossible; `"error"`/`"unavailable"` only if no deliverable could be produced. Always explain.
- `sources`: list of `{path, sha256?, pages/sections read, notes}` for paper, template, figures.
- `uncertainty`: list of strings — missing renderer, unresolved overflow, unparsed pages, substituted
  layout/placeholder, inferential statements, figures not extractable, etc.
- `change_records`: list of `{version, file, change_log, diff_summary, previous_file}`.
- `outputs`: list of all files written under `/app/output` with relative paths.
- `verification`: `{render: {status, pdf, png_dir, backend}, audit: {issues, counts}, manual: "what
  was actually inspected"}`.
- `evidence_mapping` file (`slides.json`) schema: `{"slides": [{"slide": 1, "role": "...",
  "title": "...", "claim": "...", "layout": "...", "bullets": [...], "image": "...", "notes": "...",
  "source_locators": ["Sec. 2.2", "Fig. 3"]}]}`. `build_deck.py --slides-out` writes this file.

## Quality gates before finishing (all must hold or be recorded as limitation)

- [ ] Slide count ≤ budget; all required sections present; order tells the main thread.
- [ ] Every content slide has a claim and ≥1 concrete source locator; locators exist in the source.
- [ ] Numbers/units/figure numbers cross-checked against source (manual pass done).
- [ ] Template layouts used; no theme/master/background overwritten; substitutions logged.
- [ ] Audit errors addressed; remaining warnings explained.
- [ ] Editable `.pptx` under `/app/output`; previous versions kept when edited.
- [ ] Render outputs exist if a renderer was available; otherwise honest `partial` + reason.
- [ ] `result.json` contains `case_id` + all contract fields; `missing_contract_fields` empty or
      explained; `sources`/`uncertainty`/`change_records` populated.

## Common failures and how to handle them

- **Scanned/encrypted PDF, no text layer**: `extract_sources.py` reports `no_text_layer` / unreadable.
  Try OCR only if tools exist (`tesseract`); else mark partial, say which pages were unreadable, do not
  invent content. If the case attaches text elsewhere (JSON, DOCX), use that.
- **No template layouts matching the requested role**: builder falls back to best-scoring layout and
  logs substitution; keep the content and record it. Never modify the master to add placeholders.
- **Text overflow after font ladder**: shorten bullets (move detail to notes) and rebuild; don't drop
  below 12 pt body.
- **Missing renderer**: record `unavailable`; still run audit; check `python-pptx` can reopen the file,
  zip integrity (`unzip -t`), and that `slides.json` matches delivered slide count.
- **Output contract uses unexpected field names**: read `case.json` literally; put values under those
  exact names; never rename to this Skill's example names.
- **32-bit/odd image formats**: convert with Pillow if available; otherwise omit and record.
- **Duplicate partname warning when duplicating/deleting slides**: `edit_deck.py` already patches the
  next partname; if you write your own duplication code use
  `prs.part.package.next_partname('/ppt/slides/slide%d.xml')`.
- **python-pptx missing**: cannot build `.pptx`; record `error/partial`, write what was extracted
  (main thread in markdown, evidence map) into outputs; do not claim a deck exists.

## Reusing the scripts directly (Python API)

All scripts are importable; the functions the agent may call from its own workflow:
- `build_deck.DeckBuilder(template=None, slide_size=None)`: `.add_slide(layout_name=None, role="bullets",
  layout_map=None)` → `(slide, layout)`; `.add_title(slide, text, size=None, slide_index=None)`;
  `.add_subtitle(slide, text, size=None)`; `.add_bullets(slide, bullets, column=0, max_pt=20,
  min_pt=12, slide_index=None, box=None, font_scale=True)` (bullets: str or {"text", "level"};
  overflow auto-fits down to min_pt, logs `font_ladder`); `.add_image(slide, image_path, box=None,
  slide_index=None, caption=None)` (box = EMU tuple (left, top, w, h) or None → picture placeholder
  / default right-half box; contain-fit, aspect preserved); `.add_table(slide, spec, slide_index=None)`
  (spec = {"data": [[...]], "box": [l,t,w,h] inches, "col_widths": [...], "font_pt": 12});
  `.set_notes(slide, text)`; `.save(path)`; `.stats()`. Font pairing is set by `outline["font_pair"]`
  = {"latin": ..., "east_asian": ...}. Multiple body columns are expressed in the outline (`columns`)
  or by calling `.add_bullets(slide, bullets, column=1)`; there is no separate `add_columns` method.
- `edit_deck.apply_edits(in_path, out_path, edits, report_path=None, keep_previous=None, ...)`.
- `deck_tools.inspect_deck(path)`, `audit_deck(path, slides_json=None, source_text=None,
  max_slides=None, min_body_pt=12.0)`, `render_deck(path, out_dir, dpi=110, backend="auto")`,
  `diff_decks(old, new)`, `deck_text(path)`.
- `result_builder.write_result(case_path, out_path, data=None, status=None, ...)`.
- CLI help: `python scripts/<name>.py --help`.

See `docs/METHOD.md` for the detailed methodology, `docs/DOMAIN_RULES.md` for source-fidelity and
academic-speech rules, `docs/CHECKLIST.md` for the full QA list, and `docs/example_case.md` for a
clearly-labelled illustrative walkthrough (示例, not an official result).
