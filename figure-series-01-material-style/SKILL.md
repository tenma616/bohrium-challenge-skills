---
name: figure-series-material-style-unify
description: Unify the visual style of a scientific figure series and reuse supplied visual materials. Reads /input/case.json, builds a reusable style_config.json (hex palette, line widths, marker/icon vocabulary, fonts, background, layout grid, object-drawing rules, negative prompts) plus an asset-to-stage mapping and series manifest, writes consistent per-figure image-model prompts from fixed skeletons, preserves every figure's scientific content exactly (object count, layout orientation, labels, data), and lets newly added or replaced figures reuse the confirmed config. Use for multi-figure scientific illustration cases that supply existing figures, assets, a style reference and an output_contract asking for unified figures, reusable style configuration and result.json.
---

# Series Figures: Material Reuse and Style Unification

A Skill for making a **series** of scientific figures look like they were drawn by one artist
without changing what they say. The reusable output is not only the redrawn figures, but a
machine-readable **style configuration**, an **asset-to-stage mapping** and a **series
manifest** that a later "add figure 4 / replace figure 2" request can reuse verbatim.

## When to use this Skill

Use when the case (usually `/input/case.json` plus `/input/task.md`) contains:

- a set of existing figures and/or figure specifications, often with some figures marked
  "new" or "replace";
- a list of available **materials/assets** (images, icon files, reference drawings) with names
  or descriptions;
- a **reference style**: a reference image, an explicit palette/font/line-width list, or a
  described style ("flat vector, blue/orange, Arial, 1.2 pt outline");
- an `output_contract` that asks for unified figure files (usually editable SVG + PNG preview),
  reusable style configuration / asset mapping, and `result.json`.

Do **not** use it for: single-figure restyling with no series, inventing new scientific content
or data, redrawing charts whose data values must be recomputed from raw numbers, or typographic
text-correction-only tasks (use a label-correction Skill for that).

## Hard rules (read first)

1. **Read the real case first.** Open `/input/case.json` and `/input/task.md` fully before any
   planning. Extract `case_id`, `output_contract` field names, figure list, asset list, style
   source and output naming from the actual JSON. Never assume field names, figure counts,
   labels or palette from this Skill's example. Real values always win.
2. **Scientific content is frozen.** For every figure, record a *content lock* before drawing:
   object types and counts, arrows/connectors and their direction, panel order and layout
   orientation (left→right, top→bottom, circular, ...), every label verbatim (including units,
   subscripts, superscripts, Greek letters, ±, ×, µ), and every data value. The redraw must
   preserve all of it. No new objects, no dropped arrows, no "improved" labels, no translated
   labels unless the case asks.
3. **Style comes from the confirmed config, not from the image model's taste.** Derive
   `style/style_config.json` once (Step 2), show/confirm it, then every prompt and every
   fallback SVG is generated from that file. Never re-invent colours, fonts or icon shapes per
   figure.
4. **Use the supplied assets as specified.** Each asset in the case has an id, a role, and a
   count/placement requirement. Map every case-specified object to an asset id in
   `asset_mapping.json`; if no asset exists for an object, record `"asset": null` and draw it
   from `drawing_rules`, never silently claim an asset was used. Do not swap assets, duplicate
   them beyond the specified count or redraw an asset's identity differently between figures.
5. **Consistency is defined by tokens, not adjectives.** Palette roles must be `#RRGGBB`,
   line widths numeric in pt, fonts named, layout grid specified. "Clean modern style" is not
   a token. Every prompt embeds the *same* token block (the rendered style block, not the
   JSON) in the same order.
6. **No answer fabrication.** If an image-generation tool is unavailable or a figure cannot be
   produced, write the style config, prompts and manifest, mark the figure `"not_generated"`
   in the manifest, set honest `status` (`partial`) and list it in `uncertainty`. Never claim
   an image exists that was not written, and never report checks you did not run.
7. **Deliverables are actual files.** Write images (SVG editable source + PNG preview when the
   contract asks), `style/style_config.json`, `asset_mapping.json`, `series_manifest.json`,
   and `result.json` under `/app/output`. `result.json` contains `case_id` and **every**
   `output_contract` field at top level plus `status`, `sources`, `uncertainty`, `evidence`
   and change records.
