# Method: seven steps, in order

## Step 1 — Read the case, not the filename

Open `/input/case.json` and `/input/task.md`. Record:

- genre (journal article / thesis / grant / response / abstract) and audience;
- the brief's explicit instructions ("only grammar", "align to British spelling",
  "keep the author's voice", "do not change the conclusion");
- the requested sections, if the brief limits scope;
- the output contract fields (`output_contract` in `case.json`).

If the genre is unspecified, infer it once, from venue or section names, and write
the inference in `report.md` (`genre_assumed: true`). Do not keep re-deciding.

## Step 2 — Segment into protected units

Split the text into:

- **editable units** — body sentences;
- **protected units** — headings, list markers, equations, table rows, figure
  captions that are verbatim labels, reference entries, code blocks, YAML/JSON.

Protected units are copied through byte-identically. They may be *moved* only if
the input itself moves them; this skill never reorders.

Keep each sentence's original offset so the ledger can point to its location.

## Step 3 — Build the term table

Scan for repeated concepts. For each, decide one surface form:

```csv
concept_zh,preferred_en,abbr,first_use,notes
细胞凋亡,apoptosis,,first mention in Abstract,do not alternate with "cell death"
转录组,transcriptome,,,not "transcriptomics data" when the object is the dataset
```

Rules:

- the brief wins over the table; the table wins over personal taste;
- an abbreviation is defined at first use in the body, then used consistently;
- if the manuscript already uses a valid form consistently, keep it — do not
  "upgrade" to your preferred synonym.

Write the final table into `report.md`.

## Step 4 — Decide per sentence (default: no edit)

For each editable sentence, ask in this order:

1. Is there a **defect** (grammar, agreement, collocation, punctuation,
   terminology, register, ambiguity)? If no → leave the sentence untouched.
2. Can the defect be fixed by changing **one span**? If it needs a rewrite,
   downgrade: fix what you can prove, flag the rest.
3. Does the fix touch a **protected token** (number, unit, citation, cross-ref,
   hedge)? If yes → the fix is invalid; choose another formulation.
4. Would a domain reader notice the change as *style preference*? If yes and the
   brief did not ask for it → do not change.

The output of this step is a list of `(sentence, defect, edit_span, type)`.

## Step 5 — Apply minimal edits

Mechanics:

- replace the smallest span; keep the rest of the sentence byte-identical;
- do not merge or split sentences unless the brief explicitly allows splitting
  long sentences, and then split only at a clause boundary, preserving both
  clauses' content;
- do not reorder clauses to "improve flow";
- keep punctuation style consistent with the document (do not switch EN/EM dash
  conventions mid-manuscript);
- keep the author's spelling variety (US/UK) unless asked to unify; if asked,
  unify globally and log it once.

## Step 6 — Write the ledger

One row per edited sentence, in reading order. The reason must name the defect,
not the effect: "subject–verb agreement: *data suggest*" is a reason;
"improved readability" is not.

If a sentence needed two independent fixes, they may be one row (same sentence)
with `type: "grammar+term"` only if both are named in the reason; otherwise split
the edits into two rows with distinct spans.

## Step 7 — Verify and report

Run the checker (see `SKILL.md`). Then write `report.md` with:

- genre, audience, assumption flags;
- the term table actually applied;
- counts by edit type, unchanged-sentence ratio;
- every `needs_human` item and every `uncertainty` entry;
- the exact checker command and its verdict;
- limits: what this pass did not cover.

A run with zero edits is valid and should say so explicitly: "no defect found in
the requested sections; text left unchanged" — with the checker's pass as proof.
