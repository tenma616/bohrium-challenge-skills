# Example case (ILLUSTRATIVE ONLY)

`examples/example_case.json` is a **synthetic toy case** (`EXAMPLE-ONLY-labels-001`),
invented to exercise the Skill's scripts locally. It is NOT an official Playground case and
its output is NOT an official result. Hidden cases differ: always read `/input/case.json`.

## What the toy case contains

- Figure size 800×420 px; SVG toy figure (we generate only labels + two rectangles in the
  demo, to keep the package text-only).
- `requested_languages`: `["en", "zh"]`.
- `bilingual_required: true` with per-label `en`/`zh`/`bilingual` supplied text.
- Font requirements: Latin Arial, CJK Noto Sans CJK SC, 6–12 pt, default 9 pt, normal weight,
  line height ratio 1.15.
- Three labels:
  - **L1** typo: `"Actve site"` → en `"Active site"`, zh `"活性位点"`. Tests typo correction
    and bilingual table mapping.
  - **L2** unit normalization: `"5 mMolar"` → en/zh `"5 mM"` (bilingual zh table
    `"5 mmol/L (5 mM)"` is also supplied, testing pair parity: digits and unit preserved).
  - **L3** long label: `"Significantly increased expression in treated samples vs. control
    (n = 3)"` → same en text with wrapping (box 190×60 px at 9 pt → 3 lines), zh
    `"处理后样本中的表达显著升高（对照组，n = 3）"`. Tests wrapping and qualifier preservation
    (`n = 3`).

## What the demo does (`scripts/run_example.py`)

1. `inspect_case.py` → `examples/demo_output/work/case_map.json`.
2. Authored `label_plan.json` (in the demo script; in a real case the agent authors it after
   reading the case).
3. `label_plan.py validate` → 0 issues; warnings show the intended unit-normalization
   warning (5 mMolar → 5 mM is a warning to review, not a block).
4. `label_plan.py bilingual` → 3 bilingual labels; parity gaps: none for digits/symbols
   dropped.
5. `layout_check.py` → all labels fit (`ok: true`): L1/L2 single line, L3 English 3 lines
   inside 60 px; Chinese 1 line.
6. Toy SVG per requested version (`figure_en.svg`, `figure_zh.svg`) written with replacement
   text only; no extra languages.
7. `label_verification_table.json` with 3 labels × 2 versions = 6 rows.
8. `result.json` with case_id + contract fields + status/evidence/uncertainty/change_record.
9. `verify_outputs.py --strict` → PASS.

The demo does not call any hidden case or external service, and does not rely on fonts being
installed (SVG text only). In a real run, raster rendering/OCR depends on the judge
environment; the Skill instructs honest handling when tools are absent.

## How the demo differs from the hidden cases

- Hidden cases may supply raster figures, different schemas, single-language versions only,
  bilingual image layouts, different font rules, CSV verification tables, or output names.
- Hidden cases may not provide per-language replacement dicts exactly as in the toy case;
  the agent reading case.json fills `label_plan.json` accordingly.
- Hidden cases evaluate 3 fixed cases; a case's own `output_contract` is authoritative over
  the names used here.