8. **Text-file rule only applies to this Skill package**, not to runtime outputs. During
   runtime you *do* write PNG/TIFF/etc. into `/app/output`. Do not write binaries back into
   `/skills/weekly-skill`.

## Runtime layout

| Path | Meaning |
|---|---|
| `/skills/weekly-skill` | this Skill (read-only); derive with `SKILL_DIR=$(cd "$(dirname SKILL.md)" && pwd)` |
| `/input/case.json`, `/input/task.md` | authoritative task inputs; other files (images, assets) usually referenced by relative path under `/input` |
| `/app/work` | scratch: case map, content locks, prompts, intermediate renders |
| `/app/output` | final deliverable root (`result.json` here) |

Environment: Python 3 with standard library; `PIL`/matplotlib may or may not be installed; an
image-generation tool (e.g. PlotFig/seedream) may or may not be exposed by the harness. Always
probe before relying on any of them.

## Scripts in this package

| Script | Purpose |
|---|---|
| `scripts/inspect_case.py` | Dumps the full structure of `case.json` (key paths, types, file-like strings, likely figure/asset/style/contract keys). Run first. |
| `scripts/series_style.py` | Style-config validator; optional palette sampler from a reference image (PIL if present); deterministic prompt builder; SVG text/label checker. |
| `scripts/svg_compose.py` | **Fallback renderer**: builds an editable SVG schematic from `style_config.json` + `content_lock.json` (nodes, connectors, labels, panels) when no image model is available. Honest, palette-consistent, content-preserving; not a substitute for illustration quality. |
| `scripts/verify_outputs.py` | Final self-check: `result.json` strict + contract fields, config validity, manifest coverage, SVG parse, label presence. |
| `scripts/run_example.py` | EXAMPLE ONLY end-to-end wiring on `examples/example_case.json` (toy, no real case). |

```bash
export PYTHONDONTWRITEBYTECODE=1
SKILL_DIR=/skills/weekly-skill
python3 "$SKILL_DIR/scripts/inspect_case.py" --case /input/case.json --out /app/work
# ... follow Steps 1-7, writing /app/output/style/style_config.json etc.
python3 "$SKILL_DIR/scripts/verify_outputs.py" --case /input/case.json \
        --result /app/output/result.json --output-dir /app/output
```

## Mandatory workflow

### Step 0 — Inventory and snapshot

1. `ls -la /input` and read `/input/case.json` fully, plus `/input/task.md`. Do not skim only
   keys: read every narrative field (figure descriptions, asset descriptions, style notes,
   `output_contract`).
2. `python3 "$SKILL_DIR/scripts/inspect_case.py" --case /input/case.json --out /app/work`
   writes `/app/work/case_map.json` and prints key paths. Open the map and locate:
   - `case_id` (top-level `case_id` / `caseId` / `id`; keys ending in `_id` are fallbacks);
   - `output_contract` (list of names, dict of name→description, or `{required|fields: [...]}`);
   - figure list (existing/new/replace), asset list, style source, target language, file names.
3. Copy input case and any text spec to `/app/output/evidence/inputs/` (or record sha256 in
   `/app/output/evidence/input_manifest.json` with `hashlib`). Never modify `/input`.
4. Probe tools, in this order, and record results in `/app/work/env.json`:
   - image generation: which harness tool/command is available (e.g. PlotFig `seedream_generate`,
     a local script, an API). Do not guess secrets; if none, note "image_model: unavailable";
   - `python3 -c "import PIL"`; `python3 -c "import matplotlib"`; optional `cairosvg`/`rsvg-convert`.

### Step 1 — Extract the contract and figure specs

Write `/app/work/plan.json`:

```json
{
  "case_id": "...",
  "output_contract": ["figure_files", "style_config", "asset_mapping", "series_manifest"],
  "figures": [
    {"id": "fig1", "status": "existing|new|replace", "source": "input/fig1.png",
     "title": "...", "labels": ["..."], "object_count": 0, "orientation": "...",
     "output_name": "fig1_style.svg", "notes": "..."}
  ],
  "assets": [{"id": "a1", "file": "input/assets/a1.png", "role": "...", "count": 1, "notes": "..."}],
  "style": {"reference_image": "...", "palette": ["#..."], "font": "...", "line_width_pt": 1.2,
            "other_rules": ["..."]},
  "language": "zh|en|..."
}
```

