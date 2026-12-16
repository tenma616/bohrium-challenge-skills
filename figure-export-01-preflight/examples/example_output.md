# Illustrative example output (示例，不是官方结果)

This is a hand-written illustration of what the Skill produces for the example case in
`example_case.json`. It is **not** output from a hidden case and contains no benchmark
score.

## Run

```
python scripts/export_artwork.py /input/requirements.json /input/figure1.py /app/output
```

## Files produced under /app/output

- `figure1.tif` — the exported figure (TIFF, 2126x1417 px, 300 DPI, RGB, LZW).
- `preflight.json` — measured checks for every figure.
- `result.json` — case summary with `case_id` and all requirement fields.

### preflight.json (abridged, illustrative)

```json
{
  "figures": [
    {
      "file": "figure1.tif",
      "checks": [
        {"name": "format", "required": "TIFF", "measured": "TIFF", "pass": true},
        {"name": "pixel_dimensions", "required": "2126x1417", "measured": "2126x1417", "pass": true},
        {"name": "dpi", "required": 300, "measured": 300, "pass": true},
        {"name": "color_mode", "required": "RGB", "measured": "RGB", "pass": true},
        {"name": "compression", "required": "LZW", "measured": "tiff_lzw", "pass": true},
        {"name": "transparent", "required": false, "measured": false, "pass": true},
        {"name": "file_size_mb", "required": "<=20", "measured": 1.8, "pass": true}
      ],
      "all_pass": true
    }
  ],
  "all_pass": true
}
```

### result.json (abridged, illustrative)

```json
{
  "case_id": "DEMO-S06-001",
  "status": "completed",
  "file_name": "figure1.tif",
  "format": "TIFF",
  "physical_size": {"width_mm": 180, "height_mm": 120},
  "dpi": 300,
  "color_mode": "RGB",
  "compression": "LZW",
  "font_embedding": true,
  "transparent": false,
  "line_width_pt": 0.75,
  "max_file_size_mb": 20,
  "outputs": ["figure1.tif", "preflight.json"],
  "preflight": "preflight.json",
  "errors": [],
  "notes": "All measured checks passed."
}
```

## Graceful-degradation illustration

If matplotlib is unavailable, the same command still exits 0 and writes:

- `result.json` with `"status": "failed"` and an `errors` entry naming the missing module;
- `preflight.json` with no figures and `"all_pass": false`.

That is the honest minimum: no fake output file is created, and no DPI tag is faked.
