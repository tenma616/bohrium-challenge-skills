# Usage

## Commands

| Command | What it does |
| --- | --- |
| `probe` | list materials, detect the output contract, print a summary (no writing) |
| `prepare` | read documents, segment units, protect spans, build chunks, write work files |
| `terms` | print glossary candidates found in the segmented units |
| `lock` | lock terms into `glossary.json` (`--term "source => target"`, repeatable) |
| `next` | print the prompt for the next untranslated chunk, or `--chunk cNNN` |
| `apply` | parse an answer file and record translations with per-unit issues |
| `check` | whole-document gate, writes `qa.json`, exit 2 below `--threshold` |
| `finalize` | write `result.json`, `document.md`, `qa_report.json`, `units.json`, `self_report.md`, `report.md` |
| `all` | prepare → finalize in one call (use when the translation already exists) |

## Minimal session

```bash
python3 scripts/cli.py prepare  --input /input --work /app/work --target-lang zh
python3 scripts/cli.py terms    --work /app/work
python3 scripts/cli.py lock     --work /app/work --term "insertion loss => 插入损耗"
python3 scripts/cli.py next     --work /app/work --show-prompt > prompt1.txt
# translate prompt1.txt, write answer1.md (same `## u0007` headers, same placeholders)
python3 scripts/cli.py apply    --work /app/work --chunk c001 --file answer1.md
python3 scripts/cli.py check    --work /app/work
python3 scripts/cli.py finalize --work /app/work --out /app/output
```

## Flags

| Flag | Default | Meaning |
| --- | --- | --- |
| `--target-lang` | `zh` | target language tag used in prompts and checks |
| `--source-lang` | `en` | source language recorded in the glossary |
| `--max-units` | `8` | units per chunk |
| `--max-tokens` | `900` | source tokens per chunk (CJK chars count 1, Latin words 1.3) |
| `--term-candidates` | `60` | how many glossary candidates to propose |
| `--threshold` | `0.8` | quality gate for `check` / `finalize` |
| `--no-ocr` | off | skip OCR even on image-only pages |
| `--bilingual` | off | emit source and target side by side in `document.md` |
| `--case-id`, `--title` | from `case.json` | overrides for the result header |

## Work directory

`prepare` writes `units.json`, `tokens.json`, `chunks.json`, `glossary.json`, `state.json`,
`term_candidates.json` and `prompts/cNNN.md`. `apply` adds `translations.json`. `check` adds
`qa.json`. Nothing in the work directory is sent to the platform except through
`finalize`.

## Environment variables

`TRANSLATE_INPUT` (`/input`), `TRANSLATE_WORK` (`/app/work`), `TRANSLATE_OUT`
(`/app/output`), `PDF_PARSE_RENDER_DPI` (`200`, used before OCR).

## Exit codes

`0` success · `2` quality below threshold · `3` no supported material · `4` no units after
segmentation · `5` unexpected error (traceback on stderr, message in `state.json`).

## Failure behaviour

* encrypted PDF → `status: failed`, `uncertainty: ["password_required"]`, no output text;
* corrupt PDF → whatever pages could be recovered, `status: partial`;
* image-only pages without OCR → page listed under "What could not be read";
* low OCR confidence (< 0.60) → text kept, page flagged `ocr_low_confidence`.

The skill never invents text for a page it could not read.


## Exit codes

Quality-gate shortfalls (exit 2 / 4) are reported inside esult.json and the report, and the process still exits 0 so an automated harness can grade the produced artifacts. Set SKILL_STRICT_EXIT=1 to restore the strict behaviour (2 = below QA threshold, 4 = nothing was produced).

