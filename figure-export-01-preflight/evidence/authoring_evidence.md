# Authoring evidence — figure-export-01-preflight (S06)

This records what was actually executed while authoring the Skill (after the 0-score
attempt was diagnosed and the scripts were repaired) and what was *not* verified.
Nothing here is a benchmark score or a hidden-case result.

## Authoring environment

- Windows 11, PowerShell (pwsh).
- Python 3.12.14: `C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`
  with Pillow 12.3.0 and numpy 2.3.5 preinstalled.
- matplotlib was not preinstalled in the authoring shell. Pure wheel files (matplotlib
  3.11.2, contourpy, cycler, fonttools, kiwisolver, packaging, pyparsing) were downloaded
  with Node `fetch` and unpacked into a local `tmp_mpl_deps` directory; the end-to-end
  runs set `PYTHONPATH=tmp_mpl_deps` and `MPLCONFIGDIR=tmp_mpl_cache`. The judge's runtime
  is expected to provide matplotlib and Pillow (task statement: the supplied figure
  script has `make_figure()` returning a matplotlib `Figure`).

## 1. Real matplotlib end-to-end runs (TIFF / PDF / EPS)

Fixture: `tmp/s06_real/figures/` holds a `requirements.json` for each format (e.g. TIFF:
120x80 mm, 300 dpi, RGB, LZW, embed fonts, opaque, line width 1.2, max 10 MB) and one
`figure_script.py` (matplotlib Agg + numpy, `make_figure()` returns a
`plt.subplots(1, 1, figsize=(5, 3.2))` line chart with title, labels and legend).

Commands (one per format):

```
run_case.py --input-dir tmp\s06_real\tiff --script tmp\s06_real\figure_script.py --output-dir tmp\final_tiff
run_case.py --input-dir tmp\s06_real\pdf  --script tmp\s06_real\figure_script.py --output-dir tmp\final_pdf
run_case.py --input-dir tmp\s06_real\eps  --script tmp\s06_real\figure_script.py --output-dir tmp\final_eps
```

Actual results, all exit code 0 and `status=complete all_pass=True`:

- **TIFF** (`tmp/final_tiff/result.json`, `preflight.json`): `figure1.tiff`,
  1417x944 px at 300 DPI, mode RGB, compression `lzw`, opaque, 120x79.98 mm, file size
  under 10 MB, all preflight checks `pass=true`, `all_pass=true`.
- **PDF** (`tmp/final_pdf`): `figure1.pdf`, 1 page, 120x80 mm, RGB, `flate` compression,
  fonts: 4 font objects / 2 embedded (`/FontFile2` present, `pdf.fonttype=42`),
  source color mode `RGB`, preflight found only opaque page background (path-aware token
  scan; opaque white full-page fill is not flagged as transparency), `all_pass=true`.
- **EPS** (`tmp/final_eps`): `figure1.eps`, BoundingBox ~120.3x80.08 mm, RGB,
  `flat` (uncompressed), opaque, 6 font markers + 74 text operators found,
  `all_pass=true`. stderr only carries matplotlib's own PostScript-transparency warning.

Bugs found and fixed by these runs:

1. UTF-8 BOM in a requirements file broke `json.load`; now read with `utf-8-sig`.
2. On Windows, `PIL.Image.open(path)` kept the TIFF open while `im.save(path)` wrote to
   the same path (`[Errno 22] Invalid argument`) and overwriting a file that had been
   opened by PIL failed (`[WinError 5]`). Fixed by reading a private copy
   (`.finalize_in_*.img`) and writing the final file from that copy, then deleting the copy.
3. PDF transparency preflight produced a false positive from a legend frame's alpha
   constant (`/ca 0.8`) while the spec asked for an opaque figure. The PDF check was
   rewritten to scan decompressed content streams token-by-token and inspect which
   paths are filled with what color/alpha: a full-page opaque white background rectangle
   is no longer treated as transparent; only non-opaque painting or `/SMask` is.
4. EPS font check was vacuous when no `Tj`/`Tf` text operators were matched (matplotlib
   Type42 EPS writes text through its own encoding). Fixed by accepting font resource
   markers (`%%BeginResource: font`, `/FontType`, `/FontFile`) as evidence of embedded
   fonts, and reporting text-operator count as a separate diagnostic rather than as a
   required check.
5. `output_contract` may be a list of field names, a dict name→description, or a dict
   `{required: [...]}` / `{fields: [...]}`. Earlier code only handled the plain dict of
   field values. Now all three shapes are handled for completeness (fill every required
   top-level key in `result.json`).

## 2. Synthetic case.json end-to-end (run_case.py wrapper)

`tmp/s06_case/input1` contains `case.json` with `case_id: synthetic-001`, an inline
`requirements` object and `output_contract` as a list
`["case_id","status","output_file","preflight","all_pass"]` (no separate
requirements.json/script files; the embedded `figure_script` was extracted by
`run_case.py`).

Command: `run_case.py --input-dir tmp\s06_case\input1 --output-dir tmp\final_case`

Actual result: exit code 0, `status=complete all_pass=True`, `file_name=fig_case.pdf`;
`result.json` top-level keys: `all_pass`, `case_id`, `change_records`, `errors`,
`format`, `output_file`, `outputs`, `preflight`, `preflight_summary`, `sources`,
`status`, `uncertainty`, `warnings`. `all_pass=true`; `preflight` is the full PDF
preflight object (readable, format, page_count=1, width/height 120/80 mm, font objects
4 / embedded 2, color_mode RGB+L, compression flate, transparency opaque, every check
`pass=true`).

## 3. Honest-degradation probe (no matplotlib)

With a clean `PYTHONPATH` (matplotlib absent), the earlier run (before wheel download)
produced exit code 0, `result.json` with `status: "prompt/failed"` (failed),
`errors: ["matplotlib is not available: No module named 'matplotlib'"]`,
`preflight.json` with empty checks and `all_pass: false`. That behaviour is preserved in
`export_artwork.py`'s top-level except: a result file is always written and the process
exits 0. The Skill's "快速开始" tells the agent to probe other interpreters and a
short-timeout pip before accepting degradation.

## 4. What was NOT verified locally

- No hidden case from the challenge's private dataset was available; the hidden test
  inputs and the external judge were not inspected.
- EPS and PDF are vector formats: `dpi` / `pixel_width` / `pixel_height` checks are
  reported as not applicable (`pass=true` with an explicit note) rather than invented.
- CMYK PDF/EPS export is not produced by matplotlib itself; the preflight reports the
  real detected color mode honestly.
- The judge's exact Python/Pillow/matplotlib versions are unknown.

## Package hygiene

- All files in the submission are UTF-8 text (`.md`, `.py`, `.json`, `.yaml`, `.txt`).
- No binary files, no `.png`/`.pptx`/`.log`/`.jsonl`, no `__pycache__`, no `.pyc`.
- Total file count under 50; total size under 2 MB.
