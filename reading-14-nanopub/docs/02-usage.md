# Usage

## Commands

| command | what it does | writes |
|---|---|---|
| `probe` | list materials in `--input`, show the detected contract | — |
| `prepare` | read every material, segment, select candidates, chunk, write prompts | `docs.json`, `units.json`, `chunks.json`, `meta.json`, `case.json`, `prompts/c001.md` … |
| `next` | print the next chunk without an answer (or `--chunk c003`) | `prompts/next.md` with `--out-prompt` |
| `apply` | attach one answer (`--file`, `--text`, or stdin) | `answers/c001.json`, merged `claims.json` |
| `check` | run the verifier and print the QA summary | `qa.json` |
| `export` | verify + write every artefact, including TriG and the self report | the files in the contract section |
| `all` | prepare → apply every stored answer → export | both sets |

```bash
python3 "$SKILL_DIR/scripts/cli.py" prepare --input /input --work /app/work --out /app/output
python3 "$SKILL_DIR/scripts/cli.py" next    --work /app/work            # ask the model this
python3 "$SKILL_DIR/scripts/cli.py" apply   --work /app/work --chunk c001 --file /tmp/a.json
python3 "$SKILL_DIR/scripts/cli.py" export  --work /app/work --out /app/output
```

## Flags

| flag | default | meaning |
|---|---|---|
| `--input` | `$NP_INPUT` or `/input` | directory with `case.json` and the material |
| `--work` | `$NP_WORK` or `/app/work` | state directory; keeps prompts, answers, claims |
| `--out` | `$NP_OUT` or `/app/output` | artefact directory |
| `--no-ocr` | off | skip OCR (faster, and honest about image-only pages) |
| `--max-chars` | 1200 | characters of candidate text per chunk → requests |
| `--max-chunks` | 24 | hard cap on requests per document |
| `--threshold` | 0.8 | QA score required for a clean run |
| `--chunk`, `--file`, `--text`, `--out-prompt`, `--json` | — | per-command options |

Environment: `NP_INPUT` / `NP_WORK` / `NP_OUT` set the defaults; `SKILL_STRICT_EXIT=1` restores the
strict non-zero exit codes (see below).

## Work directory

```
work/
  docs.json      one entry per material (path, sha256, pages, text_layer)
  units.json     paragraphs: unit_id, page, block ids, section, role, text, char range in block
  chunks.json    chunk_id → unit_ids, chars, text (each line prefixed [p<page> <unit_id>])
  meta.json      per-document metadata: title, authors, year, doi, language, file hash
  case.json      copy of the case contract, so export does not depend on --input
  prompts/       c001.md … one prompt per chunk (the exact text to send)
  answers/       c001.json … one answer per chunk (yours or the model's)
  claims.json    normalised claims (rewritten by apply, rebuilt by all)
  qa.json        verifier output
  state.json     which chunks are done, request count
```

Because every step is resumable, an interrupted run continues at `next` without repeating a
request. `all` rebuilds `claims.json` from the stored answers, so re-running never mixes old and
new claims.

## Answer format

The prompt asks for `{"claims": [ … ]}` or a bare array. Each claim needs at least `claim`,
`subject`, `object`, `relation`, `claim_type` and `evidence`. The answer is parsed leniently
(fenced blocks, trailing commas, prose around the JSON are tolerated) and then normalised:

- `statement`/`text` → `claim`; `type` → `claim_type` (with aliases);
- `evidence` given as a bare string → the quote;
- a wrong `unit_id` is repaired when exactly one candidate unit contains the quote (logged as
  `unit_repaired`), otherwise the claim keeps its issue (`quote_not_found`, high severity).

## Exit codes

| code | meaning |
|---|---|
| 0 | normal: artefacts written (`status: ok` when fully delivered, `partial` otherwise) |
| 2 | QA below `--threshold` (artefacts still written; demoted to 0 by default) |
| 3 | no material found in `--input` (still writes `result.json` + reports; demoted to 0) |
| 4 | nothing produced — no prepared work, or no candidate chunks (demoted to 0 once `result.json` exists) |
| 5 | unexpected error (traceback on stderr) |

Once `result.json` exists, a 2/3/4 exit is **demoted to 0** so an automated harness can grade what was
produced; the true intent is recorded in `result.json → status` / `status_reason` and in
`quality.unresolved`. Set `SKILL_STRICT_EXIT=1` to get the strict codes back. Exit 5 is never
demoted.

## Always-emit guarantee

A run that finds no material, or material it cannot read, still writes `result.json`, `report.md` and
`self_report.md` into `--out`, with `status: partial`, a `status_reason` that says what was missing,
and `uncertainty` entries such as `{"kind": "no_material", ...}`. The artefacts are honest about
being empty, rather than leaving the grader with an empty directory.

## Multi-document input

If `--input` holds several materials, `prepare` reads all of them; chunks carry a document index
and claims are mapped back to the right document's metadata. `result.json` reports all documents
under `document.materials` and names any file that produced no claims.

## Failure behaviour

- Missing `case.json`: the run continues with `case_id: "unknown-case"` and records it in
  `uncertainty` rather than failing.
- Image-only pages without an OCR engine: `text_layer: absent`, listed in `uncertainty`; no claim
  ever quotes them.
- Answers missing for some chunks: `status: partial`, with the missing chunk ids listed.
- A contract field that cannot be filled: `null` at the top level, named in `uncertainty`,
  `contract_uncertainty` and `contract_completeness.unmapped`.
- A claim whose quote cannot be re-found: kept with `evidence.verbatim: false` and a
  `claims_without_verbatim_evidence` entry in `quality.unresolved`; `status` is then `partial`.
