# Ten-minute reviewer path

You do not need to read this repository. Read one picture, check one anchor, run two commands,
then try to break it.

## 1. Look at the coverage figure (1 min)

Open `demo/out/coverage.svg`.

- One row per section, in the paper's own order — not a template's order.
- One column per note field: purpose, approach, results, conclusions, data, key numbers, preconditions, limitations.
- **Blue** = the note states it. **Light blue** = it states a list (numbers, preconditions, limits).
- **Yellow** = the note explicitly says `not reported`. This is the honest case: the paper did not say it, and the skill did not invent it.
- **Red** = the section has no note at all. There are none in this demo; if a case has any, they are also listed in `result.json → uncertainty`.
- **Green** = filled from metadata without a model call (front matter), i.e. zero request cost.

If the figure were a wall of blue with no yellow, you should suspect invention. A good note set has holes.

## 2. Check one anchor against the paper (3 min)

Open `demo/out/notes.md`, pick any bullet, e.g. a `Results` line ending in `[p1 s05 | p0001_b017#f15]`.

- `p1` = page 1 of `demo/input/paper.pdf`; open it and look at the Results block.
- `s05` = the section id in `sections.json`.
- `p0001_b017#f15` = the block (and fragment) the sentence came from.

The sentence before the anchor should be a compression of that block; the **quote** under the bullet
should be a literal substring of it. If it is not, the verifier failed and you found a real bug.

## 3. Run the checks yourself (3 min)

```bash
cd D:/DSH-work/playground/product-arena-06-6d8cf72b
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONPATH="$PWD/skill/scripts"
.\.venv\Scripts\python.exe -m pytest tests -q          # 10 tests, all green
.\.venv\Scripts\python.exe tools\benchmark.py --work tmp\vis_w --out demo\ab
```

`benchmark.py` re-grades the skill and the one-shot baseline with the same verifier and rewrites
`demo/ab/benchmark.json`, `.md`, `.svg`. Compare the three numbers; they should not move.

Then re-run the pipeline end to end:

```bash
.\.venv\Scripts\python.exe skill\scripts\cli.py prepare --input demo\input --work tmp\check_w
.\.venv\Scripts\python.exe tools\simulate_notes.py --work tmp\check_w --out tmp\check_w
# apply the seven answers + card as in docs/02-usage.md, then:
.\.venv\Scripts\python.exe skill\scripts\cli.py check --input demo\input --work tmp\check_w --out tmp\check_o
.\.venv\Scripts\python.exe skill\scripts\cli.py finalize --input demo\input --work tmp\check_w --out tmp\check_o
```

## 4. Try to break it (2 min)

Each of these should produce an issue, not silence:

| attack | expected signal |
|---|---|
| Edit a quote so one word differs from the block | `quote_not_found`, high |
| Change `4.7 m` to `2.1 m` in a Results note | `number_not_grounded`, high |
| Delete the note for `s04` | `section_not_covered`, coverage < 1.0, red cell in the figure |
| Paste generic filler ("this paper proposes a novel method…") | `template_phrasing`, low |
| Point an anchor at another page's block | `page_mismatch`, high |

## 5. What this skill does **not** claim

- It does not judge whether a paper is right; it only records what it says and where.
- It does not merge knowledge across papers (see `docs/05-limitations.md`).
- It does not read figures: a result stated only inside an image will be missing, and the coverage
  figure will show that as a hole rather than guessing.
- `not reported` means the note author (the model) did not find it in the section text; it is a
  claim about the note, not proof about the paper.

If any of the five falsification cases above pass silently, the skill is wrong and the run should be
rejected rather than scored.
