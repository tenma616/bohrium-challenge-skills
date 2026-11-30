# Bohrium campus challenge — agent skills

Nine self-contained Skills submitted to the *玻尔科学空间高校挑战赛 · 北京化工大学分站赛* (Playground /
Bohrium) reading and writing tracks. Every folder is a complete Skill bundle: `SKILL.md` (the contract
an agent loads), `scripts/` (deterministic pipeline, standard library only), `docs/` (method, usage,
output contract, benchmark, limitations, reviewer guide), `environment/resources.yaml`, and `evidence/`
(demo run artifacts, figures, test log).

Nothing here calls a hosted model. The pipelines are deterministic: same input → same output, so any
number in this README can be reproduced by re-running the CLI on the fixture that ships with the skill.

## Reading track

| folder | challenge | what the Skill does | measured in the skill's own benchmark |
|---|---|---|---|
| [`reading-01-pdf-parse`](reading-01-pdf-parse/SKILL.md) | 阅读01｜文献文档解析 | PDF → verbatim text, reading order, tables, formulas, per-block anchors back to page + block id | order agreement 1.00 vs 0.44 (naive), 22/22 anchors resolve |
| [`reading-03-translate`](reading-03-translate/SKILL.md) | 阅读03｜文献翻译 | paragraph-level translation with a locked glossary and placeholder protection for numbers, units, citations, figure refs, formulas | 9/9 units, 22/22 protected spans restored, 0 missing |
| [`reading-10-notes`](reading-10-notes/SKILL.md) | 阅读10｜文献总结与结构化笔记 | section-aligned notes, paper card, knowledge items, every field anchored to a paragraph | section coverage 1.00 vs 0.13, anchors 22, QA 1.00 vs 0.00 |
| [`reading-14-nanopub`](reading-14-nanopub/SKILL.md) | 阅读14｜Nanopublication | splits a paper into atomic claims, each with a verbatim quote + character offsets, exported as four-graph TriG/N-Quads | 19 claims, 912 quads, round-trip re-parsed OK, verbatim 1.00 |
| [`reading-15-knowledge-graph`](reading-15-knowledge-graph/SKILL.md) | 阅读15｜文献知识图谱构建 | entities, aliases, merge/refuse decisions, typed relations, answerable queries — all evidence-backed | 14 nodes / 3 edges, anchor rate 1.00 vs 0.00, 1 conflict kept apart |

## Writing track

| folder | challenge | what the Skill does | measured |
|---|---|---|---|
| [`writing-04-references`](writing-04-references/SKILL.md) | 写作04｜参考文献与引用管理 | inserts citations at the clause that needs support, renumbers in first-mention order, dedupes libraries, verifies each citation against the claim | 13 records → 10 works, 3 merges + 1 refusal, 0 unsupported citations |
| [`writing-08-intro-related`](writing-08-intro-related/SKILL.md) | 写作08｜引言与相关工作写作 | background → grouped related work → evidence-derived gap → contributions mapped to figures/results | comparisons 2 vs 0, gaps with evidence 4, contributions mapped 2/3, filler 0 |
| [`writing-09-methods`](writing-09-methods/SKILL.md) | 写作09｜方法与实验章节写作 | methods/experiments prose from material: ordered pipeline, hyper-parameters, baselines, statistics, reproduction info, stated conflicts | coverage 7 vs 4 categories, numbers-with-source 129/129 vs 0/8, self-check 1.00 vs 0.76 |
| [`writing-13-latex`](writing-13-latex/SKILL.md) | 写作13｜LaTeX 写作与编译 | static diagnosis of a LaTeX project (structure, refs, cites, packages, tables, template), replay-verified automatic fixes, real compile when an engine exists | 15 findings across 14 classes, 9 → 5 high, 5 edits applied + 7 justified refusals, patch replay byte-identical |

## How to try one

```bash
cd reading-03-translate
python3 scripts/cli.py all --input /path/to/case_dir --work /tmp/work --out /tmp/out
python3 -m pytest tests -q          # the skill's own acceptance tests
```

Each `docs/07-reviewer-guide.md` gives a ten-minute review path: which figure to open first, which
one edge or one paragraph to spot-check, and the five ways to falsify the claim.

## Honest limits

- Reported scores come from the platform's grader, not from this repo; the numbers above are the
  Skills' own benchmark metrics on fixtures that ship with each folder.
- `reading-01` uses OCR only when a page has no text layer, and says so per page.
- `writing-13` can only *promise* a compiled PDF when a TeX engine is present; without one it emits
  the exact command sequence and marks the build `compile_not_verified`.
- Demo artifacts were produced from fixtures, not from the hidden evaluation cases.
