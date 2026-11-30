# Usage

## One-shot

```bash
python3 scripts/cli.py all --input /input --work /app/work --out /app/output
```

`all` performs `prepare → next → apply → card → check → finalize` in sequence. Each `next` prompt is sent to the model by the caller (the CLI itself never calls an LLM), and each answer is fed back with `apply`.

## Interactive loop

| step | command | writes |
|---|---|---|
| 1 | `cli.py prepare --input /input --work work --out out` | `work/doc.json`, `sections.json`, `chunks.json`, `prompts/*.md`, `state.json`, `case.json` |
| 2 | `cli.py next --work work --show-prompt` | prints the next prompt; `--out-prompt p.md` writes it |
| 3 | `cli.py apply --work work --section s03 --chunk s03c1 --file answer.json` | `work/notes.json`, `work/knowledge.json` |
| 4 | `cli.py card --work work --file card.json` | `work/card.json` |
| 5 | `cli.py check --work work` | `work/qa.json`, exit `2` if score < threshold |
| 6 | `cli.py finalize --input /input --work work --out out` | `out/result.json`, `notes.md`, `card.json`, `knowledge.json`, `qa_report.json` |

`probe` prints what the reader found (pages, sections, chunks, anchors) without writing anything.

## Flags

| flag | default | meaning |
|---|---|---|
| `--input` | `$NOTES_INPUT` or `/input` | directory with `case.json`, `task.md` and the paper |
| `--work` | `$NOTES_WORK` or `/app/work` | scratch directory (prompts, notes, QA) |
| `--out` | `$NOTES_OUT` or `/app/output` | final artefacts |
| `--lang` | `English` | language the notes are written in |
| `--max-tokens` | `1600` | source-token budget per section before chunking |
| `--max-sections` | `40` | hard cap on sections (long reports) |
| `--threshold` | `0.8` | QA score required by `check`/`all` |
| `--no-ocr` | off | skip OCR even when the page has no text layer |
| `--task` | — | extra task text appended to `result.task` |

## Exit codes

| code | meaning |
|---|---|
| `0` | success |
| `2` | QA score below threshold (`status: partial` is still written) |
| `3` | no readable material under `--input` |
| `4` | no sections could be derived |
| `5` | unexpected error (traceback on stderr) |

## Answer format

`apply` accepts a JSON object (optionally fenced with ```json):

```json
{"purpose": "…", "approach": "…", "results": "…", "conclusions": "…", "data": "…",
 "key_numbers": ["4.7 m", "1.2 m"], "preconditions": ["…"], "limitations": ["…"],
 "evidence": [{"page": 1, "block_id": "p0001_b017#f15", "quote": "verbatim substring"}]}
```

`evidence.quote` must be copied from the prompt's source lines; the verifier normalises whitespace and case before matching, so line breaks are fine but paraphrases are not.

## Environment notes

- No network at run time: the model calls happen on the caller's side.
- OCR is only invoked for pages whose `text_layer` is `absent`.
- Set `PDF_PARSE_RENDER_DPI` (default `200`) to trade OCR accuracy for speed.
