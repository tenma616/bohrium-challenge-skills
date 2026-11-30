# Usage

## One command

```bash
python3 scripts/cli.py all --input /input --work /app/work --out /app/output
```

`all` runs `prepare → extract → align → relations → graph → query → check → export`
using whatever answer files exist under `work/answers/`. A missing answer is a gap,
not a crash.

## Step by step

```bash
# 1. inspect the corpus and the contract
python3 scripts/cli.py probe  --input /input --work /app/work --out /app/output

# 2. write prompts for the model
python3 scripts/cli.py prepare --input /input --work /app/work --out /app/output
#    -> work/prompts/ent_c001.md, rel_c001.md, ...

# 3. after the model replies, save each reply as work/answers/ent/c001.json
#    and work/answers/rel/c001.json, then:

python3 scripts/cli.py extract   --input /input --work /app/work --out /app/output
python3 scripts/cli.py align     --input /input --work /app/work --out /app/output
python3 scripts/cli.py relations --input /input --work /app/work --out /app/output
python3 scripts/cli.py graph     --input /input --work /app/work --out /app/output
python3 scripts/cli.py query     --input /input --work /app/work --out /app/output
python3 scripts/cli.py check     --input /input --work /app/work --out /app/output
python3 scripts/cli.py all       --input /input --work /app/work --out /app/output
```

`query` also accepts explicit questions:

```bash
python3 scripts/cli.py query --query "Which papers mention thin-film lithium niobate?" \
                             --query "Is sample A the same object in both papers?"
```

## Answer file formats

Entity answer — `work/answers/ent/c001.json`:

```json
{"entities": [
  {"label": "Mach-Zehnder modulator", "type": "system",
   "source_id": "S1", "paragraph_id": "S1-P1",
   "quote": "We demonstrate a Mach-Zehnder modulator (MZM)", "confidence": 0.9}
]}
```

Relation answer — `work/answers/rel/c001.json`:

```json
{"relations": [
  {"subject": "Mach-Zehnder modulator", "relation": "uses", "object": "TFLN",
   "evidence": {"source_id": "S1", "paragraph_id": "S1-P3",
                "quote": "We fabricated the Mach-Zehnder modulator on a 6-inch TFLN wafer."},
   "qualifiers": {"condition": "6-inch wafer"}, "confidence": 0.85}
]}
```

Allowed relations: `uses, measures, evaluates_on, improves, outperforms,
compares_with, supports, contradicts, part_of, trained_on, applied_to`.

## Flags

| flag | default | meaning |
|---|---|---|
| `--input` | `$KG_INPUT` or `/input` | directory holding the case material |
| `--work` | `$KG_WORK` or `/app/work` | scratch directory (prompts, answers, intermediate JSON) |
| `--out` | `$KG_OUT` or `/app/output` | final artifacts |
| `--max-chars` | 1200 | chunk size in characters |
| `--max-chunks` | 24 | hard cap on chunks per pass |
| `--threshold` | 0.8 | QA pass mark |
| `--query` | — | explicit question(s) for `query` |

## Work directory

```
work/
  corpus.json          papers, paragraphs, dedupe issues
  case.json            case_id + output_contract
  entity_chunks.json   entity chunks
  relation_chunks.json relation chunks
  prompts/             one markdown file per chunk
  answers/ent|c001.json  model replies
  answers/rel|c001.json
  entities.json        grounded mentions + issues
  aliases.json         nodes, alias decisions, conflicts, unmerged pairs
  relations.json       edges + issues
  graph.json           validated graph
  queries.json         questions, answers, evidence
  qa.json              summary + issues
```

## Exit codes

| code | meaning |
|---|---|
| 0 | finished; `status` may still be `partial` if QA failed |
| 2 | QA below `--threshold` (artifacts are still written) |
| 3 | no readable material in `--input` |
| 4 | nothing to build from (no entities, no nodes, no graph) |
| 5 | unexpected error; traceback on stderr, artifacts keep the previous state |

## Failure behaviour

- A model answer that is missing → that chunk is skipped, the graph is built from
  the rest, `status=partial` if coverage or queries fall below the threshold.
- An entity whose quote is not in the paragraph → dropped with
  `entity_not_grounded`; the deterministic entities still carry the graph.
- A relation whose endpoints are not grounded → dropped with
  `endpoint_not_resolved`.
- Two papers disagreeing about the same label → two nodes plus a conflict record,
  never one merged node.
