# Method

The skill drafts section 1-2 of a paper from two inputs: the paper itself (title, abstract,
section headings, figure/table captions, limitations) and an exported reference library
(BibTeX, RIS, CSL-JSON or plain text).  Nothing is written from world knowledge: every name,
year, venue and number in the draft comes from one of those two inputs.

## Why the pipeline is deterministic

A drafting agent that calls a model pays for the same reasoning twice: once to decide what
the related work *groups* are, once to write the prose.  The grouping is a data problem, not
a language problem - it is a classification over titles, keywords and metadata.  Doing it in
code makes the result reproducible and, more importantly, **checkable**: `check.py` can
re-derive every statement the draft makes.

## Nine steps

1. **Load material.**  `materials.load()` reads the case, the paper and the library, and
   normalises records (`library.py`, reused verbatim from the citation-management skill:
   BibTeX/RIS/CSL/GB-T parsing, DOI and page normalisation, audit issues).
2. **Classify each record** into one of six approach groups - review, theory, data, system,
   learning, model - using the title and keywords first, the abstract only as a fallback.
   The ordering matters: an abstract that mentions "dataset" must not turn a learned model
   into a benchmark paper.
3. **Extract four dimensions** per record: the problem setting, the method, the data, the
   metric.  Extraction is conservative - a value is kept only if it is short, starts with
   something other than a pronoun, and comes from a real pattern match.  A dimension that
   is not reported stays empty; the draft then says "not reported" instead of inventing a
   plausible phrase.
4. **Derive gaps** from four independent signals: axes that a group never reports, recurring
   limitations shared by two or more records, conflicting polarities inside one group, and a
   library whose newest record is older than the paper (recency gap).  Each gap carries the
   records that produced it and the quoted sentences as evidence.
5. **Map contributions** to artefacts.  A contribution is `mapped` only when a figure, table
   or results item actually exists in the material and overlaps the statement; otherwise it
   is `section_only` (a section pointer exists) or `author_judgment` (nothing points at it).
   The draft prints the status instead of upgrading it.
6. **Compose.**  Section 1 opens with the paper's own framing (the abstract's first sentence,
   quoted as the paper's claim, not as ours), then the settings the cited work reports, then
   the organisation of the library.  Section 2 is one paragraph per group; inside a group,
   papers are compared along one axis at a time (`A uses X whereas B uses Y`).  A group with
   a single member says so and lists the axes nobody in that group reports.
7. **Cite while writing.**  `Citations` assigns numbers by first appearance and renders the
   back matter in GB/T 7714 (or APA 7).  Every sentence about other work carries a marker.
8. **Check.**  `check.py` measures filler phrases, unbacked claims, gap traceability,
   contribution status, grouping sanity, library metadata and - crucially - numbers: every
   number in the prose must appear in the material or be the year of a cited record.
9. **Export.**  `result.json`, `draft.md`, `references.bib`, `evidence_index.md`, `gaps.json`,
   `matrix.json` and four SVG figures.

## What the skill refuses to do

- Invent a citation for a claim that no record supports (the gap stays open and visible).
- Invent a dimension value for a record that does not report it.
- Claim a contribution is demonstrated when only a section pointer exists.
- Write "in recent years" style openers: filler is a hard check, not a style preference.
