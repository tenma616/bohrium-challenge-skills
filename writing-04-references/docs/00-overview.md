# References and citations, handled as invariants

A manuscript arrives with a numbered citation style, a reference list, and a library export
(BibTeX / RIS / CSL-JSON). This skill does four things, in this order, and can prove each one:

| claim in the brief | what the skill does | how you can check it |
|---|---|---|
| 挂得对 — the citation lands where the claim is | every citation is anchored to the sentence (and, when a sentence has several clauses, the clause) that needs support; the tool records the char offset it used | `revised.md` keeps the marker inside the sentence; `citation_map.svg` shows one cell per sentence |
| 编得顺 — numbering stays in sync | markers are renumbered by first mention, the list is rebuilt from the same work ids, cross-references and protected spans (figures, DOIs, URLs) are re-checked | `numbering.svg` shows every old → new number move; `qa_report.json` fails on any gap |
| 收得净 — duplicates become one entry | four rules (DOI, preprint↔published, title similarity, bilingual title) merge records; every merge names the rule and the fields it kept | `dedupe.svg` + `aliases`/`merges` blocks in `result.json` |
| 对得上 — the cited work actually supports the sentence | `verify.py` scores each sentence against the work it cites (title/venue term overlap) and reports supported / weakly supported / unsupported | `verification` block in `result.json`, plus one issue per unsupported sentence |

Three things it deliberately does **not** do: invent a source, rewrite prose, or merge two records
without a stated rule.

## The three figures

- `citation_map.svg` — one row per section, one cell per sentence: is the citation supporting,
  weak, missing, or is there no claim at all.
- `dedupe.svg` — records on the left, works on the right, coloured by the rule that merged them,
  with the pairs it refused to merge drawn as a red dashed line.
- `numbering.svg` — every reference's number before and after the edit, in first-mention order.

## Three commands

```bash
python3 scripts/cli.py prepare --input /input --work /app/work     # parse + plan, no model needed
python3 scripts/cli.py rewrite --input /input --work /app/work --out /app/output
python3 scripts/cli.py all     --input /input --work /app/work --out /app/output
```

`all` = prepare → rewrite → check → export. Exit 0 when QA passes, 2 when it does not (the report
says why), 3 when the input has no manuscript, 5 on an unexpected error.

## Where the evidence for each criterion lives

`result.json → rubric_evidence` holds one array per criterion (`anchored`, `in_sync`, `deduped`,
`supported`); each element names an artefact of this run and a locator that resolves inside it
(`sentence s009`, `reference 3`, `merges[w001]`, `verdicts[s004]`). `self_report.md` restates the
same numbers in prose, and `contract_completeness` accounts for every field the case asked for.
