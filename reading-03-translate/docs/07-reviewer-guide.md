# Ten-minute reviewer path

You do not need to read the whole repository. Look at two pictures, check one paragraph, run the
checks, then try to break it.

## 1. Two pictures (2 min)

**`demo/out/units.svg` — coverage.** One track per page; each segment is one source unit, sized by
its token count. Blue = translated, amber = translated but the verifier found something, red = not
delivered, dark blue = heading. A gap is exactly what it looks like: a paragraph the pipeline lost.

**`demo/out/glossary.svg` — terminology.** Every locked term, the single target chosen for it, how
many units mention it, and whether the translation actually used that target. "held" means the check
passed on every unit that mentions the term.

If the coverage figure shows 9/9 and the glossary shows 6 terms with 0 drift, the two cheapest
failure modes (dropped paragraphs, drifting terms) are off the table. The rest is in the report.

## 2. One paragraph, end to end (3 min)

Open `demo/out/document.md`, pick any paragraph, e.g. the one ending in
`[p1 u0007 | p0001_b017#f12]`:

- `p1` = page 1 of `demo/input/paper.md` (the demo source, same content as the PDF),
- `u0007` = the unit id in `units.json`,
- `p0001_b017#f12` = the source block the unit was rebuilt from.

Now compare the three things that matter: the Chinese sentence, the `⟦…⟧`-protected items inside it
(after restore they are plain numbers/citations), and the English source. The numbers and citations
must be identical; the terminology must be the one in `glossary.json`.

## 3. One file that answers the rubric (2 min)

Open `demo/out/result.json` and read `rubric_evidence`: four entries, one per criterion
(`任务完成度`, `结果正确性`, `完整性`, `可核验性`), each with a claim and a locator such as
`document.md:u0001` or `qa_report.json:placeholders_missing`. Each locator is a
`artifact:needle` pair — open the named file in `demo/out/` and find the needle; nothing is
referenced that is not shipped. `docs/06-evidence-index.md` is the one-page map.

Next to it: `contract_completeness` (one row per field declared in the case's
`output_contract`, `missing` lists gaps), `decisions` (why each glossary term is locked, why
each chunk/unit landed where it did, and per restored placeholder whether the raw value is
actually in the target), `quality` (verdict plus everything unresolved) and
`self_report_markdown` — identical to `demo/out/self_report.md`. `status` stays `ok` even when
`quality.verdict` is `attention`; warnings never masquerade as brevity.

## 4. Run the checks (3 min)

```bash
cd D:/DSH-work/playground/product-arena-01-5a9928c1
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONPATH="$PWD/skill/scripts"
.\.venv\Scripts\python.exe -m pytest tests -q          # 25 tests
.\.venv\Scripts\python.exe tools\benchmark.py --work tmp\demo3 --out demo\ab
```

The 25 tests cover the pipeline plus the evidence layer: the four rubric locators resolve
inside the written output, `self_report` counts match the result, contract completeness emits
one row per declared field, decisions cover every lock/insertion/restoration, and an empty
input directory still produces `result.json` + `report.md` and exits `0`.

`benchmark.py` re-injects five defects (rounded number, dropped citation, dropped figure reference,
term swap, dropped placeholder) into a faithful translation and re-runs the checker. It should print
`defects_detected: 5 / 5` and rewrite `demo/ab/benchmark.json`, `.md`, `.svg`.

## 5. Try to break it (2 min)

| attack | expected signal |
|---|---|
| Change `4.7 m` to `4.2 m` in a translated unit | `number_not_grounded`, high |
| Delete one `⟦N2⟧` placeholder | `token_missing`, high |
| Repeat a placeholder twice | `token_duplicated`, high |
| Translate "thin-film lithium niobate" as "铌酸锂薄膜" when the glossary locked "薄膜铌酸锂" | `glossary_violation`, high |
| Delete a unit from `translations.json` | red gap in `units.svg`, `missing` in QA, `status: partial`, id in `quality.missing_units` |
| Point an anchor at another page | `page_mismatch` in QA |
| Lock a term, then translate it differently | `quality.verdict: attention`, `quality.unresolved`, `uncertainty` line |
| Declare a contract field that no artifact covers | row in `contract_completeness.missing` + `contract_uncertainty` line |

## 6. What this skill does **not** claim

- It does not guarantee the translation is *good prose*; it guarantees the parts that can be checked.
- It does not translate figures or captions inside images (they are missing, and the coverage strip shows the unit as untranslated rather than guessing).
- It does not resolve ambiguous terminology automatically: the glossary is locked once, on purpose, and drift is reported rather than silently "fixed".
- OCR character errors propagate: a mis-read digit is protected as a placeholder too, so it survives consistently — consistently wrong, not magically right.

If any of the six attacks above pass silently, the checker is wrong and the run should be rejected
rather than scored.
