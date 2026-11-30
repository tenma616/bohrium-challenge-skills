# Using the skill (for an agent)

One command does everything:

```bash
python3 "$SKILL_DIR/scripts/cli.py" all --input /input --work /app/work --out /app/output
```

`--input` holds the task's `case.json` (and `task.md` when present) plus the PDF
inside the attachment directory. `--work` is scratch space. `--out` receives
`result.json`, `document.md` and `blocks.jsonl`.

## Recommended loop

1. `probe` 鈥?cheap. Prints the PDFs found, page counts, whether a text layer
   exists, and the output-contract keys detected in `case.json`.
2. `parse` 鈥?the expensive step. Writes the full document model and the render
   cache into `--work`.
3. `answer` 鈥?turns the model into `result.json` + `document.md`. Re-runnable
   without re-parsing.
4. `audit` 鈥?verifies anchors, order, tables, formulas. Exits 2 when the score is
   below 0.8, which is a signal to inspect `selfcheck.json` before submitting.

`all` chains the four and stops at the first hard failure.

## Reading the answer back

Read `result.json` first. Fill the task's declared fields from
`answer.*` 鈥?never invent values. Then read `document.md` when a human needs the
prose, because it is the same content with anchors appended to every unit.

## Environment variables

| Variable | Meaning | Default |
| --- | --- | --- |
| `PDF_PARSE_INPUT` | input directory | `/input` |
| `PDF_PARSE_WORK` | working directory | `/app/work` |
| `PDF_PARSE_OUT` | output directory | `/app/output` |
| `PDF_PARSE_RENDER_DPI` | page render resolution for OCR | `200` |
| `PDF_PARSE_NO_OCR` | set to `1` to disable OCR | unset |

## Failure behaviour

* Encrypted PDF: `status="failed"`, `uncertainty` explains that a password is
  required; no text is fabricated.
* No text layer and no OCR engine: `status="partial"`, pages listed under
  `unreadable`, page images written to `--work/pages`.
* Truncated/corrupt PDF: whatever pages open are parsed; the rest is reported.
* No PDF in input: `status="failed"` with the scanned directories echoed.

## Minimal example

`examples/minimal_call.md` is the smallest working invocation; it assumes the
default directories and no contract fields, and prints the first 40 lines of
`document.md`.
