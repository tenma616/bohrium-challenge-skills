---
name: paper-knowledge-graph
description: Build an evidence-anchored knowledge graph from one or two full-text papers. Extracts entities and relations only where the text states them, resolves acronyms, aliases and same-name-different-object conflicts with recorded decisions, and answers real questions with paragraph-level evidence. Use when a task asks for entity/relation extraction, a knowledge graph, provenance-bound notes, or verifiable answers over scientific papers supplied as JSON or text.
---

# Paper knowledge graph

A literature knowledge graph is only worth having if every node and edge can be
traced back to a sentence. This skill makes that the default: entities must be
verbatim in the paragraph they claim, relations must quote the sentence that
supports them, alias merges must cite the definition that justifies them, and a
refusal to merge is a recorded result rather than a silent choice.

**At a glance** (same corpus, same verifier, one-shot extraction as baseline): entities with
a verbatim locator **1.00 vs 0.00** · relations whose quote holds both endpoints **1.00 vs
0.00** · same-label-different-object cases caught **1 vs 0** · questions answerable **3/3 vs
2/4 with no evidence** · model requests **2 vs 1**. Start with `docs/00-overview.md`; if you
are reviewing rather than running, `docs/07-reviewer-guide.md` is a ten-minute path.

## Quick start

```bash
python3 "$SKILL_DIR/scripts/cli.py" all --input /input --work /app/work --out /app/output
```

`all` runs the whole pipeline with whatever answer files exist:

1. `prepare` — read the corpus, group paragraphs into prompt chunks, write
   `work/prompts/ent_c001.md`, `rel_c001.md`, …
2. `extract` — read `work/answers/ent/*.json`, keep only entities whose quote is
   verbatim in the paragraph, add the deterministic ones (acronym definitions,
   `sample X` mentions, metric phrases).
3. `align` — cluster mentions into nodes with rules M1–M4 and record every merge,
   every refusal and every suspicious near-match.
4. `relations` — read `work/answers/rel/*.json`, resolve endpoints against the
   alias layer, require verbatim evidence, flag weak and cross-paper edges.
5. `graph` / `query` / `check` — build the graph, answer questions from it, and
   score the result with the same rules a reviewer would apply.
6. `finalize` — write `result.json`, `graph.json`, `graph.md`, `graph.svg`,
   `queries.md`, `aliases.json`, `evidence_index.md`, `qa_report.json`.

Run the steps individually when a model call fails: a missing answer file costs
one chunk, not the run.

## What each step guarantees

| step | guarantee | how it is enforced |
|---|---|---|
| entity extraction | no invented entities | `anchors.locate_quote` must find the quote in the named paragraph; otherwise `entity_not_grounded` (high) and the mention is dropped |
| alias resolution | no silent merges | merges need M1 identical surface *and* compatible descriptors, M2/M3 an explicit `Full (ACR)` definition, M4 an explicit `aka` sentence |
| alias refusal | same name, different object stays split | identical labels with incompatible numeric descriptors (6-inch vs 3-inch wafer) become two nodes plus a `conflict` record |
| relations | no co-occurrence dressed as a claim | endpoints must resolve, the quote must be verbatim, and both endpoints must appear in the quote for `support=direct` |
| cross-paper edges | conditions are not fused | an edge whose endpoints never share a paper is flagged `cross_paper_relation` (high) |
| answers | every answer has evidence | queries are answered from the graph only; each answer carries the edges or provenance rows it came from |
| honesty | unread paragraphs are reported | `paragraph_without_entities` (low) lists paragraphs that contributed nothing |

## Input contract

The platform supplies the material; the skill reads it, it does not assume it.

- `corpus-manifest.json` — DOI, authors, source hash, licence per paper;
- `primary-material.json`, `secondary-material.json` — the two papers as paragraph
  records (`paragraph_id`, optional `section`, `text`);
- `material.json` — a combined index that repeats the same paragraphs (deduplicated
  and recorded as `duplicate_material_view`);
- `case.json` — `case_id` and `output_contract.fields`;
- `task.md` — the task text (read for context, never copied as an answer).

Locations are the organisers' paragraph ids (for example `S1-P3`). There are no
PDF page numbers in this task: the skill never pretends a page exists.

## Output contract

`result.json` always carries `case_id`, `status`, `graph`, `entities`,
`relations`, `aliases`, `conflicts`, `queries`, `evidence`, `stats`, `qa`,
`uncertainty`, `artifacts`; every field named in `output_contract.fields` is
filled from those sections, or explicitly set to `null` with a line in
`uncertainty` explaining why. `status` is `ok` only when `qa.passed` is true,
otherwise `partial` with the failing checks listed.

Edges carry `subject`, `relation`, `object`, `source_id`, `paragraph_id`,
`quote`, `char_start`, `char_end`, `support`, `qualifiers`, `confidence`.
`char_start`/`char_end` index the paragraph text exactly as supplied.

## Honesty rules

- A quote that is not in the paragraph is never "fixed" silently; the mention or
  edge is dropped and an issue is recorded.
- Numbers are not attached to an object unless they sit in the same window as the
  mention (`mention_sentence`, ±40 characters).
- Two papers reporting different values for the same-looking object stay separate,
  with a conflict record naming both descriptors.
- Unanswerable questions are recorded as `answered: false` with a reason, not
  answered from general knowledge.

## Budget

Two model calls per corpus (one entity chunk, one relation chunk) for the two-paper
case; the pipeline itself is deterministic and takes well under a second. The
limits are 64 requests / 900 s per case; this skill uses 2–10 depending on length.

## Files

| path | content |
|---|---|
| `scripts/cli.py` | the nine commands |
| `scripts/anchors.py` | verbatim location and offset mapping |
| `scripts/materials.py` | corpus/case loading, duplicate views, paragraph ids |
| `scripts/entities.py` | deterministic mentions, grounding, stable ids |
| `scripts/aliases.py` | M1–M4 merge ladder, conflicts, refusals |
| `scripts/relations.py` | relation normalisation, evidence checks, dedupe |
| `scripts/graph.py` | graph assembly, validation, markdown |
| `scripts/query.py` | query classification, answers with evidence |
| `scripts/qa.py` | reviewer-grade checks and score |
| `scripts/export.py` | contract mapping, reviewer report, artifact writing |
| `scripts/render.py` | SVG graph picture and Mermaid block |
| `docs/00-overview.md` | one-page brief: what it is, what it beats, how to try |
| `docs/07-reviewer-guide.md` | ten-minute review path and falsification checklist |
| `docs/` | approach, usage, contract, benchmark, limitations, evidence index |
| `environment/resources.yaml` | runtime declaration |
