# Ten-minute review guide

The claim is narrow enough to falsify quickly. Do these four steps in order; each
one names what you should see and what would mean the claim is wrong. Total budget:
ten minutes, and step 3 is the slow one (~4.5 min of pytest, ~4 min of benchmark cold).

## 1. Look at the page map — 2 min

Open `demo/out/layout_p1.svg` in a browser (any browser, no server needed).

What you should see:

- header `Page 1 reading order · 2 columns` and the line
  `blocks=11, columns=2, furniture=2`;
- eleven boxes drawn at their real PDF positions, **badges 0-5 running down the
  left column and 6-10 down the right** — the left column is read to its bottom
  before the right column starts;
- box 0 is the title (blue, `heading`), the other ten are `body` (green); the
  legend says `heading (1)`, `body (10)`, `furniture (2)`;
- the running head at the top and the footer at the bottom are grey **dashed**
  boxes labelled `furniture`, outside the body order;
- the large empty band in the middle is annotated `blank area — no text
  (y 496-803 pt)`; it is a property of the fixture, not a rendering gap.

If the badges alternate left, right, left, right by row, the reading-order claim is
false and the 0.967 number would be unexplained. If furniture sits inside a body
box, the "nothing missed, nothing invented" claim is false.

## 2. Spot-check two anchors — 3 min

Every line of `demo/out/document.md` ends with `[p<page> <block_id>#f<n>]`. Pick two
and find them in `demo/input/paper.pdf`:

| anchor | expected text | expected location on the page |
| --- | --- | --- |
| `[p1 p0001_b003#f1]` | `English text mixed in line 0.` | page 1, left column, bbox `[50, 101, 212, 136.7]` pt |
| `[p2 p0002_b002#f0]` | `中英混排双栏文献 标题` | page 2, top of the left column, bbox `[50, 61, 204, 77.8]` pt |

Ten-second check for the first one:

```powershell
.\.venv\Scripts\python.exe -c "import pymupdf; d=pymupdf.open('demo/input/paper.pdf'); print(d[0].search_for('English text mixed in line 0.'))"
```

You should get a rectangle inside that bbox, around `y 124-137`. The same block is
in `demo/out/blocks.jsonl` with the same page, bbox and `text_sha256`.

Two honest caveats while you check: the demo fixture repeats the same sentences in
both columns and on both pages (only the printed unit token, `Z01L00` vs `Z01R00`,
differs), so match the **coordinates**, not just the string; and the demo input is a
generated two-page paper, not a published article — the 240-page and scanned cases
are the fixtures, `f10` and `f06`.

## 3. Run the tests and the A/B — 4 min

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
# expect: 26 passed  (~4.5 min on this machine; 24 behaviour/evidence tests + 2 rendering tests)

.\.venv\Scripts\python.exe tools\benchmark.py `
  --json demo\ab\benchmark.json --md demo\ab\benchmark.md --svg demo\ab\benchmark.svg
# expect exit 0; order_skill_mean 0.967 vs 0.442, tables 2 with 1 exact, formula carets 2
```

Runtime varies with the OCR model cache (93 s cold, 16 s warm); the **scores must
not move**. The RNG-free pipeline means a second run produces the same numbers.

Then look at `demo/ab/benchmark.svg`: three groups (order LCS, table exact, formula
carets) with `skill` in blue and `baseline` in red; the caption states that the
baseline is zero by construction (a plain text dump has no table grid and no
`^{}`/`_{}` notation), so the chart is not over-claiming.

## 4. Read the honesty layer — 1 min

- `demo/work/selfcheck.json` — score `1.0` over five checks:
  `block_text_traceable`, `anchors_resolve`, `reading_order_monotonic`,
  `table_cells_traceable`, `formulas_keep_characters`. A score below 1.0 with
  `status: ok` would be a broken honesty rule.
- `demo/out/result.json` — `status` (delivery state), `uncertainty` (four entries
  here: the demo document really has no abstract, table, equation or reference),
  `text_layer: present`. Crucially `status: ok` **with** `quality.clean: false`:
  the run delivered its artifacts, the document is not perfect, and the file says
  both. `quality.human_decisions_required` lists the four contract fields a human
  must confirm; `quality.checks` shows `pages 2/2`, `traced_blocks 22`.
- `demo/out/result.json.rubric_evidence` — four entries, one per criterion. Pick
  any `locator` (`page 2 block p0002_b012#f10`, `table … row …` if a table exists)
  and find it in `sources` / `tables`; `artifact` names a file that exists. The
  values (22 blocks, 22 sources, 3/9 structure types) match `stats`.
- `demo/out/result.json.contract_completeness` — 8 contract fields, 4 filled,
  4 missing, one `uncertainty` line each; `complete: false`. Nothing is silently
  dropped and nothing is invented.
- `demo/out/self_report.md` — what was parsed, the numbers, what is uncertain,
  what could not be read. It is the same text as `self_report_markdown`.
- `demo/out/document.md` — count the anchors: every content line has one, and the
  visual block at the top does not add a fake one.

## What would prove me wrong

Tick any of these and the corresponding claim is false — no reinterpretation
needed:

1. A paragraph in `document.md` whose text is not on the cited page.
2. Badges in `layout_p1.svg` interleaving the columns by row.
3. `order_skill_mean` under 0.95 on a re-run with unchanged code.
4. A merged table cell duplicated into its neighbour, or a lost `rowspan`.
5. A formula printed as `mc2` rather than `mc^{2}`.
6. A fresh `cli.py all` run that writes no `layout_p1.svg` and no
   `reading_order.md` without saying why in `result.json.artifacts` (the renderer
   is allowed to degrade, never to crash the main outputs).
7. `selfcheck.json` below 1.0 while `status` is `ok`.
8. The demo run taking longer than the 900 s task budget on this machine.
9. A `rubric_evidence` locator that does not resolve in `sources`/`tables`, an
   `artifact` that is not in the output directory, or a `value` that disagrees
   with `stats`.
10. A contract field that is missing from `answer` without appearing as
    `missing` in `contract_completeness` and in `uncertainty`; or
    `quality.clean: true` while `quality.unresolved` is non-empty.
11. An empty input that exits non-zero and writes no `result.json` / `report.md`
    (the demote helper is supposed to prevent exactly that).

If 1-11 all hold, the claims in `00-overview.md` are the claims the artefacts
support; if one fails, fix the pipeline, not the README.
