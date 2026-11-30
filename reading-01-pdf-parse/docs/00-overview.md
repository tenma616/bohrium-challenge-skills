# One-page overview

**What it solves.** An agent handed a scientific PDF usually gets a wall of text in
content-stream order: the two columns interleaved, headings flattened into
paragraphs, table cells run together in one line, `mc^2` split across two lines.
This skill returns a *reading* of the document instead 鈥?the full text in the order
a person reads it, structure kept, and every paragraph anchored to a page and a
block so the claim can be checked instead of trusted.

It is deterministic and offline: PyMuPDF for the text layer, RapidOCR only on pages
that have no text layer. No model calls, no network, no API keys. Same PDF in, same
bytes out.

## The four questions, and the mechanism behind each

| question | what a bad answer looks like | mechanism in this skill | where you can see it |
| --- | --- | --- | --- |
| **鎻愬緱鍏?* nothing missed | body text complete but captions, footnotes and references dropped; running heads mixed into paragraphs | page furniture is found by cross-page repetition and removed from the body; roles (heading / body / caption / footnote / reference / abstract) are assigned from font size, position and pattern, never from a whitelist of headings | role counts in the legend of `layout_p1.svg`; `blocks.jsonl` |
| **鎺掑緱瀵?* order right | left and right column alternate row by row; a spanning title scrambles both columns | gutters from an x-occupancy profile (tolerates a gutter partly hidden by a spanning title), full-width blocks cut the page into bands, columns are read left to right inside a band and top to bottom inside a column | the numbered boxes in `layout_p1.svg` 鈥?0-5 down the left column, then 6-10 down the right |
| **鎷嗗緱娓?* structure kept | every heading is body text; merged table cells duplicated into the neighbour; `E = mc^{2}` loses its exponent | heading levels from font-size ratios, captions from pattern + adjacency, tables from the vector grid with `rowspan`/`colspan` and empty merged cells, formulas from span size + baseline shift | `result.json` 鈫?`structure`, `tables`, `formulas` |
| **鏍稿緱鍥?* traceable | a plausible sentence that is nowhere in the PDF | every block carries `[p<page> <block_id>#f<n>]`, a bbox and a `text_sha256`; `selfcheck` re-resolves every anchor against the extracted blocks and refuses a quote it cannot find | anchors at the end of every line of `document.md`; `demo/work/selfcheck.json` |

## Measured A/B

Numbers are copied from `demo/ab/benchmark.json` (regenerate with command 3 below;
`demo/ab/benchmark.svg` is the same data as a grouped bar chart). Metric: LCS of the
printed unit sequence against `fixtures/ground_truth.json`, 0鈥?, higher is better.
The two baselines are what an agent normally falls back to: `page.get_text("text")`
and all words sorted by `(y, x)`.

| fixture | this skill | `get_text("text")` | words sorted by y,x |
| --- | --- | --- | --- |
| f01 two-column | **1.000** | 0.583 | 0.583 |
| f02 three-column | **1.000** | 0.467 | 0.467 |
| f06 scanned two-column | **0.833** | 0.000 | 0.000 |
| f09 CJK/English mixed | **1.000** | 0.600 | 0.600 |
| f10 240 pages | **1.000** | 0.562 | 0.562 |
| **mean (5 order-scored fixtures)** | **0.967** | **0.442** | **0.442** |

The other six fixtures have no order score to compare (single-column, encrypted,
rotated, corrupt, table-only, formula-only). Tables: 2 fixtures, 1 exact match
(the merged-cell table), 0 of 2 for a text dump. Formulas: 2, both keep
`^{...}` / `_{...}` (2 of 2, versus 0 of 2).

The one non-perfect order score is `f06`, and it is not an order failure: OCR reads
the printed token `S01L00` as `S01Lo0` on a few lines, so the *characters* are wrong
while the left-column-first order is right 鈥?and the page is labelled `ocr`, not
passed off as native text.

## The page map

`layout_p1.svg` draws page 1 at its real PDF coordinates (y down): one box per
block, coloured by role, with the reading-order index in the corner; furniture is a
grey dashed box, columns are labelled `col 1` / `col 2`, and the header states
`blocks=N, columns=C, furniture=F`. It is the fastest way to see whether a
two-column paper is read left column to the bottom, then the right column 鈥?on the
demo page the badges run 0-5 down the left and 6-10 down the right, never
left-right zig-zag. `reading_order.md` is the same order as a Mermaid chain.

## Three commands

```powershell
# 1. the test suite (26 tests)
.\.venv\Scripts\python.exe -m pytest tests -q

# 2. the demo case: writes tmp\visual_o\result.json + document.md + blocks.jsonl
#    + layout_p1.svg + reading_order.md
.\.venv\Scripts\python.exe skill\scripts\cli.py all `
  --input demo\input --work tmp\visual_w --out tmp\visual_o

# 3. the A/B run: JSON + Markdown + the bar chart
.\.venv\Scripts\python.exe tools\benchmark.py `
  --json demo\ab\benchmark.json --md demo\ab\benchmark.md --svg demo\ab\benchmark.svg
```

`cli.py` needs no `PYTHONPATH`; when importing the modules by hand (or running
`tools/benchmark.py`), `PYTHONPATH` must include `skill\scripts`.

## What you get

| file | content |
| --- | --- |
| `result.json` | the machine-readable answer: document, sections, tables, formulas, sources, uncertainty, `artifacts` |
| `document.md` | the paper in reading order, every paragraph ending with `[p<page> <block_id>]`, with the page map and the Mermaid chain at the top |
| `blocks.jsonl` | one record per block: page, block id, role, bbox, reading index, section, text, `text_sha256` |
| `layout_p1.svg` | page 1 as coloured, numbered boxes (reading order you can look at) |
| `reading_order.md` | the first 12 blocks as a Mermaid `graph TD` chain |
| `demo/ab/benchmark.svg` | skill vs baseline on order LCS / table exact / formula carets |
| `selfcheck.json` (in `--work`) | five checks and a score; `1.0` means every anchor and table cell resolved |

## Where to read next

- `07-reviewer-guide.md` 鈥?the ten-minute check, including what would prove this wrong.
- `01-approach.md` 鈥?the method in prose.
- `03-contract.md` 鈥?field-by-field contract for callers.
- `04-benchmark.md` 鈥?the numbers and why the gap is this large.
- `05-limitations.md` 鈥?failure modes (OCR characters, handwriting, vector-only figures).
- `06-evidence-index.md` 鈥?claim 鈫?file/test map.