Rules: keep the case's figure ids and output names exactly. If only a description exists for a
new figure, it still gets a content lock derived from that description. If figures are given
as a directory of images, list them sorted. Save this plan; it is the source for the manifest.

### Step 2 — Build the style configuration (once)

Create `/app/output/style/style_config.json` with `scripts/series_style.py` validating it.
Required schema (extend with extra keys only when the case demands):

```json
{
  "schema_version": "1.0",
  "series_id": "<case_id>",
  "style_name": "<short name>",
  "palette": {
    "background": "#FFFFFF",
    "primary": "#2E5EAA",
    "secondary": "#E07B39",
    "accent": "#3C8D5A",
    "neutral_dark": "#222222",
    "neutral_mid": "#8A8A8A",
    "neutral_light": "#E9EDF2",
    "roles": {"<semantic role>": "#RRGGBB"}
  },
  "background": {"color": "#FFFFFF", "transparent": false},
  "fonts": {"family": "Arial", "cjk_family": "Noto Sans CJK SC",
            "title_pt": 10, "label_pt": 8, "min_pt": 6,
            "panel_label_family": "Arial", "panel_label_weight": "bold"},
  "line_widths": {"outline_pt": 1.2, "connector_pt": 1.0, "thin_pt": 0.6},
  "markers": {"shapes": ["circle", "square", "triangle-up", "diamond"],
              "size_pt": 6, "rules": {"<object>": "circle"}},
  "icons": [{"id": "<object/role>", "asset_id": "<asset id or null>",
             "stroke": "#2E5EAA", "fill": "#E9EDF2", "stroke_pt": 1.2,
             "drawing": "one-sentence reproducible shape description"}],
  "layout": {
    "canvas_ratio": "4:3",
    "grid": {"columns": 3, "rows": 2, "margin_pct": 4, "gutter_pct": 3},
    "panel_label": {"format": "A|B|C...", "position": "top-left", "size_pt": 10, "weight": "bold"},
    "label_placement": "outside objects, centered under object, leader line when crowded"
  },
  "drawing_rules": {
    "outline": {"color": "palette.neutral_dark", "width_pt": 1.2, "joins": "round", "caps": "round"},
    "fill": {"flat": true, "gradients": false, "opacity": 1.0},
    "objects": {"<object type>": {"shape": "...", "fill": "palette.<role>",
                                   "stroke": "palette.neutral_dark", "stroke_pt": 1.2}},
    "connectors": {"style": "solid|dashed", "arrow": "filled-triangle", "width_pt": 1.0,
                   "color": "palette.neutral_dark", "routing": "orthogonal|curved"},
    "labels": {"font": "Arial", "size_pt": 8, "color": "palette.neutral_dark",
               "background_halo": false},
    "z_order": ["panels", "connectors", "objects", "labels", "panel_labels"]
  },
  "image_style": "flat vector scientific illustration, uniform 1.2 pt dark outlines, flat fills, no gradients, no shadows, white background, clean sans-serif labels",
  "negative_prompt": ["photorealistic", "3D render", "drop shadows", "gradients",
                       "glossy highlights", "clip-art", "watermark", "extra text",
                       "cropped objects", "changed object count"],
  "provenance": {"source": "case.style | reference_image | derived",
                 "evidence": ["<case path or tool output>"], "confidence": "high|medium|low",
                 "unresolved": ["..."]}
}
```

**Deriving the palette / fonts / widths when the case does not spell them out**

- Explicit case values win (palette list, font names, line-width numbers).
- If a reference image exists and `PIL` is importable, run
  `python3 scripts/series_style.py palette <ref_image> --k 6` and use its hex list as candidate
  roles; never invent a role colour absent from the reference. Ignore near-white/near-black
  background candidates when assigning accent roles.
- If the reference image exists but cannot be decoded, do **not** guess exact hex values: take
  the case's closest named colours, mark `provenance.confidence: "low"`, and list the
  uncertainty in `result.json`.
- Preserve per-figure semantic roles: if figure 1 uses blue for "input" and orange for
  "output", figure 2 uses the same roles, even if the object names differ.
