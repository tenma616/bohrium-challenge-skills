# Report — worked example

> This directory is an **example**, not a formal test result. The input is a
> synthetic two-paragraph manuscript written to show each edit type.

## Scope

- Genre: journal article (Abstract + Results snippet), English.
- Audience: biomedical reviewers.
- Sections covered: both paragraphs.
- Assumptions: US spelling kept; the author's hedging kept as written.

## Term table

| concept | form used | note |
|---|---|---|
| apoptosis / cell death | both kept | the manuscript uses `cell death` generically and `apoptosis` as the mechanism; see Needs human |
| `Fig.` | `Fig.` | abbreviation already defined by the journal style |

## Edits

| type | count |
|---|---|
| register | 2 |
| grammar | 1 |
| collocation | 1 |

Unchanged-sentence ratio: 4 of 8 sentences edited (50%), 4 left byte-identical.

Details are in `changes.jsonl` (c001–c004).

## Needs human

- **Abstract ¶1 S4 / Results ¶1 S1 — term drift.** `cell death` is used generically
  and `apoptosis` as the mediating process. Both may be correct (apoptosis is a
  form of cell death), so the example does **not** unify them. Question for the
  author: should every generic mention become `cell death`, or does the paper
  specifically claim apoptosis?
- **Abstract ¶1 S3 — `substantial`.** The original `huge` was replaced; if the
  author meant a qualitative jump rather than a large effect size, `marked` may
  fit better.

## Preservation

Command:

```bash
python3 scripts/check_preserved.py \
  --original examples/example-input.md \
  --polished examples/example-output/polished.md \
  --ledger examples/example-output/changes.jsonl \
  --json examples/example-output/preservation.json
```

Verdict (verbatim):

```
preservation: PASS
  sentences: 8 -> 8, changed: 4
  numbers            ok
  units              ok
  citations          ok
  cross_references   ok
  hedges             ok
  abbreviations      ok
  headings           ok
  ledger             ok
```

Negative control: changing `n = 24` to `n = 26` makes the checker fail on
`numbers` (`missing 24 / added 26`) and on ledger coverage — the guard is not a
rubber stamp.

## Limits

- Two paragraphs only; no long-document behaviour is demonstrated here.
- The example does not test Chinese input; the method is language-agnostic but
  the punctuation rules differ.
- The checker cannot judge whether a claim is scientifically right.
