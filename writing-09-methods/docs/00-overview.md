# 00 · Overview (one page)

**Task**: `product-arena-05-64faa4a2` — 写作09｜方法与实验章节写作. Human review only.
Deliverable: a Skill that turns a messy ML experiment package into a **Methods + Experiments**
section where every number is traceable, every contradiction is reported, every missing
reproduction detail becomes a question.

## Key numbers (verified on `demo/input`, 8 material files)

| metric | value | where it comes from |
| --- | ---: | --- |
| self-check score | **1.0000** (11/11 checks, penalty 0) | `demo/out/self_check.md` |
| passed | **True**, threshold 0.8, high-severity failures 0 | `check.py` C01–C11 |
| element coverage | **32/35 required fields = 0.954** | `demo/out/coverage.svg`, `elements.json` |
| source / calc / conflict markers | **172** in the two sections | `compose.py` `marker_count` |
| material conflicts reported | **4** (1 `value_conflict`, 2 `condition_mixup`, 1 `number_without_source`; 3 high) | `demo/out/methods.md` C1–C4 |
| follow-up questions | **10** (5 high) | `demo/out/gaps.md` |
| output size | Methods 16,576 chars / 188 lines, Experiments 3,914 chars / 54 lines | `demo/out/result.json` |
| rubric evidence | **4/4** criteria mapped to a real `artifact:line-range` in this run's own output | `demo/out/result.json` → `rubric_evidence` |
| completeness disclosure | 32/35 fields filled, **0 missing**, **3 `needs follow-up`** with the conflict id each; sparse packages disclose every missing field as a gap with an id | `demo/out/self_report.md` |
| A/B self-check | pipeline **1.0000 passed** vs one-shot **0.7576 failed** (2 high failures) | `demo/ab/benchmark.md` |
| A/B citation ratio | pipeline **129/129 = 100%** vs one-shot **0/8 = 0%** | `tools/benchmark.py` |
| runtime | **~1.5 s** for the full `all` pipeline (stdlib only, no network, no model call) | measured on the fixture package |

## Three commands

```bash
# inside the Harbor container
python3 "$SKILL_DIR/scripts/cli.py" all --input /input --work /app/work --out /app/output

# local reproduction of the demo
python3 skill/scripts/cli.py all --input demo/input --work demo/work --out demo/out
python3 -m pytest tests -q        # 20 passed
```

## Four review criteria -> artifacts

| 考察点 | what the reviewer can check | artifact |
| --- | --- | --- |
| 写得全 (complete) | six directions × seven element categories, each required field either filled or explained; the Methods completeness matrix maps every task requirement to where it is written; anything absent from the materials is a `missing (must ask the author)` item with a gap id | `coverage.svg`, `elements.json`, `methods.md` §Completeness matrix, `self_report.md`, `gaps.md` |
| 写得准 (accurate) | every number has `^[src:file:line]` or `^[calc:file]`; train/validation/test never silently swapped; conflicts reported instead of resolved; `evidence_index.md` states, per extracted element, the char range and how the value was judged | `methods.md`, `experiments.md`, `evidence_index.md`, `methods.md` §Material conflicts |
| 做得着 (reproducible) | version, environment, commands, seed list, repeats, split procedure, metric formula, evaluation data; every step carries a gate/condition line (or states that the material gives none) | `methods.md` §Procedure, §Reproduction checklist, `evidence_index.md` |
| 说得住 (defensible) | limitations tied to concrete failure scenarios; no causal/overclaim language; conclusions bounded to measured evidence; `rubric_evidence` records the claim, artifact and locator per criterion | `methods.md` §Limitations, `experiments.md` §Limitations, `check.py` C07/C08, `result.json` → `rubric_evidence` |

## Figures (screenshots in `demo/out/figures/`)

| figure | what it shows |
| --- | --- |
| `pipeline.svg` | 7 ordered steps, each with inputs → operation → outputs → gate-condition |
| `coverage.svg` | 7 element categories × filled / needs-follow-up / missing |
| `provenance.svg` | every parameter value → the material file that states it |
| `design.svg` | dataset × split counts × seed sweep × repeats |

## What makes this different from one generation pass

The pipeline is a **fact extractor with a citation discipline**, not a prose generator. It reads
the material package, builds a typed element graph where every value carries `file:line`, renders
the two sections from that graph, and then re-reads its own output with a checker that has 11
independent failure modes. The A/B column of `04-benchmark.md` is the control experiment: the
one-shot draft is fluent but untraceable, and the same checker fails it.

## Honest degradation

- Missing config / log / metrics / dataset card / draft / code: the stage records a material
  issue, the corresponding element fields become `missing`, and `gaps.md` asks for them.
- No `case.json`: `case_id` is empty and the pipeline still emits the sections; status becomes
  `partial` (see `03-contract.md`).
- A figure that cannot be rendered is replaced by a 200 px "figure unavailable" SVG; the rest of
  the deliverable is unaffected.
- No network, no LLM, no third-party package at runtime: the same input always produces the same
  bytes (banner digest in every figure footer).