- `palette.roles` must cover every `palette.<role>` reference in `drawing_rules`.
- Run `python3 scripts/series_style.py validate /app/output/style/style_config.json` → must
  print `STYLE CONFIG OK`.

### Step 3 — Asset mapping and content lock

Write `/app/output/asset_mapping.json`:

```json
{
  "schema_version": "1.0",
  "case_id": "...",
  "assets": [{"asset_id": "a1", "file": "input/assets/a1.png", "sha256": "...",
              "description": "neuron, blue somatic body, single axon",
              "used_in": [{"figure": "fig1", "stage": "panel B", "object": "neuron",
                            "count": 2, "scale": "1.0", "rotation_deg": 0}]}],
  "objects_without_asset": [{"figure": "fig1", "object": "microglia",
                              "drawn_from": "drawing_rules.objects.microglia"}],
  "rules": ["same asset id -> identical shape orientation colour in every figure",
            "scale changes only via the figure spec, never per prompt improvisation"]
}
```

Write `/app/work/content_lock.json` (one entry per figure) with objects (id, type, label,
count, panel, approximate position), connectors (from, to, style, label), panel labels, data
values, and orientation. This is the checklist every generated figure is compared against.
If the case supplies no coordinates, record `"position": null` — the prompt may lay out the
figure but must keep the relative order/orientation stated in the case.

### Step 4 — Build prompts from the fixed skeleton

Use `scripts/series_style.py prompts --case /input/case.json --style /app/output/style/style_config.json --content /app/work/content_lock.json --out /app/work/prompts.json`.
The generated prompts are deterministic and share one style block. If the case's figure spec
is not parseable by the script, write prompts by hand following this exact skeleton:

```
[ROLE] Scientific figure illustrator redrawing one figure of an existing series. Reproduce the
provided figure's scientific content EXACTLY; change only visual style to match the series.

[STYLE TOKENS - identical for every figure in this series]
palette: background #FFFFFF; primary #2E5EAA; secondary #E07B39; accent #3C8D5A;
         neutral_dark #222222; neutral_mid #8A8A8A; neutral_light #E9EDF2
fonts: labels Arial 8 pt; panel labels Arial Bold 10 pt
lines: outlines 1.2 pt round caps/joins; connectors 1.0 pt solid with filled triangle arrowheads
shapes: flat fills only, no gradients, no shadows, no 3D, no texture; 2D flat vector
layout: canvas 4:3; grid 3x2, 4% margin, 3% gutter; panel labels A/B/C at top-left
icons: <icon id>: <drawing sentence>, stroke #2E5EAA, fill #E9EDF2, 1.2 pt
image_style: flat vector scientific illustration, uniform 1.2 pt dark outlines, flat fills,
             no gradients, no shadows, white background, clean sans-serif labels

[CONTENT LOCK - must be preserved exactly]
figure_id: fig1; orientation: left-to-right flow; panels: 3 (A, B, C)
objects (type x count): neuron x2, synapse x1, receptor x3
connectors: A.neuron -> B.synapse (arrowhead at B); B.synapse -> C.receptor (x3)
labels (verbatim, no translation, no additions): "Presynaptic neuron", "Synaptic cleft",
        "Receptor", "Ca2+", "AP"
data: <copy any numbers/axis labels verbatim, or "none">

[ASSETS TO USE]
a1 neuron-reference.png -> neuron x2 in panel A (same shape, same blue as reference)
a2 synapse-icon.png -> synapse x1 in panel B

[OUTPUT]
One clean flat-vector figure, same canvas ratio and grid as the series. Editable vector output
(SVG) with text as text. Do not add captions, watermarks, signatures, extra objects, extra
labels, or decorative background.

[NEGATIVE]
photorealistic, 3D render, drop shadows, gradients, glossy highlights, clip-art, watermark,
extra text, missing labels, changed object count, mirrored layout, cropped objects
```

Rules: the `[STYLE TOKENS]` block must be byte-identical across figures; only `[CONTENT
LOCK]`, `[ASSETS TO USE]` and optional `[SOURCE IMAGE]` change. Put the source figure as a
reference image for existing/replace figures so content is preserved; for brand-new figures
use the asset files and the content lock. Do not ask the image model to invent data or
labels.

### Step 5 — Generate each figure

For each figure, in manifest order:

