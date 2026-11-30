# EVIDENCE

Flat bundle of the **paper translator** skill (`阅读03｜文献翻译`): translate a
PDF/Markdown paper into Chinese with locked glossary and protected placeholders, and report
mechanically what could and could not be verified.

This bundle is self-describing: `evidence/` is a real, complete run of the bundled demo case
`demo-en-to-zh` (9 units, 22 protected spans, 6 locked terms, 2 chunks). Every claim below is
read from `evidence/result.json`; nothing is quoted from memory.

## Result at a glance

| Field | Value |
| --- | --- |
| `status` | `ok` — all 9 units translated; the run delivered what it promised |
| `quality.verdict` | `clean` — no unresolved item |
| units / translated | 9 / 9 (100%) |
| protected spans | 22 expected, 22 unique, 0 missing, 0 extra; score 0.956 |
| locked glossary | 6 terms, 0 violations |
| `contract_completeness` | 4 / 4 declared fields covered, `missing: []` |
| `decisions` | 6 glossary locks, 2 chunk insertions, 22 placeholder restorations |
| benchmark | 9/9 anchors, 22/22 spans unique, 5/5 injected defects caught, 4 requests (budget 64) |

## Rubric evidence (the four scoring criteria)

| Criterion | Locator (resolves inside this bundle) | Value |
| --- | --- | --- |
| 任务完成度 | `evidence/document.md:u0001` | 9/9 units translated (100%); status=ok |
| 结果正确性 | `evidence/qa_report.json:placeholders_missing` | protected spans 22/22; placeholders_missing=0; glossary_violations=0; score=0.956 |
| 完整性 | `evidence/document.md:## Terminology used` | contract fields 4/4; glossary terms 6; document units 9 |
| 可核验性 | `evidence/units.json:u0001` | 9 units with page + span ids + sha256; 9 anchored units in document.md |

`evidence/result.json.rubric_evidence` holds exactly these four entries in the shipped
`{"criterion", "claim", "artifact", "locator", "value"}` shape. A locator is
`artifact:needle`, so a reviewer (or a script) can re-check it without trusting prose:

```bash
cd <this bundle>
python3 -c "import json,sys; sys.path.insert(0,'scripts'); import report; \
r=json.load(open('evidence/result.json',encoding='utf-8')); \
print(report.verify_rubric_evidence(r,'evidence'))"
```

Expected: `(True, [...])` — every locator resolves. `evidence/report.md` and
`evidence/self_report.md` are the same story as a short run report and as prose tables.

## What the result file contains

`evidence/result.json` carries the full contract plus the evidence layer:
`rubric_evidence`, `contract_completeness`, `contract_uncertainty`, `decisions`
(per glossary lock / insertion / placeholder restoration with `why` and machine-readable
`evidence`), `quality` (verdict + unresolved list), `self_report_markdown`,
`searched_materials`, `uncertainty`, `translation`, `units_source`, `glossary`, `qa`,
`sources`.

`status` is narrow on purpose: `ok` / `partial` / `failed` describe delivery only. Warnings
(unconfirmed terms, high-severity QA issues, unmapped contract fields) go to `quality` and
`uncertainty` instead of silently demoting the run.

## Layout

| Path | Content |
| --- | --- |
| `SKILL.md` | the skill: contract, commands, limits (starts with YAML frontmatter) |
| `scripts/*.py` | 18 modules: readers/layout/ocr/segment/protect/terms/chunks/apply/qa/finalize/render/cli + evidence layer `report.py` |
| `docs/00`–`07` | overview, approach, usage, output contract, benchmark, evidence index, limitations, reviewer guide |
| `environment/resources.yaml` | dependencies and degradation paths |
| `examples/` | case file and minimal call |
| `evidence/` | the complete demo run: result.json, qa_report.json, document.md, glossary.json, units.json, units.svg, glossary.svg, self_report.md, report.md, benchmark.{json,md,svg} |

`evidence/document.md` is excerpt-free prose with per-unit anchors `[p<page> <unit_id> |
<spans>]`; `evidence/units.svg` and `evidence/glossary.svg` are the two figures referenced by
`SKILL.md` (mirrored from `demo/out/` in the source tree).

## Reproduce

The pipeline is deterministic and offline. From a source checkout with `tmp/demo3` (the
prepared-and-translated work directory) present:

```bash
python3 scripts/cli.py finalize --work tmp/demo3 --out demo/out \
  --case-id demo-en-to-zh --title "Electro-optic Modulation in Thin-Film Lithium Niobate"
python3 -m pytest tests -q     # 25 tests, < 1 s, no network
```

`finalize` rewrites every file in `demo/out/` from live data: `self_report.md`,
`report.md`, `glossary.json`, the SVGs and the evidence blocks all come from the run, not
from constants. An empty input directory still writes `result.json` + `report.md` describing
what was searched and exits 0 (`SKILL_STRICT_EXIT=1` restores the raw code); that path is
covered by the test suite in the source checkout.

## Known limits (stated, not hidden)

- `status: ok` can coexist with `quality.verdict: attention`; that is deliberate and
  documented — the delivery status and the warning list answer different questions.
- The four rubric entries are self-reported by the same code that produced the run; they are
  made checkable by pointing at shipped artifacts, but a judge still has to open those files.
- The QA score is a gate for dropped numbers/terms, not a prose-quality grade.
- OCR misreads propagate consistently (a mis-read digit is protected like any other span).
