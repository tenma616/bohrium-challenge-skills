# Authoring evidence — figure-export-01-preflight (S06)

This records what was actually run while authoring the Skill and what was *not* run.
Nothing here is a benchmark score or a hidden-case result.

## Authoring environment

- Windows 11, Windows PowerShell (pwsh).
- Bundled Python: `C:\Users\HMH\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe`
- A local pip attempt to install matplotlib into a task-local folder in this sandbox
  failed because of a sandboxed temp-directory cleanup problem and `ModuleNotFoundError:
  No module named 'matplotlib'`. Matplotlib/Pillow are therefore expected to be present
  in the official runtime; they were not available in the authoring shell.

## Local verification runs (actual results)

### 1. Pure-stdlib specification parser and preflight self-test

Command: `export_artwork.py --selftest` (a built-in self-test mode that does not need
matplotlib; it writes synthetic TIFF/PNG/PDF/EPS fixtures with stdlib and Pillow-free code
and runs every `preflight_*` function on them).

Actual output:

- `SPEC parse ok` — requirement aliases (file name, format, physical size, DPI, color mode,
  compression, font embedding, transparency, line width, size limits) parsed correctly.
- `TIFF_PREFLIGHT_ALL_PASS True` — 11 checks: format TIFF, pixel dims 2126x1417 for
  180x120 mm at 300 DPI, dpi 300, color_mode RGB, physical size ~180x120 mm, compression
  LZW, opaque, within 20 MB limit.
- `PNG_PREFLIGHT_ALL_PASS True`.
- `PDF_PREFLIGHT_ALL_PASS True` — pages 1, mediabox [510.236, 340.157] (~180x120 mm),
  color_mode `['RGB']` (detected from the FlateDecode-compressed content stream after
  `zlib` inflation), `font_embedded True` (Type0/Type1 font object with FontFile present).
- `EPS_PREFLIGHT_ALL_PASS True`.
- `SELFTEST_OK exit=0`.

The PDF color test specifically caught a real bug: the first version of `preflight_pdf`
looked for `rg`/`RG` in the raw PDF bytes, which fails on compressed streams. Fixed by
inflating `FlateDecode` streams (zlib, both raw and zlib-wrapped) before scanning.

### 2. Graceful-degradation CLI path without matplotlib

Command: `export_artwork.py requirements.json demo_figure.py out` in the authoring shell
(matplotlib missing).

Actual result: exit code 0; `out/result.json` written with `status: "failed"`,
`case_id: "DEMO-S06-001"`, `errors: ["matplotlib is not available: No module named
'matplotlib'"]`; `out/preflight.json` written with no figures and `all_pass: false`.
No exception escaped and the process did not exit non-zero, matching the Skill rule that
a written `result.json` must correspond to exit 0.

### 3. What was NOT verified locally

- Saving real matplotlib figures (TIFF/PDF/EPS/PNG) through `make_figure()` — requires
  matplotlib, which was unavailable in the authoring shell. The save path follows the
  documented matplotlib `Figure.savefig`/`fig.canvas.print_*` API with explicit
  format, dpi, and rcParams, and is guarded by the same exception handling as above.

## Package hygiene

- All files in the submission are UTF-8 text (`.md`, `.py`, `.json`, `.yaml`, `.txt`).
- No binary files, no `.png`/`.pptx`/`.log`/`.jsonl`, no `__pycache__`, no `.pyc`.
- Total file count under 50; total size under 2 MB.
