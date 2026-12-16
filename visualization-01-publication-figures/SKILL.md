---
name: publication-figure-workflow
description: Turn a scientific data table into a publication-ready figure with full provenance — chart selection rules by data structure and purpose, colour-blind-safe encoding, exact axis/unit/error-bar annotations, target-journal export specs (DPI, column width, fonts), figure QA, and structured result.json. Use when a case asks to clean, summarise, plot and export scientific data as figures, captions, and reproducible code (科研数据可视化 / 科研制图 / 出版级图件).
---

# Publication Figure Workflow (科研数据可视化)

A case in this challenge is not "draw a picture". It is the whole chain
raw data table → data-profile check → cleaning/aggregation rule → statistical summary →
chart-type choice → visual encoding → annotations/caption → publication export → QA → `result.json`.
Every visual element must trace back to a source value or a recorded rule, and someone else must be able
to re-run your scripts and get the same figure.

## When to use

Use this skill when the task or `case.json` involves any of:
- producing a chart/figure (PNG/SVG/PDF) from a CSV/TSV/JSON/Excel/SQLite data table;
- choosing chart types, axes, colour encoding, facets, error bars, or significance annotations;
- matching journal/report export requirements (DPI, column width, fonts, vector format);
- delivering a figure with code + caption + data lineage and a strict `output_contract`.