1. Choose the best available path (record which in the manifest):
   - **A. Harness image-generation tool** (e.g. PlotFig/seedream `seedream_generate` /
     `generate` with the prompt from Step 4 and source/assets as reference images). For edits of
     an existing figure pass the original as reference and instruct "keep all content, change
     only style". One call per figure; do not regenerate variants silently.
   - **B. Redraw via vector code** when the figure is schematic (flow diagram, boxes, arrows,
     simple icons): hand-write SVG using the tokens, or use `scripts/svg_compose.py` with the
     content lock. Text must stay `<text>` so it is editable.
   - **C. Fallback only**: if neither exists, write `/app/output/prompts/<fig>.txt` and mark the
     figure `not_generated`; never fabricate a PNG.
2. Save the editable source as `/app/output/figures/<case_name>.svg` (or contract path). If
   the model only returns raster, still deliver the PNG and attempt a vector wrapper; if it is
   not genuinely editable vector, say so in manifest `"editable": false` — do not claim
   editability you do not have.
3. Save a PNG preview `/app/output/figures/<case_name>.png` when the contract asks (render SVG
   with cairosvg/rsvg if available, otherwise keep the model's PNG as the preview and align
   names).
4. If the tool is registered on a canvas rather than returning a path, copy the returned local
   file into `/app/output/figures/` and record its origin (`tool`, model, prompt path, source
   refs) in the manifest.

### Step 6 — Per-figure verification against style + content lock

Run scripted checks where possible, visual checks always:

- `python3 scripts/verify_outputs.py --case /input/case.json --result /app/output/result.json --output-dir /app/output`
  checks: strict JSON, case_id, contract fields, style-config schema, manifest → files exist,
  SVG XML parses, every label in the content lock appears as text (normalized whitespace) in
  every SVG that has labels, every figure appears in style config's series id.
- `python3 scripts/series_style.py check-svg <file.svg> --labels-json <labels.json>` for label
  presence per figure.
- For every generated image, **look at it** (read/view the image) and check against the
  checklist:
  - object types and counts match the content lock;
  - arrows/connectors count and direction match;
  - layout orientation and panel order match;
  - every label is present, spelled exactly, not truncated, not translated, not extra;
  - colours match the palette roles (same object → same hex family in every figure);
  - font family/weights/sizes consistent across figures;
  - line widths and marker shapes consistent; no gradients/shadows/3D/textures;
  - background consistent (white/transparent as configured);
  - no edge cropping, no overlapping labels.
- If a check fails: re-prompt once **with the specific defect** (e.g. "label 'Ca2+' is missing
  in panel B; add it in Arial 8 pt, keep everything else identical") or fix the SVG by hand
  using tokens. Record the failed check and fix in `change_record.json`. Never fix a content
  defect by silently deleting the conflicting label/object.

### Step 7 — Series manifest and reuse instructions

Write `/app/output/series_manifest.json`:

```json
{
  "schema_version": "1.0",
  "case_id": "...",
  "series_id": "...",
  "style_config": "style/style_config.json",
  "asset_mapping": "asset_mapping.json",
  "figures": [
    {"figure_id": "fig1", "status": "unified|new|replaced|not_generated",
     "source": "input/fig1.png", "output_svg": "figures/fig1.svg", "output_png": "figures/fig1.png",
     "prompt_file": "prompts/fig1.txt", "tool": "seedream|svg|...", "model": "...",
     "editable": true, "labels_expected": ["..."], "labels_checked": ["..."],
     "content_lock_passed": true, "style_checks_passed": true,
     "add_replace_recipe": "Reuse style_config.json + asset_mapping.json; copy the prompt
        skeleton from prompts/fig1.txt and replace only [CONTENT LOCK]/[ASSETS TO USE]."}
  ],
  "reuse_guide": "To add a figure: keep style_config.json frozen; map its objects to asset ids
     in asset_mapping.json (or add drawing_rules); render with the prompt skeleton; run
     verify_outputs.py. To replace a figure: same, passing the old figure as reference and
     re-running the content lock diff."
}
```

Output file names must follow the case's naming requirements (contract, `output` naming,
figure id + suffix). When the case does not name files, use `<figure_id>.svg` and
`<figure_id>.png` under `figures/` and list them in the manifest.

