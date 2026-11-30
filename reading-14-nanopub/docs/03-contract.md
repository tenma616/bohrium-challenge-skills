# Output contract

`result.json` is the machine-readable answer. Everything else in `/app/output` exists to make it
reviewable.

## Top level

| field | type | meaning |
|---|---|---|
| `case_id` | string | from `case.json`, or `unknown-case` when absent (then noted in `uncertainty`) |
| `task` | string | short description of what was asked |
| `status` | `ok` \| `partial` \| `failed` | `ok` only when the run **delivered what it promised**: claims present, every claim verbatim-grounded, every relation in the 13-item vocabulary, every promised artefact written, every contract field mapped, no high-severity issue, TriG round-trip clean |
| `status_reason` | string | one sentence saying why the run is `ok` or which promise was not kept |
| `generated_at` | string | ISO-8601 UTC timestamp |
| `document` | object | `title`, `authors`, `year`, `doi`, `pages`, `language`, `file_name`, `file_sha256`, `materials` |
| `claims` | array | the atomic assertions (see below) |
| `evidence` | array | one entry per claim: `claim_id`, `unit_id`, `block_id`, `page`, `char_start`, `char_end`, `quote`, `verbatim`, `role` |
| `sources` | array | one entry per material: file name, sha256, pages, text layer, `uri` (`file:///input/…`) |
| `provenance` | object | `paper` (title/authors/year/doi/file hash) and `method` (pipeline, versions, run id) |
| `nanopublications` | object | `format`, `graphs_per_nanopub: 4`, `roundtrip_ok`, `document_hash`, `items[]`, `files[]` |
| `qa` | object | the verifier summary and every issue |
| `counts` | object | `claims`, `verified_evidence`, `pages`, `units`, `chunks`, `requests`, `quads` |
| `uncertainty` | array | everything the run could not establish: plain strings, or objects `{kind, detail}` for delivery shortfalls and `{claim_id, note}` for per-claim doubts |
| `artifacts` | object | artefact name → file name (includes `self_report` and `report`) |
| `contract` | object | the original `output_contract` fields, each mapped to this result |
| `contract_completeness` | object | `{mode, source, fields[], present, total, complete, unmapped[], note}`; each `fields[]` entry names the field, whether it is present, its value kind and a resolvable locator |
| `contract_uncertainty` | array of objects | `{kind, field, detail}` — one entry per contract field with no value |
| `rubric_evidence` | array (4) | `{criterion, claim, artifact, locator, value}` for `任务完成度` / `结果正确性` / `完整性` / `可核验性` |
| `decisions` | array | `{decision_id, kind, why, accepted, evidence}` for each claim split, evidence binding and relation choice |
| `quality` | object | `promised_artifacts`, `delivered_artifacts`, `missing_artifacts`, `unresolved[]`, `requires_attention`, `qa_passed`, `checks{}` |
| `self_report_markdown` | string | the `self_report.md` body, embedded so a single-file reader sees the promised/delivered table |

## Field mapping

The case's `output_contract.fields` may name fields differently. The export maps by pattern
(case-insensitive): `claim|assert|statement|triple` → `claims`, `evidence|quote|span` → `evidence`,
`provenance|source|meta|id` → `provenance`, `qa|quality|check` → `qa`, `status` → `status`,
`markdown|report|document` → `"assertions.md"`, `count|stat` → `counts`. A field that matches
nothing is `null` and named in `uncertainty` — never silently dropped. The same fact is machine
readable in `contract_completeness`: `total` is the number of contract fields, `present` how many
were filled, `complete` is `present == total`, and `unmapped[]` lists the rest. Each `fields[]`
entry looks like:

```json
{"field": "claims", "present": true, "value_kind": "array[19]",
 "locator": "result.json:contract.values.claims"}
```

## Status, quality and unresolved work

`status` is **not** the QA verdict. It answers "did this run deliver what it promised?":

```json
{"status": "ok",
 "status_reason": "delivered what it promised: 19 claim(s) with verbatim evidence, 19 nanopublication(s), all 10 promised artefact(s) written, contract 5/5 fields mapped",
 "quality": {"promised_artifacts": ["result.json", "assertions.md", "…"],
   "delivered_artifacts": ["result.json", "…"], "missing_artifacts": [],
   "unresolved": [], "requires_attention": false, "qa_passed": true,
   "checks": {"all_promised_artifacts_written": true, "claims_present": true,
     "every_claim_has_verbatim_evidence": true,
     "every_relation_in_controlled_vocabulary": true,
     "every_contract_field_mapped": true, "no_high_severity_qa_issues": true,
     "trig_roundtrip_ok": true}}}
```

`ok` requires all seven checks to hold **and** `unresolved == []`. Anything else becomes `partial`
with a `status_reason` that names the shortfall, e.g. a claim whose quote did not re-find:

```json
{"kind": "claims_without_verbatim_evidence", "count": 1, "claim_ids": ["a0003"],
 "detail": "1 claim(s) carry a quote that did not re-find character for character; those claims are in claims[] with evidence.verbatim=false but are not counted as delivered evidence"}
```

and a refused relation:

```json
{"kind": "relations_outside_vocabulary", "count": 1,
 "detail": "1 relation(s) outside the 13-item controlled vocabulary were refused; the claim keeps the raw relation and an unknown_relation issue instead of being exported as a different relation"}
```

Every `unresolved` entry is mirrored into `uncertainty`, so a consumer that only reads
`uncertainty` still sees it.

