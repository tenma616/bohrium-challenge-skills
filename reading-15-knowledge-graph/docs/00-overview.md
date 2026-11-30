# Paper knowledge graph — one page

**What it is.** A Skill that turns a small corpus of papers into a knowledge graph you can
*check*: every entity and every relation carries the paragraph id it came from and the
verbatim sentence that supports it. Claims that cannot be located in the text are dropped,
not smoothed over.

**Why it looks different from "summarise the papers".** A summary is a paragraph you have to
trust. This is a graph you can audit: pick any edge, read its quote, open the paragraph named
next to it, and decide for yourself. Refusals are part of the output — when two mentions look
alike but describe different objects, the graph keeps them apart and says why.

| | this skill | one-shot extraction (baseline) |
|---|---|---|
| entities with a verbatim locator | **1.00** | 0.00 |
| relations whose quote contains both endpoints | **1.00** | 0.00 |
| alias decisions with a written basis | 9 | 0 |
| same-label-different-object cases caught | 1 | 0 |
| questions answerable from the graph | **3/3** | 2/4 (no evidence) |
| quality score (own verifier) | **0.981 pass** | not checkable |
| model requests for the demo corpus | 2 | 1 |

Both columns use the same corpus, the same verifier and the same query set; the baseline is
"one pass over the whole text, every capitalised phrase becomes a node, co-occurrence becomes
an edge", which is what a competent agent does without this Skill.

## Three questions it can answer

| question | answer | backed by |
|---|---|---|
| Is `sample A` the same object in both papers? | **No.** S1's sample is a 6-inch / 100 Gb/s wafer, S2's is a 3-inch wafer; the graph keeps two nodes and records the conflict. | 4 spans |
| What is related to the Mach-Zehnder modulator? | uses Thin-film lithium niobate; evaluated on `sample A` in each paper. | 3 edges |
| Which papers mention the modulator? | both, with the mention paragraphs. | 8 spans |

## Try it

```bash
python3 scripts/cli.py all --input /input --work /app/work --out /app/output
```

Outputs: `result.json` (contract fields), `graph.svg` (the picture), `graph.md` (the report a
reviewer reads), `queries.md`, `evidence_index.md`, `aliases.json`, `qa_report.json`.

## Honesty rules that shape the output

1. A mention that cannot be found verbatim in its paragraph is dropped and counted.
2. A relation whose quote is missing or does not contain both endpoints is rejected or marked
   `weak` — never upgraded silently.
3. Merging needs evidence (definition, compatible descriptors, explicit *also known as*);
   merging is never done "because it looks similar".
4. Every count in `graph.md` comes from the run, not from this document.

## Where things are

| file | what it shows |
|---|---|
| `SKILL.md` | how an agent should call this, and what each step guarantees |
| `docs/01-approach.md` | the pipeline and why each stage is deterministic |
| `docs/03-contract.md` | exact field names and the meaning of each status |
| `docs/04-benchmark.md` | the A/B above, with the command that reproduces it |
| `docs/05-limitations.md` | what this deliberately does **not** do |
| `docs/06-evidence-index.md` | claim → artefact → test → what would falsify it |
| `docs/07-reviewer-guide.md` | a ten-minute review path |
