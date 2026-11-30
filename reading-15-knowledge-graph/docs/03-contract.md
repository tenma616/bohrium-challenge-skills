# Contract

## result.json

| field | content |
|---|---|
| `case_id` | from `case.json` |
| `task` | fixed string `literature knowledge graph` |
| `status` | `ok` when `qa.passed`, else `partial` (never `ok` when a high-severity issue exists) |
| `papers` | `source_id`, title, doi, year, authors, paragraph count, licence per paper |
| `graph` | the validated graph (nodes, edges, adjacency, stats, issues) |
| `entities` | shorthand for `graph.nodes` |
| `relations` | shorthand for `graph.edges` |
| `aliases` | merge decisions: rule, labels, entity id, evidence |
| `conflicts` | refused merges: label, members with descriptors, reason, resolution |
| `queries` | `queries[]` plus `stats{total, answered, unanswered, answer_rate}` |
| `evidence` | flat index of every entity and edge span |
| `stats` | node/edge counts, by type, by relation, direct vs weak, coverage, qa score |
| `qa` | `summary` and `issues` from the checks |
| `uncertainty` | contract fields with no counterpart, failed QA classes, refused merges |
| `notes` | free-form run notes |
| `artifacts` | file names written next to `result.json` |

Every field named in `output_contract.fields` is also present at the top level:
`graph`, `entities/nodes`, `relations/edges/triples`, `aliases`, `conflicts`,
`queries/answers`, `evidence/sources/provenance` and `stats/counts` map onto the
sections above; `status` copies `status`; `graph` maps to the graph object. A field
with no counterpart is set to `null` and explained in `uncertainty` — it is never
invented.

## Node

```json
{"entity_id": "E:material:ee26e7485c", "label": "Thin-film lithium niobate",
 "type": "material", "labels": ["TFLN", "Thin film LiNbO3", "Thin-film lithium niobate"],
 "surface_forms": ["TFLN", "Thin film LiNbO3", "Thin-film lithium niobate"],
 "sources": ["S1", "S2"], "mentions": 8,
 "provenance": [{"source_id": "S1", "paragraph_id": "S1-P1", "quote": "Thin-film lithium niobate",
                 "char_start": 0, "char_end": 27, "verbatim": true}],
 "rules": ["acronym_definition", "model"]}
```

`entity_id` is `E:<type>:<sha256(folded label)[:10]>` — stable across runs. When a
conflict splits two same-label objects, the id gains `:<source_id>`.

## Edge

```json
{"edge_id": "R0001", "subject": "E:system:6f96d9d58c", "relation": "uses",
 "object": "E:material:ee26e7485c", "direction": "subject_to_object",
 "support": "direct", "source_id": "S1", "paragraph_id": "S1-P3",
 "quote": "We fabricated the Mach-Zehnder modulator on a 6-inch TFLN wafer.",
 "char_start": 397, "char_end": 469,
 "qualifiers": {"condition": "", "magnitude": "", "direction": ""},
 "confidence": 0.85, "confidence_basis": "the sentence states the relation directly",
 "subject_surface": "Mach-Zehnder modulator", "object_surface": "TFLN", "indirect": false}
```

`support` is `direct` only when both endpoint surfaces occur in the quoted sentence;
otherwise `weak` and `indirect: true`. `char_start`/`char_end` index the paragraph
text exactly as supplied (no whitespace folding).

## Aliases and conflicts

```json
{"alias_id": "A003", "entity_id": "E:material:ee26e7485c",
 "a": "E:material:ee26e7485c", "b": "E:material:ee26e7485c", "rule": "M2",
 "basis": "M2: definition links 'TFLN' and 'Thin-film lithium niobate'",
 "labels": ["TFLN", "Thin-film lithium niobate"], "sources": ["S1", "S1"],
 "evidence": [{"source_id": "S1", "paragraph_id": "S1-P1", "quote": "...", "char_start": 0, "char_end": 27}]}
```

```json
{"kind": "same_name_different_object", "label": "sample A", "type": "material",
 "members": [{"label": "sample A", "source_id": "S1", "paragraph_id": "S1-P1",
              "quote": "sample A", "descriptors": ["100gb/s", "6inch"]},
             {"label": "sample A", "source_id": "S2", "paragraph_id": "S2-P1",
              "quote": "sample A", "descriptors": ["3inch"]}],
 "reason": "identical label but incompatible numeric descriptors",
 "resolution": "keep_separate"}
```

## QA

```json
{"summary": {"nodes": 14, "edges": 3, "issues": 2, "by_kind": {"orphan_nodes": 1},
             "by_severity": {"low": 2}, "coverage": 0.9167, "answered_queries": 3,
             "score": 0.981, "threshold": 0.8, "passed": true},
 "issues": [{"kind": "orphan_nodes", "severity": "low", "detail": "3 entities have no relation"}]}
```

`score = max(0, 1 - penalty / (3 × nodes))` with penalty `high 3 / medium 1 / low 0.4`.
`passed` requires `score ≥ threshold` **and** no high-severity issue, so a single
invented entity cannot be averaged away.

## Files

| file | content |
|---|---|
| `result.json` | the contract payload |
| `graph.json` | nodes, edges, stats, graph issues |
| `graph.md` | human-readable node/edge tables plus alias and conflict sections |
| `queries.md` | each question, its type, answer and evidence table |
| `aliases.json` | merge decisions and refused merges |
| `evidence_index.md` | every span with its quote, for spot checks |
| `qa_report.json` | QA summary and issues |