Do not use it for pure text summarising without data, or for image beautification of an existing raster
picture (this skill's job is data-to-figure, not photo editing).

## Hard rules (never break these)

1. **Read the actual case first.** Run `scripts/inspect_case.py`. Read `task.md` (the authoritative spec)
   and `/input/case.json` completely — especially `output_contract`, data dictionary / column descriptions,
   target journal/report, width, DPI, colour requirements, and the exact list of required outputs and keys.
   Never assume hidden data or filenames; never hardcode case answers.
2. **Truth before beauty.** Every plotted number, axis type, tick, unit, legend label, error-bar meaning
   and colour scale must match the source data and the task. Never invent data points, never silently drop
   rows: any exclusion is a recorded rule with before/after row counts.
3. **Figure + code + caption are one deliverable.** A figure without the script that generated it, and a
   caption that cannot be understood without the main text, are incomplete. Deliver all three per figure.
4. **Write `result.json` early and often.** First save an honest skeleton with `case_id` and every key in
   `output_contract`, then fill as you progress (status `partial` until complete). If an optional library
   is missing or a step fails, record it in `status`/`uncertainty`/`warnings` and keep the best honest
   partial result — never crash with a non-zero exit when `result.json` can still be written.
5. **No fabrication.** Do not invent benchmark scores, official results, or "journal acceptance". A local
   synthetic demo must be marked `示例/demo`, not as an official case result.
6. Resource budget: work under `/app/work`, final outputs under `/app/output`; 64 requests / 900 s.
   Keep scripts pure-stdlib-first with graceful degradation.

## Runtime layout

```
/skills/weekly-skill/        this Skill (SKILL.md, scripts/, docs/, environment/, examples/, evidence/)
/input/case.json             the actual case (case_id, task, data dictionary, output_contract, constraints)
/input/...                   materials referenced by case.json (CSV/TSV/XLSX/SQLite JSON metadata)
/app/work/                   scratch
/app/output/                 final deliverables: figure files, scripts, result.json, provenance
```

At runtime only `/input` and the skill directory reliably exist. Do not assume numpy/pandas/matplotlib
or scipy are installed: `inspect_case.py` records which are present; `demo_viz.py` falls back to pure-stdlib
SVG rendering when matplotlib is missing.

## Workflow (follow in order; skip a step only with a recorded reason)

### Step 0 — Inspect (spend the first 2–3 tool calls here)
```bash
python scripts/inspect_case.py --input-dir /input --case /input/case.json --out /app/output/inspect.json
```
Open `/app/output/inspect.json` and `task.md`. Write down: `case_id`; every field of `output_contract`
(exact key names, expected types, filenames); required figure count and formats; dataset path(s) and column
dictionary; target width/DPI/palette/journal; any constraint on statistical tests or annotation.

### Step 1 — Data profile & cleaning (record every decision)
Load the table(s) (csv/tsv via stdlib `csv`; xlsx/db via pandas/sqlite if present, else report
unavailable). Produce a profile: n rows × n cols, dtypes, missing count/percent per column, duplicate rows
(exact full-row duplicates vs duplicate IDs), min/max/median/mean per numeric column, n categories per
categorical column, whitespace/case inconsistencies, mixed types. Decide cleaning rules:
- Missing values: in a grouping/analysis column → drop row and record count; in a plotted value → drop
  with count or impute with a stated method (avoid imputation unless the task asks; defaults: listwise
  exclusion for plotting, reported).
- Duplicates: exact duplicates dropped once with count recorded; ID duplicates flagged for confirmation.
- Outliers: do **not** delete silently. Flag with a rule (e.g. > 3×IQR beyond quartiles, z > 3) and record
  flagged rows; show them in the figure or report them. Winsorising only if the task asks.
- Units/categories: normalise names (strip, casefold) and keep a mapping table old→new.
Record all rules and before/after row counts; save cleaned data as CSV in `/app/output` (text) and log
the cleaning table. Never mutate source files.

### Step 2 — Statistical summary to be plotted
Compute exactly the statistic the figure shows, per group/series, from the cleaned data:
- n, mean, SD (sample, n−1), SEM = SD/√n, 95% CI = mean ± t(0.975, n−1)·SEM
  (t≈1.96 for n>30; small-n t table in `viz_helpers.error_bar_stats`).
- Median/IQR for skewed distributions; counts/proportions for categorical.
- Correlation: report Pearson r (with linearity/normality caveat) or Spearman rho; n and p if scipy is
  available, else state that p cannot be computed without scipy and do not fabricate it.
- Group comparison: only if the task asks. Choose by design: 2 independent groups → Welch t-test (report
  assumptions; Mann–Whitney if violated); >2 groups → one-way ANOVA + Tukey (or Kruskal–Wallis + Dunn);
  paired → paired t/Wilcoxon; proportions χ². State the test, n, statistic, p, effect size, and correct
  for multiple comparisons when >1 test (Holm/BH). If scipy is missing, compute descriptives/effect sizes
  and mark inferential p-values as `unavailable (scipy missing)`.
Keep all plotted summary numbers in a JSON/CSV table (`figure_data.json`), so each figure value can be
checked against it.

### Step 3 — Chart type & encoding decision
Use `viz_helpers.recommend_chart(data_kind, purpose, n_categories, n_rows, n_groups)` and record its
output (plus your override reason if any) in `figure_spec.json` / report. Decision rules:
- Purpose → default chart:
  - distribution → histogram + KDE (n>30), box/violin, or strip/jitter points (n≤30);
  - comparison between groups → dot plot with CI error bars; box/violin with points; bar of means only with
    overlaid points + error-bar definition; n<10 → never a mean-only bar;
  - correlation → scatter (+ fitted line and band; report r/rho and CI), marginal histograms if helpful;
  - trend over time → line with markers and error band; never bars for time;
  - composition → stacked bar / dot plot; pie only for ≤4 categories and never 3D;
  - paired → slope plot or paired dot plot, not independent bars.
- Many categories (>12) or >4 series → facet/small multiples or ordered dot plot; never cram a legend
  with 20 colours.
- Encoding: position for the quantitative variable (never angle/area for comparisons); colour for
  categorical group; shape as secondary cue; direct labels when few series. Use the Okabe-Ito palette
  (`viz_helpers.OKABE_ITO`) — colour-blind safe; check grayscale luminance (black/blue/vermillion/green
  ordering). Do not use red–green alone. Do not use rainbow/jet for continuous scales; use viridis-like
  monotone luminance or single-hue sequential.
- Axes: zero baseline for bars/areas; for dot plots with truncated axis state the range in caption;
  log10 axis only for multiplicative/large-range data and label ticks as 10^k or 1,10,100 — never use
  linear ticks on log data; same scale across facets when comparing.
- Error bars: always state SD vs SEM vs 95% CI in the caption; explain n per group. Do not use
  significance stars without the test and correction stated.

### Step 4 — Render
Matplotlib path (preferred when installed):
```python
import viz_helpers as VH
plt = VH.apply_publication_style(dpi=300, font_pt=7)
fig, ax = plt.subplots(figsize=(3.5, 2.6))   # 89 mm single column
# ... plot from the summary table, using VH.OKABE_ITO ...
written, failed = VH.save_figure(fig, "/app/output/fig1", dpi=300, formats=("png", "svg", "pdf"))
```
Key savefig settings (already in `theme_rcparams`): `dpi=300/600`, `bbox_inches="tight"`,
`pad_inches=0.02`, `font.size 7–9 pt`, `pdf.fonttype=42` and `ps.fonttype=42` (TrueType fonts embedded as
text, editable), `svg.fonttype="none"` (text stays text in SVG), `font.family="DejaVu Sans"` for Latin,
and a CJK font fallback list for Chinese (`Noto Sans CJK SC`, `SimHei`, `Microsoft YaHei`, `WenQuanYi
Zen Hei`) if the runtime has one; if no CJK font is available, use English labels and record the
limitation instead of producing tofu boxes.
Pure-stdlib fallback when matplotlib is absent: `viz_helpers.svg_bar_chart(labels, values, title, ylabel,
xlabel, width_mm, height_mm)` returns an SVG string with mm units, axes, labels and the Okabe-Ito palette.
For scatter/line/box fallbacks without matplotlib, write a small custom SVG (linear scales; axis
transform `y = top + plot_h - (v - vmin)/(vmax - vmin)*plot_h`); mark the renderer used in result.json.

### Step 5 — Export to the target spec
Presets in `viz_helpers.EXPORT_PRESETS`: `nature_single` 89 mm/600 dpi/5–7 pt; `nature_double` 183 mm;
`science_single` 55 mm; `ieee_single` 88.9 mm/8–10 pt; `generic_single` 85 mm/300 dpi;
`generic_double` 170 mm/300 dpi; `slide` 254×142.9 mm/150 dpi. Default if the task does not specify:
single column ≈ 85–89 mm, 300 dpi minimum for raster, vector (SVG/PDF) preferred for line art, ≥600 dpi
if the task says so. Effective raster resolution at print width: `dpi_needed = width_px / (width_mm / 25.4)`;
a 89 mm figure at 300 dpi needs ≥1051 px. Keep text ≥5 pt at final size (6–7 pt typical).
Export both a vector and a raster when possible; write the figure file(s) into `/app/output`.

### Step 6 — Caption & figure spec
Write a self-contained caption: panel letters, what is shown, error-bar definition, n per group, statistical
test + correction + p (if computed), colour/shape legend meaning, scale/log note, data source and the
script that produced it. Store a `figure_spec.json` per figure:
`title, x_label, y_label, y_unit, caption, error_bar_definition, n_per_group, source_data, chart_type,
palette, export, decisions (why this chart)`.

### Step 7 — QA gate
Run `scripts/figure_qa.py --figure /app/output/fig1.png --figure /app/output/fig1.svg --spec
/app/output/figure_spec.json --json /app/output/qa.json --dpi 300`. PASS = file exists, non-blank,
dimensions/DPI meet the target, SVG has viewBox+text+fonts, caption/spec fields present, no placeholder
strings ("Chart", "Title"). If PIL is reported unavailable, record `qa: partial (PIL missing)` and do the
checks that stdlib can do (SVG text/font, file size, PDF header/font markers). Fix failures and re-run.
Manual visual check: read the rendered image/SVG text and confirm axis labels+units, tick values, legend
mapping, error bars, panel letters, no overlapping/truncated labels, readable at single-column width.

### Step 8 — Write result.json + report
```json
{
  "case_id": "<from case.json>",
  "status": "ok | partial | failed",
  "summary": "one-line what was produced",
  "figures": [{"file": "fig1.png", "svg": "fig1.svg", "caption": "...", "spec": "figure_spec.json",
               "script": "make_fig1.py", "renderer": "matplotlib"}],
  "cleaning": {"rules": [...], "rows_before": 0, "rows_after": 0},
  "statistics": {"...": "exact numbers actually plotted"},
  "provenance": {"input_files": [...], "scripts": [...], "software": {"matplotlib": "...", "PIL": "..."}},
  "warnings": [...], "uncertainty": [...], "changes": [...],
  "qa": {"path": "qa.json", "status": "ok|partial"}
}
```
Take **every key** required by `output_contract` from `case.json` and put it at the top level of
`result.json` with the exact required type/name; merge your own schema around it (never nest the
contract keys under a custom key, never rename them). If the contract asks for additional files (tables,
scripts, captions), write them and reference them by relative path. Include honest `status`, `sources`,
`uncertainty` and `changes`. Keep scripts in `/app/output/scripts/` (or one single `make_figures.py`) so a
reviewer can re-run.

## Quality gates — self-check before finishing

- [ ] `inspect.json` exists and `task.md` read; every `output_contract` key understood.
- [ ] Cleaning rules recorded with before/after row counts; no silent drops.
- [ ] Every plotted value matches a summary table (`figure_data.json`/`statistics`).
- [ ] Chart type justified by data structure + purpose (`recommend_chart` output recorded).
- [ ] Axis labels, units, ticks, scale (linear/log), zero-baseline rule respected.
- [ ] Colour-blind safe + grayscale distinguishable; legend mapping exact.
- [ ] Error bars defined (SD/SEM/CI) and n reported; significance marks have a test + correction.
- [ ] Caption self-contained (stands alone without main text).
- [ ] Exported at target width/DPI/format; fonts embedded for PDF; text is real text in SVG.
- [ ] `figure_qa.py` run; failures fixed or honestly recorded.
- [ ] `result.json` valid JSON, has `case_id` + all contract fields at top level + status/uncertainty/
      changes; scripts and figure files present under `/app/output`.
- [ ] No official-answer fabrication; demo/示例 clearly labelled.

## Common failures and how to handle

| Failure | Detection | Handling |
|---|---|---|
| Wrong chart type (pie for comparison, bars for time, bar of means hiding small n) | Step 3 rules | switch per decision table; record override reason |
| Truncated axis exaggerating differences | inspect y-limits vs data range | start bars at 0; for dot/box state range in caption |
| Log scale plotted/mis-ticked as linear | axis scale check | label 10^k ticks or 1/10/100 explicitly |
| Missing units or error-bar definition | caption/spec check | fill `figure_spec.json` fields |
| Colour-only encoding / red-green palette | palette check | Okabe-Ito + shape cue + grayscale luminance |
| Too many categories in one panel | n_categories > 12 | facet or ordered dot plot |
| Low DPI / wrong width | `figure_qa.py` | re-export with presets; check effective dpi |
| Chinese tofu / font missing | rendered text inspection | CJK font list, else English labels + limitation note |
| matplotlib missing | import check | stdlib SVG fallback in `viz_helpers`; state renderer |
| PIL missing | import check | QA reduces to stdlib checks; mark `partial` |
| Missing data / empty group | profile | drop with recorded count; if a contract field cannot be computed write null + reason |
| Excel/DB unreadable (no pandas) | inspect | report unavailable honestly; try stdlib csv/tsv/sqlite3 alternatives |
| Script crash | try/except around main | write partial `result.json`, exit 0 |

## Scripts in this Skill (all pure-stdlib unless noted)

- `scripts/inspect_case.py` — scan `/input`, read `case.json`, list files with heads, SQLite tables,
  available Python modules; writes `inspect.json`. Run first.
- `scripts/viz_helpers.py` — chart recommendation rules, Okabe-Ito palette, export presets,
  matplotlib publication rcParams (`apply_publication_style`), `save_figure`, `error_bar_stats`,
  pure-stdlib `svg_bar_chart`; `--demo` self-test.
- `scripts/figure_qa.py` — QA PNG/JPEG (PIL if present: dims, mode, DPI, blank check), SVG (viewBox, text,
  fonts, colours, placeholder check), PDF (header, page markers, font embedding heuristic), caption spec
  completeness; writes QA JSON; `--strict` for CI-style exit 2.
- `scripts/demo_viz.py` — end-to-end synthetic self-test: writes `demo_data.csv`, `demo_figure.svg` (or
  matplotlib PNG/SVG if installed), `figure_spec.json`, `result.json`; always exits 0 after writing.

## Honest handling of missing dependencies

At the start, `inspect_case.py` records present modules. When something the planned approach needs is
missing (matplotlib, PIL, pandas, scipy, xlsx engine, CJK fonts):
1. do not abort — take the documented fallback (SVG renderer, stdlib CSV parsing, descriptive statistics
   without p-values, English labels);
2. write `status: "partial"` only if a required deliverable is missing; if the fallback still satisfies
   the contract, `status: "ok"` with a note in `warnings`/`limitations`;
3. never claim you exported a PNG/PDF you did not produce, and never fake QA numbers.

## Supporting files

- `docs/METHOD.md` — full methodology, formulas, decision tables, statistical test chooser.
- `docs/FIGURE_RULES.md` — chart-type/encoding/annotation/export rules (field-level rules).
- `docs/CHECKLIST.md` — final self-audit checklist.
- `docs/example_case.md` — illustrative example (示例) of the workflow and result.json.
- `examples/example_case.json`, `examples/example_output.md`, `examples/demo_output/` — synthetic demo
  input/output (not an official case result).
- `environment/requirements.txt`, `environment/resources.yaml` — optional libs and runtime assumptions.