## Rubric evidence

`rubric_evidence` always has exactly four entries, one per grading criterion, computed from this
run's own data (no constants):

| criterion | typical locator | value |
|---|---|---|
| `任务完成度` | `result.json:counts` | `{claims, with_verbatim_evidence, nanopublications, quads, roundtrip_ok}` |
| `结果正确性` | `evidence_index.md:unit u0005 char 0-103` | `{evidence_verbatim_rate, score, threshold, passed, first_unit, first_span}` |
| `完整性` | `result.json:contract.values` (or `result.json:contract.mode` when the contract has no fields) | `{mode, present, total, complete, unmapped}` |
| `可核验性` | `nanopubs.trig:<hash16>/Head` (or `result.json:nanopublications` when empty) | `{np_uri, np_hash, graphs, quads, …}` |

The locators are checked by a test: the file must exist in the output directory, the JSON path must
walk, the TriG graph IRI must appear, and `evidence_index.md` must contain both the `unit …` and the
`char …` tokens. If an artefact is missing, the criterion stays `complete: false` rather than
pointing at a file that is not there.

## Decisions ledger

`decisions` explains every judgement the run made, in machine-readable form:

| kind | count (demo) | `evidence` payload |
|---|---|---|
| `claim_split` | one per chunk (2) | `chunk_id`, `chunk_chars`, `candidate_units`, `unit_ids`, `claim_ids` |
| `evidence_binding` | one per claim (19) | `unit_id`, `char_start`, `char_end`, `verbatim`, `quote_sha256`, `page`, `block_id`, `file_name` |
| `relation_choice` | one per claim (19) | `relation`, `in_vocabulary`, `vocabulary` (13 values), `subject`, `object` |

Each entry has `why` (a sentence) and `accepted` (false when the decision was refused — e.g. a claim
dropped because its quote was not found), so a reviewer can recompute the decision from the payload
instead of trusting the prose.

## Claim object

| field | notes |
|---|---|
| `claim_id` | `a0001`-style, stable within a run |
| `claim` | one sentence, no coordinations (`;`, `whereas`, `while`, `however`) |
| `subject`, `object` | named entities, never pronouns; `not reported` when the text does not say |
| `relation` | one of 13 controlled relations; `unknown_relation` otherwise |
| `claim_type` | `empirical`, `theoretical`, `methodological`, `comparative` |
| `qualifiers` | `condition`, `population`, `setting`, `magnitude`, `direction`, `timeframe` |
| `evidence` | `unit_id`, `quote` (verbatim, ≤300 chars), `role` (`direct`/`indirect`), `char_start`, `char_end`, `verbatim` |
| `confidence`, `confidence_basis` | self-assessed, with the reason it is that number |
| `uncertainty` | per-claim doubts, e.g. "magnitude not stated in the source" |
| `provenance` | `source` (file, sha256, uri, title, year, doi), `locator` (page, pages, unit_id, block_id, section, role, char offsets, quote_sha256), `run` (pipeline, version, run id, created) |
| `nanopub` | `np_uri`, `np_hash`, `trusty_like` |

`char_start`/`char_end` index the unit text **after whitespace collapsing** (runs of whitespace and
line breaks become one space). This is stated here because it is the one place a reviewer can get a
one-character disagreement: the offsets address the normalised text, and the `quote` is the check.

## Nanopublication serialisation

Each claim becomes one nanopublication with four named graphs (`head`, `assertion`, `provenance`,
`pubinfo`), written in TriG and in N-Quads. Prefixes:

```
np:  http://www.nanopub.org/nschema#
npv: https://w3id.org/np/vocab/claims#      (claim vocabulary used here)
prov: http://www.w3.org/ns/prov#
dct:  http://purl.org/dc/terms/
npx:  http://ns.nanopub.org/nanopub-extras#
pav:  http://purl.org/pav/
foaf: http://xmlns.com/foaf/0.1/
rdfs: http://www.w3.org/2000/01/rdf-schema#
xsd:  http://www.w3.org/2001/XMLSchema#
```

`np_uri` = `https://w3id.org/np/local/<hash16>` where the hash is the SHA-256 of the canonical
assertion graph plus the document hash. These ids are **local and deterministic**: they identify the
claim within this run and let two runs be compared, but they are not registered nanopublications.

`trusty_like` is a `RA…` string shaped like a Trusty URI. It is provided so downstream tools that
expect that shape do not break; the skill does **not** claim Trusty URI validity, because no
signature or registry check is performed.

## QA summary

```json
{"claims": 19, "verified_evidence": 19, "evidence_verbatim_rate": 1.0,
 "atomicity_rate": 1.0, "coverage": 1.0, "candidate_units": 10, "covered_units": 10,
 "issues": 1, "by_severity": {"medium": 1}, "by_kind": {"compound_assertion": 1},
 "score": 0.982, "threshold": 0.8, "passed": true}
```

(`atomicity_rate` here is the shipped `demo/out` run. The A/B benchmark that re-generates answers
with `tools/simulate_claims.py` reaches `0.947` because the simulator leaves one sentence compound;
the verifier flags it instead of dropping it — see `docs/04-benchmark.md`.)

`score = (1 − penalty / (3 × claims)) × (0.7 + 0.3 × coverage)`, penalties weighted high 3,
medium 1, low 0.4. `passed` requires `score ≥ threshold` **and** `evidence_verbatim_rate ≥ 0.9`.