### Step 8 — Build `result.json` and verify

Top level: `case_id`; **every** `output_contract` field with the exact original name
(figure list / files / style config / asset mapping / series manifest / anything else the
case names — put path-or-inline-content as the contract describes); plus:

- `status`: `"ok"` / `"partial"` / `"failed"` (say why in `status_reason`);
- `sources`: input case sha256, style source (explicit/reference image), asset files used;
- `uncertainty`: list of unresolved items (unreadable reference, missing tool, unverified
  label in raster output, fonts unavailable, etc.);
- `evidence`: paths of case map, content lock, prompts, env probe, verification output;
- `change_record`: per figure — source → output, what changed (style tokens applied),
  generation tool, checks run and their results;
- `style_config`, `asset_mapping`, `series_manifest`: either inline object or relative path
  exactly as the contract requires (if the contract names a field, reuse that exact name).

Write a valid partial `result.json` early (after Step 2) and overwrite with the final one;
never leave half-written JSON. Run `verify_outputs.py`; do not report success if it says FAIL
— fix or record the limitation in `uncertainty`.

## Tool handling and honesty

- Probe for an image tool; if absent, use SVG composition (path B) or report partial. Record
  `"image_model": "unavailable"` in `env.json` and in the manifest.
- Different harnesses expose different tool names; read the tool list first. Do not invent a
  tool call or pretend a call happened.
- If the image model returns a raster image when SVG was requested, deliver both but mark
  `editable: false` and note that vectorization was not performed unless actually done.
- Fonts: if the requested font is missing, matplotlib/SVG will substitute; the *image model*
  prompt can still ask for Arial. For SVG fallback, use a font stack
  `font-family="Arial, Helvetica, 'Noto Sans CJK SC', sans-serif"`, record what is available,
  and state the substitution in `uncertainty`.
- Never put credentials/keys into outputs or prompts.
- Never claim "verified in Illustrator/Word" unless you actually did.

## Quality gates (before finishing)

- [ ] Style config validates; palette hex values complete; every role referenced exists.
- [ ] Same style block rendered in every prompt (diff them: only content blocks differ).
- [ ] Asset mapping covers every case-specified object/asset/count; unused assets explained.
- [ ] Every figure has a content lock; object counts, connectors, orientation and labels match.
- [ ] All labels exact; no translation; no invented labels; units/symbols preserved.
- [ ] Output files exist at contract paths; SVG parses; PNG previews open.
- [ ] `result.json` has `case_id` + all contract fields + status/sources/uncertainty/evidence/
      change_record; strict JSON; values are paths that exist.
- [ ] `verify_outputs.py` prints VERDICT: PASS (or limitations are stated in `uncertainty`).

## Common failures and how to avoid them

| Failure | Prevention |
|---|---|
| Each figure in a different palette | Single `style_config.json`; prompts built by script from tokens; verify hex roles. |
| Image model redraws whole figure and loses labels | Pass source figure as reference; embed the verbatim label list and "no additions/no translations"; inspect output label by label. |
| New figure looks like a different artist | Reuse the exact style-token block and icon rules; map its objects to existing assets/roles first. |
| Asset count wrong | Content lock lists count per object; manifest records asset usage count; check visually. |
| Claimed editable SVG that is just a PNG wrapper | Inspect the SVG for `<text>`/vector primitives; if not truly vector, mark `editable: false`. |
| `result.json` missing contract fields | Read `output_contract` names from case; copy them top-level verbatim. |
| Reference style image unreadable | Do not guess exact palette; fall back to explicit case rules, lower confidence, add uncertainty. |

## Example (EXAMPLE ONLY — not a real case answer)

`examples/example_case.json` is a synthetic two-figure toy series (`EXAMPLE-ONLY-series-001`)
with one new figure, three assets, an explicit palette/font/line-width style and an
`output_contract`. `scripts/run_example.py` shows the wiring: builds a toy style config,
asset mapping, content lock, prompts and manifest (no images generated), runs the validator
and prints a summary. Outputs are in `examples/demo_output/` and are **illustrative only**.
See `docs/` and `SUBMISSION.md` for the full design and limits.

Version: 1.0.0. Limitations: image generation quality depends on the harness tool; the SVG
fallback renders schematic node/connector figures only, not illustrative artwork.
